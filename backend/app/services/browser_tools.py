"""
Thin wrapper around Playwright that exposes a small set of safe, well-defined
actions (navigate / click / type / extract / download) which the Gemini agent
selects between via function calling. The agent never gets raw code
execution — only these bounded actions.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from playwright.async_api import async_playwright, Browser, Page, TimeoutError as PWTimeout


@dataclass
class ActionResult:
    ok: bool
    detail: str
    elements_found: int = 0


class BrowserSession:
    def __init__(self):
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._page: Optional[Page] = None

    async def start(self):
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=True)
        self._page = await self._browser.new_page()

    async def stop(self):
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    # ---- tools the agent can call ----

    async def navigate(self, url: str) -> ActionResult:
        try:
            await self._page.goto(url, wait_until="domcontentloaded", timeout=15000)
            return ActionResult(True, f"Navigated to {url}")
        except PWTimeout:
            return ActionResult(False, f"Timed out navigating to {url}")
        except Exception as e:
            return ActionResult(False, f"Navigation error: {e}")

    async def click(self, selector: str) -> ActionResult:
        try:
            await self._page.click(selector, timeout=5000)
            return ActionResult(True, f"Clicked {selector}")
        except PWTimeout:
            return ActionResult(False, f"Selector not found / not clickable within 5s: {selector}")
        except Exception as e:
            return ActionResult(False, f"Click error on {selector}: {e}")

    async def type_text(self, selector: str, text: str) -> ActionResult:
        try:
            await self._page.fill(selector, text, timeout=5000)
            return ActionResult(True, f"Typed into {selector}")
        except Exception as e:
            return ActionResult(False, f"Type error on {selector}: {e}")

    async def extract_text(self, selector: str = "body") -> ActionResult:
        try:
            elements = await self._page.query_selector_all(selector)
            texts = []
            for el in elements[:50]:
                t = await el.inner_text()
                if t.strip():
                    texts.append(t.strip())
            joined = "\n".join(texts)[:4000]
            return ActionResult(True, joined, elements_found=len(elements))
        except Exception as e:
            return ActionResult(False, f"Extract error on {selector}: {e}")

    async def current_url(self) -> str:
        return self._page.url if self._page else ""
