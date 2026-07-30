"""
Runs the actual agent loop:
  1. Send the task + current page state to Gemini.
  2. Gemini responds with a function call (navigate/click/type/extract/finish).
  3. We execute that call against a real Playwright browser.
  4. We feed the result back to Gemini and repeat until it calls finish()
     or a step limit is reached.

Every step is reported through `on_log` so the caller can persist it and
stream it to the frontend console in real time.
"""
from __future__ import annotations

import time
from typing import Callable, Awaitable
from urllib.parse import urlparse

import google.generativeai as genai

from .browser_tools import BrowserSession

MAX_STEPS = 12

TOOLS = [
    {
        "function_declarations": [
            {
                "name": "navigate",
                "description": "Go to a URL in the browser.",
                "parameters": {
                    "type": "object",
                    "properties": {"url": {"type": "string"}},
                    "required": ["url"],
                },
            },
            {
                "name": "click",
                "description": "Click an element matching a CSS selector.",
                "parameters": {
                    "type": "object",
                    "properties": {"selector": {"type": "string"}},
                    "required": ["selector"],
                },
            },
            {
                "name": "type_text",
                "description": "Type text into an input/textarea matching a CSS selector.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "selector": {"type": "string"},
                        "text": {"type": "string"},
                    },
                    "required": ["selector", "text"],
                },
            },
            {
                "name": "extract_text",
                "description": "Read the visible text content of elements matching a CSS selector (default 'body').",
                "parameters": {
                    "type": "object",
                    "properties": {"selector": {"type": "string"}},
                },
            },
            {
                "name": "finish",
                "description": "Call this once the task is complete or cannot proceed further.",
                "parameters": {
                    "type": "object",
                    "properties": {"summary": {"type": "string"}},
                    "required": ["summary"],
                },
            },
        ]
    }
]

LogCallback = Callable[[str, str, str], Awaitable[None]]  # (context, message, classification)


class AgentResult:
    def __init__(self, summary: str, tokens_used: int, elements_scraped: int, duration_ms: int, ok: bool):
        self.summary = summary
        self.tokens_used = tokens_used
        self.elements_scraped = elements_scraped
        self.duration_ms = duration_ms
        self.ok = ok


async def run_agent(
    api_key: str,
    model_name: str,
    target_url: str,
    prompt: str,
    run_id: str,
    on_log: LogCallback,
) -> AgentResult:
    started = time.time()
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(model_name=model_name, tools=TOOLS)

    session = BrowserSession()
    await on_log("CONNECT", "Spawning headless browser context...", "info")
    await session.start()

    allowed_domain = urlparse(target_url).netloc

    elements_scraped = 0
    tokens_used = 0
    ok = True
    summary = "No summary produced."

    try:
        await on_log("NAVIGATE", f"Directing browser to: {target_url}", "info")
        nav = await session.navigate(target_url)
        await on_log("NAVIGATE", nav.detail, "success" if nav.ok else "error")

        chat = model.start_chat()
        system_context = (
            f"You are a browser automation agent. Task: {prompt}\n"
            f"Starting page: {target_url}\n"
            f"You must stay on the domain '{allowed_domain}' — do not attempt to navigate to any other "
            "domain, host, or localhost port; those requests will be blocked. "
            "Use the provided tools (navigate, click, type_text, extract_text) to accomplish the task. "
            "If the current page does not contain what the task describes, do not guess at unrelated URLs — "
            "call finish(summary=...) explaining what you found and why the task could not be completed. "
            "Be efficient — you have a limited number of steps."
        )
        response = chat.send_message(system_context)
        tokens_used += _count_tokens(response)

        for step in range(MAX_STEPS):
            call = _extract_function_call(response)
            if call is None:
                summary = _extract_text(response) or summary
                break

            name, args = call.name, dict(call.args)

            if name == "finish":
                summary = args.get("summary", "Task completed.")
                await on_log("COMPLETED", summary, "success")
                break

            await on_log("THINKING", f"Agent chose action: {name}({args})", "thinking")

            if name == "navigate":
                requested_domain = urlparse(args.get("url", target_url)).netloc
                if requested_domain and requested_domain != allowed_domain:
                    result = None
                    await on_log(
                        "ACTION",
                        f"Blocked navigation to {args.get('url')} — outside allowed domain {allowed_domain}",
                        "warning",
                    )
                    response = chat.send_message(
                        genai.protos.Content(
                            parts=[
                                genai.protos.Part(
                                    function_response=genai.protos.FunctionResponse(
                                        name=name,
                                        response={
                                            "result": f"Blocked: navigation outside {allowed_domain} is not permitted.",
                                            "ok": False,
                                        },
                                    )
                                )
                            ]
                        )
                    )
                    tokens_used += _count_tokens(response)
                    continue
                result = await session.navigate(args.get("url", target_url))
            elif name == "click":
                result = await session.click(args.get("selector", ""))
            elif name == "type_text":
                result = await session.type_text(args.get("selector", ""), args.get("text", ""))
            elif name == "extract_text":
                result = await session.extract_text(args.get("selector", "body"))
                elements_scraped += result.elements_found
            else:
                result = None

            if result is None:
                await on_log("ACTION", f"Unknown tool requested: {name}", "warning")
                function_response_text = "Unknown tool."
                success = False
            else:
                function_response_text = result.detail
                success = result.ok
                await on_log("ACTION", result.detail[:300], "success" if result.ok else "warning")

            response = chat.send_message(
                genai.protos.Content(
                    parts=[
                        genai.protos.Part(
                            function_response=genai.protos.FunctionResponse(
                                name=name,
                                response={"result": function_response_text, "ok": success},
                            )
                        )
                    ]
                )
            )
            tokens_used += _count_tokens(response)
        else:
            summary = "Reached maximum step limit before the agent called finish()."
            await on_log("SYSTEM", summary, "warning")

    except Exception as e:
        ok = False
        summary = f"Agent run failed: {e}"
        await on_log("SYSTEM", summary, "error")
    finally:
        await session.stop()

    duration_ms = int((time.time() - started) * 1000)
    return AgentResult(summary, tokens_used, elements_scraped, duration_ms, ok)


def _extract_function_call(response):
    try:
        parts = response.candidates[0].content.parts
        for part in parts:
            if part.function_call and part.function_call.name:
                return part.function_call
    except (IndexError, AttributeError):
        pass
    return None


def _extract_text(response) -> str:
    try:
        return response.text
    except Exception:
        return ""


def _count_tokens(response) -> int:
    try:
        return response.usage_metadata.total_token_count
    except Exception:
        return 0