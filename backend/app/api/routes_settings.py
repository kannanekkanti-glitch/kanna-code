from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.db_models import ScheduledWorkflow, User
from app.schemas.api_schemas import (
    ScheduledWorkflowCreate,
    ScheduledWorkflowOut,
    SettingsUpdateRequest,
    UserProfile,
)

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
def get_settings_overview(user: User = Depends(get_current_user)) -> dict[str, object]:
    settings = get_settings()
    return {
        "user": UserProfile.model_validate(user),
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "llm_configured": settings.llm_configured,
        "demo_mode_allowed": settings.enable_demo_mode,
        "mcp_allow_local_stdio": settings.mcp_allow_local_stdio,
        "mcp_allow_private_network_http": settings.mcp_allow_private_network_http,
        "future_features": {
            "voice_commands": "planned_phase_4",
            "scheduled_automations": "schema_and_crud_ready",
            "notifications": "planned_phase_4",
            "local_models_ollama": "backend_adapter_ready",
        },
    }


@router.patch("", response_model=UserProfile)
def update_settings(
    payload: SettingsUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    settings = get_settings()
    if payload.theme_preference is not None:
        user.theme_preference = payload.theme_preference
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.demo_mode_enabled is not None:
        if payload.demo_mode_enabled and not settings.enable_demo_mode:
            raise HTTPException(status_code=403, detail="Demo mode is disabled on this server.")
        user.demo_mode_enabled = payload.demo_mode_enabled
    db.commit()
    db.refresh(user)
    return user


# Future Phase 4: Scheduled workflows CRUD (clean architecture hook)
@router.get("/schedules", response_model=list[ScheduledWorkflowOut])
def list_schedules(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[ScheduledWorkflow]:
    return list(db.scalars(select(ScheduledWorkflow).where(ScheduledWorkflow.user_id == user.id)).all())


@router.post("/schedules", response_model=ScheduledWorkflowOut, status_code=status.HTTP_201_CREATED)
def create_schedule(
    payload: ScheduledWorkflowCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScheduledWorkflow:
    wf = ScheduledWorkflow(
        user_id=user.id,
        name=payload.name,
        command=payload.command,
        cron_expression=payload.cron_expression,
        timezone=payload.timezone,
        enabled=payload.enabled,
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)
    return wf


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(
    schedule_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    wf = db.scalar(
        select(ScheduledWorkflow).where(ScheduledWorkflow.id == schedule_id, ScheduledWorkflow.user_id == user.id)
    )
    if not wf:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    db.delete(wf)
    db.commit()
