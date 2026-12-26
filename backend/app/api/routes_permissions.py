from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.db_models import (
    ApprovalRequest,
    ApprovalStatus,
    AuditLog,
    PermissionGrant,
    User,
)
from app.schemas.api_schemas import (
    ApprovalDecisionRequest,
    ApprovalEditRequest,
    ApprovalRequestOut,
    AuditLogOut,
    PermissionGrantOut,
    PermissionGrantUpdate,
)
from app.services.automation_engine import execute_approved_action
from app.services.permission_service import (
    ApprovalMismatchError,
    PermissionDeniedError,
    decide_approval,
    edit_approval_parameters,
    upsert_permission_grant,
)

router = APIRouter(prefix="/api/permissions", tags=["permissions"])


@router.get("/grants", response_model=list[PermissionGrantOut])
def list_grants(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[PermissionGrant]:
    return list(db.scalars(select(PermissionGrant).where(PermissionGrant.user_id == user.id)).all())


@router.put("/grants", response_model=PermissionGrantOut)
def update_grant(
    payload: PermissionGrantUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PermissionGrant:
    return upsert_permission_grant(
        db,
        user_id=user.id,
        service=payload.service,
        category=payload.category,
        granted=payload.granted,
        require_approval=payload.require_approval,
    )


@router.get("/approvals", response_model=list[ApprovalRequestOut])
def list_approvals(
    status_filter: Optional[ApprovalStatus] = Query(None, alias="status"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApprovalRequest]:
    stmt = select(ApprovalRequest).where(ApprovalRequest.user_id == user.id)
    if status_filter:
        stmt = stmt.where(ApprovalRequest.status == status_filter)
    return list(db.scalars(stmt.order_by(desc(ApprovalRequest.created_at)).limit(100)).all())


@router.post("/approvals/{approval_id}/decide")
async def decide_and_optionally_execute(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    try:
        approval = decide_approval(
            db,
            user_id=user.id,
            approval_id=approval_id,
            decision=payload.decision,
            expected_action_hash=payload.expected_action_hash,
            note=payload.note,
        )
    except PermissionDeniedError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ApprovalMismatchError as exc:
        raise HTTPException(status_code=409, detail={"code": "approval_mismatch", "message": str(exc)}) from exc

    execution_result = None
    if approval.status == ApprovalStatus.APPROVED:
        try:
            execution_result = await execute_approved_action(db, user, approval)
        except Exception as exc:
            db.refresh(approval)
            return {
                "approval": ApprovalRequestOut.model_validate(approval),
                "execution_error": str(exc),
                "execution_result": None,
            }

    db.refresh(approval)
    return {
        "approval": ApprovalRequestOut.model_validate(approval),
        "execution_result": execution_result,
        "execution_error": None,
    }


@router.patch("/approvals/{approval_id}/edit", response_model=ApprovalRequestOut)
def edit_approval(
    approval_id: str,
    payload: ApprovalEditRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApprovalRequest:
    try:
        return edit_approval_parameters(
            db,
            user_id=user.id,
            approval_id=approval_id,
            new_parameters=payload.parameters,
            note=payload.note,
        )
    except PermissionDeniedError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ApprovalMismatchError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/audit", response_model=list[AuditLogOut])
def list_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditLog]:
    return list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.user_id == user.id)
            .order_by(desc(AuditLog.created_at))
            .limit(limit)
        ).all()
    )
