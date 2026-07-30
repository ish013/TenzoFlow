import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Float, Enum, ForeignKey, Boolean
)
from sqlalchemy.orm import relationship

from .database import Base


class Classification(str, enum.Enum):
    success = "success"
    warning = "warning"
    error = "error"


class RunStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    success = "success"
    failed = "failed"


class SystemSettings(Base):
    """Single-row table holding the current runtime configuration."""
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, default=1)
    gemini_api_key_encrypted = Column(Text, nullable=True)
    max_concurrency = Column(Integer, default=12)
    theme = Column(String, default="ultra-dark")
    log_retention = Column(String, default="7")  # "24" hours, "7" days, "never"
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class GeminiRun(Base):
    __tablename__ = "gemini_runs"

    id = Column(Integer, primary_key=True)
    run_id = Column(String, unique=True, default=lambda: f"GEM-{uuid.uuid4().hex[:4].upper()}")
    model = Column(String, nullable=False)
    target_url = Column(String, nullable=False)
    prompt = Column(Text, nullable=False)
    status = Column(Enum(RunStatus), default=RunStatus.queued)
    tokens_used = Column(Integer, default=0)
    elements_scraped = Column(Integer, default=0)
    duration_ms = Column(Integer, nullable=True)
    result_summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)

    logs = relationship("LogEntry", back_populates="run", cascade="all, delete-orphan")


class LogEntry(Base):
    __tablename__ = "log_entries"

    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    context = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    classification = Column(Enum(Classification), default=Classification.success)
    run_db_id = Column(Integer, ForeignKey("gemini_runs.id"), nullable=True)

    run = relationship("GeminiRun", back_populates="logs")
