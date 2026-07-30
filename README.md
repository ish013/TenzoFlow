# TenzoFlow — Full-Stack Build

This turns the original static mockup into a real working app:

📹 **Demo Video:** [Watch on Google Drive](https://drive.google.com/file/d/1aF8OQ025Cmqk3Vl8L3phvJX41K7QLajb/view)

- **Dashboard** — stats computed live from the database (no hardcoded numbers)
- **Settings** — Gemini API key (encrypted at rest), concurrency, theme, log retention — all persisted in a real database
- **Gemini Workspace** — "Launch Agent" triggers a real agent: Gemini decides actions (navigate / click / type / extract / finish) via function calling, and a headless Playwright browser executes them. Steps stream live to the console over a WebSocket and are saved to the database.
- **Logs & Reports** — real log entries from actual runs, filterable, exportable to CSV

This build has been tested and confirmed working end-to-end, including live automated browser runs (real login flows, form submissions, and data extraction on live websites).

## How this is currently run

This project runs directly with Python — **no Docker, no cloud hosting.** It runs locally on a Windows machine, using SQLite as the database (a single local file, no separate database server needed).

## Setup (one-time, per machine)

### 1. Install prerequisites

- **Python 3.9–3.12** (newer versions like 3.14 currently cause install issues with some packages — stick to this range)
- **Visual C++ Redistributable** (Windows only, required for the encryption library): https://aka.ms/vs/17/release/vc_redist.x64.exe — install, then restart the machine

### 2. Install Python packages

```
cd backend
python -m pip install -r requirements.txt
```

If `psycopg2-binary` fails to install (common on newer Python versions), remove that line from `requirements.txt` — it's only needed for PostgreSQL, and this build uses SQLite locally.

### 3. Fix a known Windows issue with the `cryptography` package

The newer version can fail to load on some Windows setups with a DLL error. If that happens:
```
python -m pip uninstall cryptography -y
python -m pip install "cryptography==3.3.2"
```

### 4. Install the automation browser

```
python -m playwright install chromium
```

### 5. Create the `.env` file

```
copy .env.example .env
```

Generate an encryption key:
```
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Open `.env` and set:
```
DATABASE_URL=sqlite:///./tenzoflow.db
SECRET_ENCRYPTION_KEY=<paste the generated key here>
```

## Running it

**Terminal 1 — backend:**
```
cd backend
python run.py
```
Wait for `Uvicorn running on http://127.0.0.1:8000`.

> Note: use `python run.py`, not `uvicorn app.main:app --reload` — the `run.py` script includes a fix for a Windows-specific bug where Playwright's browser fails to launch under uvicorn's default reload/event-loop setup.

**Terminal 2 — frontend:**
```
cd frontend
python -m http.server 5173
```

**Then open in a browser:**
```
http://localhost:5173/index.html
```

The top-right corner should show **"System Healthy"** once the frontend successfully connects to the backend.

Go to **Settings**, paste in a real Gemini API key, click **Save Settings** — the Gemini Workspace tab is then fully live.

## Architecture notes

- **Why a background task + WebSocket for runs**: the agent loop can take anywhere from a few seconds to a couple minutes (multiple Gemini calls + real browser actions). `POST /api/gemini/run` returns immediately with a `run_id`; the frontend opens a WebSocket to `/api/gemini/ws/{run_id}` and gets each step pushed live, matching the "live console" UI from the original mockup — except now it's real.
- **Step limit**: the agent caps at 12 tool calls per run (`MAX_STEPS` in `gemini_agent.py`) so a confused agent can't loop forever burning tokens/quota.
- **Domain lock**: the agent is restricted to the domain of whatever target URL it's given — it cannot navigate to unrelated sites or local ports, even if it tries to. This is enforced in code, not just prompted.
- **API key security**: the Gemini key is encrypted with Fernet (symmetric encryption) before it touches the database, using `SECRET_ENCRYPTION_KEY`. That key lives only in the local `.env` file and is **never committed to version control** (see below). If `SECRET_ENCRYPTION_KEY` changes, previously saved API keys become undecryptable and need to be re-entered.
- **Schema management**: tables auto-create on first run. For any future production use, switch to Alembic migrations so schema changes don't require dropping data.
- **Model note**: Gemini model names change over time as older versions are deprecated. The current default is `gemini-flash-latest` (an alias Google keeps pointed at their current stable fast model), which avoids needing to update the code every time a specific version is retired.
