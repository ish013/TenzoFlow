from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field


# ---------- Settings ----------
class SettingsIn(BaseModel):
    gemini_api_key: Optional[str] = Field(None, description="Leave blank to keep the existing key")
    max_concurrency: int = 12
    theme: str = "ultra-dark"
    log_retention: str = "7"


class SettingsOut(BaseModel):
    has_api_key: bool
    max_concurrency: int
    theme: str
    log_retention: str
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True


# ---------- Logs ----------
class LogEntryOut(BaseModel):
    id: int
    timestamp: datetime
    context: str
    message: str
    classification: str

    class Config:
        from_attributes = True


# ---------- Gemini runs ----------
class GeminiRunRequest(BaseModel):
    model: str = "gemini-2.5-flash"
    target_url: str
    prompt: str


class GeminiRunOut(BaseModel):
    run_id: str
    model: str
    target_url: str
    prompt: str
    status: str
    tokens_used: int
    elements_scraped: int
    duration_ms: Optional[int]
    result_summary: Optional[str]
    created_at: datetime
    finished_at: Optional[datetime]

    class Config:
        from_attributes = True


# ---------- Dashboard ----------
class DashboardStats(BaseModel):
    total_scraped_elements: int
    success_rate: float
    active_runs: int
    max_concurrency: int
    avg_latency_ms: float
    total_runs: int
