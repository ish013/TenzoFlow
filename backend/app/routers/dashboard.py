from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import GeminiRun, RunStatus, SystemSettings
from ..schemas import DashboardStats

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats", response_model=DashboardStats)
def get_stats(db: Session = Depends(get_db)):
    total_runs = db.query(func.count(GeminiRun.id)).scalar() or 0
    successful = db.query(func.count(GeminiRun.id)).filter(GeminiRun.status == RunStatus.success).scalar() or 0
    active = db.query(func.count(GeminiRun.id)).filter(GeminiRun.status == RunStatus.running).scalar() or 0
    total_elements = db.query(func.coalesce(func.sum(GeminiRun.elements_scraped), 0)).scalar() or 0
    avg_latency = db.query(func.coalesce(func.avg(GeminiRun.duration_ms), 0)).filter(
        GeminiRun.duration_ms.isnot(None)
    ).scalar() or 0.0

    settings_row = db.query(SystemSettings).filter(SystemSettings.id == 1).first()
    max_concurrency = settings_row.max_concurrency if settings_row else 12

    success_rate = (successful / total_runs * 100) if total_runs else 0.0

    return DashboardStats(
        total_scraped_elements=int(total_elements),
        success_rate=round(success_rate, 2),
        active_runs=active,
        max_concurrency=max_concurrency,
        avg_latency_ms=round(float(avg_latency), 1),
        total_runs=total_runs,
    )
