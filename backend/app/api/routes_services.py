from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.db_models import (
    ApprovalRequest,
    ApprovalStatus,
    AutomationRun,
    ConnectionStatus,
    MCPServer,
    OAuthConnection,
    PermissionGrant,
    User,
)
from app.services.automation_engine import run_command

router = APIRouter(prefix="/api/services", tags=["services"])


@router.get("/dashboard")
def get_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, object]:
    connections = db.scalars(select(OAuthConnection).where(OAuthConnection.user_id == user.id)).all()
    mcp_servers = db.scalars(select(MCPServer).where(MCPServer.user_id == user.id)).all()
    pending_approvals = db.scalars(
        select(ApprovalRequest).where(
            ApprovalRequest.user_id == user.id,
            ApprovalRequest.status == ApprovalStatus.PENDING,
        )
    ).all()
    recent_runs = db.scalars(
        select(AutomationRun)
        .where(AutomationRun.user_id == user.id)
        .order_by(desc(AutomationRun.created_at))
        .limit(5)
    ).all()
    grants = db.scalars(select(PermissionGrant).where(PermissionGrant.user_id == user.id)).all()

    connected_providers = [c.provider for c in connections if c.status == ConnectionStatus.CONNECTED]
    demo_active = any(c.is_demo and c.status == ConnectionStatus.CONNECTED for c in connections)

    return {
        "user": {"full_name": user.full_name, "email": user.email, "demo_mode_enabled": user.demo_mode_enabled},
        "demo_active": demo_active,
        "connected_providers": connected_providers,
        "connected_services_count": sum(len(c.services or []) for c in connections if c.status == ConnectionStatus.CONNECTED),
        "mcp_servers_total": len(mcp_servers),
        "mcp_servers_connected": sum(1 for s in mcp_servers if s.status == ConnectionStatus.CONNECTED),
        "pending_approvals_count": len(pending_approvals),
        "granted_permissions_count": sum(1 for g in grants if g.granted),
        "recent_runs": [
            {
                "id": r.id,
                "command": r.command,
                "status": r.status.value,
                "is_demo": r.is_demo,
                "services_involved": r.services_involved,
                "created_at": r.created_at.isoformat(),
            }
            for r in recent_runs
        ],
        "quick_commands": [
            "Prepare my daily plan using Gmail, Calendar and GitHub.",
            "Summarize today's important emails.",
            "Show today's meetings.",
            "Find my free time tomorrow.",
            "Check my GitHub pull requests.",
            "Create a draft reply to this email.",
            "Create a GitHub issue about API rate limits after approval.",
        ],
    }


@router.get("/gmail/summary")
async def gmail_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, object]:
    run, _ = await run_command(db, user, "Summarize today's important emails.")
    if "gmail.summarize_important" not in run.result_payload:
        raise HTTPException(status_code=403, detail=run.summary or "Gmail is not connected or READ permission denied.")
    return run.result_payload["gmail.summarize_important"]


@router.get("/calendar/today")
async def calendar_today(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, object]:
    run, _ = await run_command(db, user, "Show today's meetings.")
    if "calendar.list_events" not in run.result_payload:
        raise HTTPException(status_code=403, detail=run.summary or "Calendar is not connected or READ permission denied.")
    return run.result_payload["calendar.list_events"]


@router.get("/github/activity")
async def github_activity(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, object]:
    run, _ = await run_command(db, user, "Check my GitHub activity.")
    if "github.summarize_activity" not in run.result_payload:
        raise HTTPException(status_code=403, detail=run.summary or "GitHub is not connected or READ permission denied.")
    return run.result_payload["github.summarize_activity"]
