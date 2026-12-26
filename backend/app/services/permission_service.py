from __future__ import annotations

from datetime import timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import compute_action_hash, utc_now
from app.models.db_models import (
    ApprovalRequest,
    ApprovalStatus,
    AuditLog,
    AutomationStep,
    PermissionCategory,
    PermissionGrant,
    StepStatus,
)


class PermissionDeniedError(PermissionError):
    def __init__(self, message: str, *, code: str = "permission_denied") -> None:
        super().__init__(message)
        self.code = code


class ApprovalMismatchError(ValueError):
    """Raised when an action or its parameters changed after approval was created/granted."""


def record_audit(
    db: Session,
    *,
    user_id: str,
    event_type: str,
    service: Optional[str] = None,
    tool_name: Optional[str] = None,
    permission_category: Optional[PermissionCategory] = None,
    decision: Optional[str] = None,
    action_hash: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        event_type=event_type,
        service=service,
        tool_name=tool_name,
        permission_category=permission_category,
        decision=decision,
        action_hash=action_hash,
        details=details or {},
    )
    db.add(entry)
    return entry


def get_permission_grant(
    db: Session,
    user_id: str,
    service: str,
    category: PermissionCategory,
) -> Optional[PermissionGrant]:
    return db.scalar(
        select(PermissionGrant).where(
            PermissionGrant.user_id == user_id,
            PermissionGrant.service == service,
            PermissionGrant.category == category,
        )
    )


def upsert_permission_grant(
    db: Session,
    user_id: str,
    service: str,
    category: PermissionCategory,
    granted: bool,
    require_approval: bool = True,
) -> PermissionGrant:
    # Security invariant: DESTRUCTIVE actions always require explicit per-action approval
    if category == PermissionCategory.DESTRUCTIVE:
        require_approval = True

    grant = get_permission_grant(db, user_id, service, category)
    if grant:
        grant.granted = granted
        grant.require_approval = require_approval
    else:
        grant = PermissionGrant(
            user_id=user_id,
            service=service,
            category=category,
            granted=granted,
            require_approval=require_approval,
        )
        db.add(grant)
    record_audit(
        db,
        user_id=user_id,
        event_type="permission.updated",
        service=service,
        permission_category=category,
        decision="allowed" if granted else "denied",
        details={"granted": granted, "require_approval": require_approval},
    )
    db.commit()
    db.refresh(grant)
    return grant


def evaluate_permission(
    db: Session,
    *,
    user_id: str,
    service: str,
    tool_name: str,
    category: PermissionCategory,
    force_approval: bool = False,
) -> tuple[bool, bool, str]:
    """Backend permission gatekeeper.

    Returns (is_allowed, requires_approval, reason).
    AI-generated tool calls can NEVER bypass this check.
    """
    grant = get_permission_grant(db, user_id, service, category)
    if category == PermissionCategory.READ:
        if grant and not grant.granted:
            return False, False, f"READ permission for '{service}' is disabled. Connect or grant READ access first."
        if not grant:
            # Default-deny unknown services unless explicitly granted
            return False, False, f"No READ permission grant exists for '{service}'."
        if grant.require_approval or force_approval:
            return True, True, f"READ action on '{service}' requires confirmation."
        return True, False, "READ access authorized."

    if category == PermissionCategory.WRITE:
        if grant and not grant.granted:
            return False, True, f"WRITE permission for '{service}' is not granted. Enable WRITE access or approve this scope."
        # Always require explicit approval for WRITE actions unless explicitly opted out AND granted
        # (and even then, force_approval overrides)
        needs_approval = True if force_approval or not grant else grant.require_approval
        if needs_approval:
            return True, True, f"WRITE action '{tool_name}' on '{service}' requires explicit user approval."
        return True, False, "WRITE access pre-authorized."

    # DESTRUCTIVE always requires explicit user approval and explicit grant
    if not grant or not grant.granted:
        return False, True, f"DESTRUCTIVE permission for '{service}' is denied by default."
    return True, True, f"DESTRUCTIVE action '{tool_name}' on '{service}' always requires explicit approval."


def create_approval_request(
    db: Session,
    *,
    user_id: str,
    service: str,
    tool_name: str,
    action_name: str,
    affected_resource: str,
    permission_category: PermissionCategory,
    parameters: dict[str, Any],
    run_id: Optional[str] = None,
    step_id: Optional[str] = None,
) -> ApprovalRequest:
    settings = get_settings()
    action_hash = compute_action_hash(action_name, service, tool_name, parameters)
    approval = ApprovalRequest(
        user_id=user_id,
        run_id=run_id,
        step_id=step_id,
        service=service,
        tool_name=tool_name,
        action_name=action_name,
        affected_resource=affected_resource,
        permission_category=permission_category,
        parameters=parameters,
        action_hash=action_hash,
        status=ApprovalStatus.PENDING,
        expires_at=utc_now() + timedelta(minutes=settings.approval_expire_minutes),
    )
    db.add(approval)
    record_audit(
        db,
        user_id=user_id,
        event_type="approval.requested",
        service=service,
        tool_name=tool_name,
        permission_category=permission_category,
        decision="pending",
        action_hash=action_hash,
        details={"action_name": action_name, "affected_resource": affected_resource},
    )
    db.flush()
    return approval


def decide_approval(
    db: Session,
    *,
    user_id: str,
    approval_id: str,
    decision: str,
    expected_action_hash: str,
    note: Optional[str] = None,
) -> ApprovalRequest:
    approval = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == approval_id,
            ApprovalRequest.user_id == user_id,
        )
    )
    if not approval:
        raise PermissionDeniedError("Approval request not found.", code="approval_not_found")

    expires_at = approval.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=utc_now().tzinfo)
    if expires_at <= utc_now() and approval.status == ApprovalStatus.PENDING:
        approval.status = ApprovalStatus.EXPIRED
        record_audit(
            db,
            user_id=user_id,
            event_type="approval.expired",
            service=approval.service,
            tool_name=approval.tool_name,
            permission_category=approval.permission_category,
            decision="blocked",
            action_hash=approval.action_hash,
        )
        db.commit()
        raise ApprovalMismatchError("Approval request has expired. Please request a new action preview.")

    if approval.status != ApprovalStatus.PENDING:
        raise ApprovalMismatchError(f"Approval request is already '{approval.status.value}'.")

    # CRITICAL SECURITY CHECK: bind approval to exact action and parameters
    recomputed = compute_action_hash(
        approval.action_name,
        approval.service,
        approval.tool_name,
        approval.parameters,
    )
    if recomputed != approval.action_hash or expected_action_hash != approval.action_hash:
        approval.status = ApprovalStatus.INVALIDATED
        record_audit(
            db,
            user_id=user_id,
            event_type="approval.hash_mismatch",
            service=approval.service,
            tool_name=approval.tool_name,
            permission_category=approval.permission_category,
            decision="blocked",
            action_hash=recomputed,
            details={"expected": expected_action_hash, "stored": approval.action_hash},
        )
        db.commit()
        raise ApprovalMismatchError(
            "Action or parameters changed after approval was created. Re-approval is required."
        )

    approval.decided_at = utc_now()
    approval.decision_note = note
    if decision == "approve":
        approval.status = ApprovalStatus.APPROVED
        event_type = "approval.approved"
        audit_decision = "approved"
    else:
        approval.status = ApprovalStatus.DENIED
        event_type = "approval.denied"
        audit_decision = "denied"
        if approval.step_id:
            step = db.get(AutomationStep, approval.step_id)
            if step:
                step.status = StepStatus.DENIED
                step.error_message = note or "User denied approval."

    record_audit(
        db,
        user_id=user_id,
        event_type=event_type,
        service=approval.service,
        tool_name=approval.tool_name,
        permission_category=approval.permission_category,
        decision=audit_decision,
        action_hash=approval.action_hash,
        details={"approval_id": approval.id, "note": note},
    )
    db.commit()
    db.refresh(approval)
    return approval


def edit_approval_parameters(
    db: Session,
    *,
    user_id: str,
    approval_id: str,
    new_parameters: dict[str, Any],
    note: Optional[str] = None,
) -> ApprovalRequest:
    """Edits parameters on an approval request.

    Editing ALWAYS invalidates any previous approval hash and returns status to PENDING,
    forcing fresh approval of the modified action & parameters.
    """
    approval = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == approval_id,
            ApprovalRequest.user_id == user_id,
        )
    )
    if not approval:
        raise PermissionDeniedError("Approval request not found.", code="approval_not_found")
    if approval.status in {ApprovalStatus.EXECUTED, ApprovalStatus.DENIED, ApprovalStatus.EXPIRED}:
        raise ApprovalMismatchError(f"Cannot edit approval in terminal state '{approval.status.value}'.")

    old_hash = approval.action_hash
    new_hash = compute_action_hash(
        approval.action_name,
        approval.service,
        approval.tool_name,
        new_parameters,
    )
    approval.parameters = new_parameters
    approval.action_hash = new_hash
    approval.status = ApprovalStatus.PENDING
    approval.decided_at = None
    approval.decision_note = note or "Parameters modified; awaiting fresh approval."

    if approval.step_id:
        step = db.get(AutomationStep, approval.step_id)
        if step:
            step.parameters = new_parameters
            step.action_hash = new_hash
            step.status = StepStatus.AWAITING_APPROVAL

    record_audit(
        db,
        user_id=user_id,
        event_type="approval.edited_reapproval_required",
        service=approval.service,
        tool_name=approval.tool_name,
        permission_category=approval.permission_category,
        decision="pending",
        action_hash=new_hash,
        details={"old_hash": old_hash, "new_hash": new_hash},
    )
    db.commit()
    db.refresh(approval)
    return approval


def verify_approval_before_execution(
    db: Session,
    approval: ApprovalRequest,
    *,
    service: str,
    tool_name: str,
    action_name: str,
    parameters: dict[str, Any],
) -> None:
    """Final backend invariant check right before executing a side-effecting tool."""
    if approval.status != ApprovalStatus.APPROVED:
        raise PermissionDeniedError(
            f"Cannot execute action without APPROVED status (current: {approval.status.value}).",
            code="not_approved",
        )
    current_hash = compute_action_hash(action_name, service, tool_name, parameters)
    if current_hash != approval.action_hash:
        approval.status = ApprovalStatus.INVALIDATED
        record_audit(
            db,
            user_id=approval.user_id,
            event_type="approval.execution_blocked_mismatch",
            service=service,
            tool_name=tool_name,
            permission_category=approval.permission_category,
            decision="blocked",
            action_hash=current_hash,
            details={"approved_hash": approval.action_hash, "attempted_hash": current_hash},
        )
        db.commit()
        raise ApprovalMismatchError(
            "Action parameters differ from the approved snapshot. Re-approval is required."
        )
