from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, BackgroundTasks, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db, SessionLocal
from ..models import GeminiRun, LogEntry, SystemSettings, RunStatus, Classification
from ..schemas import GeminiRunRequest, GeminiRunOut
from ..services.crypto import decrypt
from ..services.gemini_agent import run_agent
from ..services.ws_manager import manager

router = APIRouter(prefix="/api/gemini", tags=["gemini"])


@router.get("/history", response_model=list[GeminiRunOut])
def history(db: Session = Depends(get_db)):
    return db.query(GeminiRun).order_by(GeminiRun.created_at.desc()).limit(50).all()


@router.post("/run", response_model=GeminiRunOut)
def start_run(payload: GeminiRunRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    settings_row = db.query(SystemSettings).filter(SystemSettings.id == 1).first()
    if not settings_row or not settings_row.gemini_api_key_encrypted:
        raise HTTPException(
            status_code=400,
            detail="No Gemini API key configured. Add one in Settings before launching the agent.",
        )

    run = GeminiRun(
        model=payload.model,
        target_url=payload.target_url,
        prompt=payload.prompt,
        status=RunStatus.queued,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    background.add_task(_execute_run, run.id, run.run_id, payload)

    return run


async def _execute_run(run_db_id: int, run_id: str, payload: GeminiRunRequest):
    db = SessionLocal()
    try:
        run = db.query(GeminiRun).filter(GeminiRun.id == run_db_id).first()
        settings_row = db.query(SystemSettings).filter(SystemSettings.id == 1).first()
        api_key = decrypt(settings_row.gemini_api_key_encrypted)

        run.status = RunStatus.running
        db.commit()

        async def on_log(context: str, message: str, classification: str):
            entry = LogEntry(
                context=f"#{run_id}",
                message=f"[{context}] {message}",
                classification=Classification(classification if classification in ("success", "warning", "error") else "success"),
                run_db_id=run_db_id,
            )
            db.add(entry)
            db.commit()
            await manager.send(run_id, {
                "context": context,
                "message": message,
                "classification": classification,
            })

        result = await run_agent(
            api_key=api_key,
            model_name=payload.model,
            target_url=payload.target_url,
            prompt=payload.prompt,
            run_id=run_id,
            on_log=on_log,
        )

        run.status = RunStatus.success if result.ok else RunStatus.failed
        run.tokens_used = result.tokens_used
        run.elements_scraped = result.elements_scraped
        run.duration_ms = result.duration_ms
        run.result_summary = result.summary
        from datetime import datetime
        run.finished_at = datetime.utcnow()
        db.commit()

        await manager.send(run_id, {"context": "DONE", "message": result.summary, "classification": "done"})

    except Exception as e:
        run = db.query(GeminiRun).filter(GeminiRun.id == run_db_id).first()
        if run:
            run.status = RunStatus.failed
            run.result_summary = str(e)
            db.commit()
        await manager.send(run_id, {"context": "SYSTEM", "message": str(e), "classification": "error"})
    finally:
        db.close()


@router.websocket("/ws/{run_id}")
async def run_log_stream(websocket: WebSocket, run_id: str):
    await manager.connect(run_id, websocket)
    try:
        while True:
            await websocket.receive_text()  # keep-alive; client doesn't need to send anything meaningful
    except WebSocketDisconnect:
        manager.disconnect(run_id, websocket)
