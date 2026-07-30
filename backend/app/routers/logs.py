import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import LogEntry
from ..schemas import LogEntryOut

router = APIRouter(prefix="/api/logs", tags=["logs"])


@router.get("", response_model=list[LogEntryOut])
def list_logs(
    classification: Optional[str] = Query(None, description="success | warning | error"),
    limit: int = 100,
    db: Session = Depends(get_db),
):
    q = db.query(LogEntry).order_by(LogEntry.timestamp.desc())
    if classification and classification != "all":
        q = q.filter(LogEntry.classification == classification)
    return q.limit(limit).all()


@router.get("/export")
def export_logs_csv(db: Session = Depends(get_db)):
    rows = db.query(LogEntry).order_by(LogEntry.timestamp.desc()).all()

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["timestamp", "context", "message", "classification"])
    for row in rows:
        writer.writerow([row.timestamp.isoformat(), row.context, row.message, row.classification])
    buffer.seek(0)

    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=tenzoflow_logs.csv"},
    )
