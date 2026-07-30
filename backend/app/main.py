import sys
import asyncio

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import Base, engine
from .routers import dashboard, settings as settings_router, logs, gemini

# Creates tables on startup if they don't exist yet.
# For production schema changes, switch to Alembic migrations.
Base.metadata.create_all(bind=engine)

app = FastAPI(title="TenzoFlow API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, "http://localhost:5173", "http://localhost:8080"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard.router)
app.include_router(settings_router.router)
app.include_router(logs.router)
app.include_router(gemini.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
