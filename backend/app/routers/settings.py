from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import SystemSettings
from ..schemas import SettingsIn, SettingsOut
from ..services.crypto import encrypt

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _get_or_create(db: Session) -> SystemSettings:
    row = db.query(SystemSettings).filter(SystemSettings.id == 1).first()
    if not row:
        row = SystemSettings(id=1)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.get("", response_model=SettingsOut)
def get_settings(db: Session = Depends(get_db)):
    row = _get_or_create(db)
    return SettingsOut(
        has_api_key=bool(row.gemini_api_key_encrypted),
        max_concurrency=row.max_concurrency,
        theme=row.theme,
        log_retention=row.log_retention,
        updated_at=row.updated_at,
    )


@router.post("", response_model=SettingsOut)
def save_settings(payload: SettingsIn, db: Session = Depends(get_db)):
    row = _get_or_create(db)

    if payload.gemini_api_key:
        row.gemini_api_key_encrypted = encrypt(payload.gemini_api_key)

    row.max_concurrency = payload.max_concurrency
    row.theme = payload.theme
    row.log_retention = payload.log_retention

    db.commit()
    db.refresh(row)

    return SettingsOut(
        has_api_key=bool(row.gemini_api_key_encrypted),
        max_concurrency=row.max_concurrency,
        theme=row.theme,
        log_retention=row.log_retention,
        updated_at=row.updated_at,
    )
