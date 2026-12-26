from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.db_models import AutomationRun, AutomationStep, RunStatus, User
from app.schemas.api_schemas import (
    ApprovalRequestOut,
    AutomationRunOut,
    CommandExecutionResponse,
    CommandRequest,
)
from app.services.automation_engine import retry_failed_step, run_command

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


@router.post("/command", response_model=CommandExecutionResponse)
async def execute_command(
    payload: CommandRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommandExecutionResponse:
    run, approvals = await run_command(db, user, payload.command, payload.context)
    return CommandExecutionResponse(
        run=AutomationRunOut.model_validate(run),
        pending_approvals=[ApprovalRequestOut.model_validate(a) for a in approvals],
    )


@router.get("/runs", response_model=list[AutomationRunOut])
def list_runs(
    limit: int = Query(30, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AutomationRun]:
    return list(
        db.scalars(
            select(AutomationRun)
            .where(AutomationRun.user_id == user.id)
            .order_by(desc(AutomationRun.created_at))
            .limit(limit)
        ).all()
    )


@router.get("/runs/{run_id}", response_model=AutomationRunOut)
def get_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationRun:
    run = db.scalar(select(AutomationRun).where(AutomationRun.id == run_id, AutomationRun.user_id == user.id))
    if not run:
        raise HTTPException(status_code=404, detail="Automation run not found.")
    return run


@router.post("/runs/{run_id}/cancel", response_model=AutomationRunOut)
def cancel_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationRun:
    run = db.scalar(select(AutomationRun).where(AutomationRun.id == run_id, AutomationRun.user_id == user.id))
    if not run:
        raise HTTPException(status_code=404, detail="Automation run not found.")
    run.cancel_requested = True
    if run.status in {RunStatus.PLANNED, RunStatus.RUNNING, RunStatus.AWAITING_APPROVAL}:
        run.status = RunStatus.CANCELLED
    db.commit()
    db.refresh(run)
    return run


@router.post("/runs/{run_id}/steps/{step_id}/retry", response_model=AutomationRunOut)
async def retry_step(
    run_id: str,
    step_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationRun:
    run = db.scalar(select(AutomationRun).where(AutomationRun.id == run_id, AutomationRun.user_id == user.id))
    if not run:
        raise HTTPException(status_code=404, detail="Automation run not found.")
    step = db.scalar(select(AutomationStep).where(AutomationStep.id == step_id, AutomationStep.run_id == run.id))
    if not step:
        raise HTTPException(status_code=404, detail="Automation step not found.")
    try:
        await retry_failed_step(db, user, run, step)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    db.refresh(run)
    return run
