from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import compute_action_hash, utc_now
from app.models.db_models import (
    ApprovalRequest,
    ApprovalStatus,
    AutomationRun,
    AutomationStep,
    ConnectionStatus,
    MCPServer,
    MCPTool,
    OAuthConnection,
    PermissionCategory,
    RunStatus,
    StepStatus,
    User,
)
from app.services.ai_engine import generate_execution_plan, synthesize_results_summary
from app.services.demo_data import (
    get_demo_emails,
    get_demo_events,
    get_demo_github_issues,
    get_demo_github_prs,
    get_demo_github_repos,
)
from app.services.integrations.base import IntegrationError
from app.services.integrations.calendar import GoogleCalendarClient, compute_free_slots
from app.services.integrations.github import GitHubClient
from app.services.integrations.gmail import GmailClient, summarize_emails
from app.services.mcp_service import MCPServiceError, invoke_mcp_tool, list_enabled_mcp_tools
from app.services.oauth_service import OAuthError, get_valid_access_token
from app.services.permission_service import (
    create_approval_request,
    evaluate_permission,
    record_audit,
    verify_approval_before_execution,
)

# Optional hook for unit tests to inject tool failures cleanly
ToolOverrideFn = Callable[[AutomationStep], Any]


def _provider_for_service(service: str) -> Optional[str]:
    if service in {"gmail", "calendar"}:
        return "google"
    if service == "github":
        return "github"
    return None


def _get_connection(db: Session, user_id: str, service: str) -> Optional[OAuthConnection]:
    provider = _provider_for_service(service)
    if not provider:
        return None
    return db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user_id,
            OAuthConnection.provider == provider,
        )
    )


async def _execute_builtin_tool(
    db: Session,
    user: User,
    step: AutomationStep,
) -> tuple[dict[str, Any], list[str], bool]:
    """Executes a builtin Gmail / Calendar / GitHub tool.

    Returns (result_dict, security_warnings, is_demo).
    """
    params = step.parameters or {}
    conn = _get_connection(db, user.id, step.service)
    if not conn or conn.status == ConnectionStatus.DISCONNECTED:
        raise IntegrationError(
            f"{step.service.title()} is not connected. Connect your account or enable Demo Mode.",
            status_code=401,
        )
    if conn.status == ConnectionStatus.REVOKED:
        raise IntegrationError(
            f"{step.service.title()} authorization was revoked. Please reconnect.",
            status_code=401,
            token_revoked=True,
        )

    is_demo = bool(conn.is_demo)
    warnings: list[str] = []

    if is_demo:
        if step.tool_name == "gmail.summarize_important":
            return {**summarize_emails(get_demo_emails()), "is_demo": True}, warnings, True
        if step.tool_name == "gmail.create_draft":
            return {
                "draft_id": f"demo-draft-{uuid.uuid4().hex[:8]}",
                "to": params.get("to"),
                "subject": params.get("subject"),
                "body": params.get("body"),
                "status": "draft_created",
                "is_demo": True,
            }, warnings, True
        if step.tool_name == "gmail.send_email":
            return {
                "message_id": f"demo-msg-{uuid.uuid4().hex[:8]}",
                "to": params.get("to"),
                "subject": params.get("subject"),
                "status": "sent (demo)",
                "is_demo": True,
            }, warnings, True
        if step.tool_name == "calendar.list_events":
            day_offset = int(params.get("day_offset", 0))
            evts = get_demo_events(day_offset=day_offset)
            return {"day_offset": day_offset, "events": evts, "is_demo": True}, warnings, True
        if step.tool_name == "calendar.find_free_time":
            day_offset = int(params.get("day_offset", 1))
            min_minutes = int(params.get("min_minutes", 30))
            base = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=day_offset)
            evts = get_demo_events(day_offset=day_offset)
            slots = compute_free_slots(evts, base + timedelta(hours=9), base + timedelta(hours=18), min_minutes=min_minutes)
            return {"day_offset": day_offset, "busy_events": evts, "free_slots": slots, "is_demo": True}, warnings, True
        if step.tool_name == "calendar.create_event":
            return {
                "event_id": f"demo-evt-{uuid.uuid4().hex[:8]}",
                "summary": params.get("summary"),
                "start": params.get("start"),
                "end": params.get("end"),
                "status": "created (demo)",
                "is_demo": True,
            }, warnings, True
        if step.tool_name == "github.list_pull_requests":
            prs = get_demo_github_prs()
            return {"pull_requests": prs, "count": len(prs), "is_demo": True}, warnings, True
        if step.tool_name == "github.summarize_activity":
            return {
                "repositories": get_demo_github_repos(),
                "pull_requests": get_demo_github_prs(),
                "issues": get_demo_github_issues(),
                "is_demo": True,
            }, warnings, True
        if step.tool_name == "github.create_issue":
            return {
                "issue_number": 900 + (hash(step.idempotency_key) % 99),
                "repo": params.get("repo", "acme/kanna-assistant"),
                "title": params.get("title"),
                "status": "created (demo)",
                "html_url": f"https://github.com/{params.get('repo', 'acme/kanna-assistant')}/issues/demo",
                "is_demo": True,
            }, warnings, True
        raise IntegrationError(f"Unsupported tool '{step.tool_name}'.")

    # REAL external API calls
    token = await get_valid_access_token(db, conn)

    if step.service == "gmail":
        gmail = GmailClient(token)
        if step.tool_name == "gmail.summarize_important":
            emails, warnings = await gmail.search_and_read(
                query=str(params.get("query") or "in:inbox newer_than:1d"),
                max_results=int(params.get("max_results") or 10),
            )
            return summarize_emails(emails), warnings, False
        if step.tool_name == "gmail.create_draft":
            res = await gmail.create_draft(
                to=str(params["to"]),
                subject=str(params["subject"]),
                body=str(params["body"]),
                cc=params.get("cc"),
                thread_id=params.get("thread_id"),
            )
            return res, warnings, False
        if step.tool_name == "gmail.send_email":
            res = await gmail.send_email(
                to=str(params["to"]),
                subject=str(params["subject"]),
                body=str(params["body"]),
                cc=params.get("cc"),
                thread_id=params.get("thread_id"),
            )
            return res, warnings, False

    if step.service == "calendar":
        cal = GoogleCalendarClient(token)
        if step.tool_name == "calendar.list_events":
            day_offset = int(params.get("day_offset", 0))
            base = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=day_offset)
            events, warnings = await cal.list_events(base, base + timedelta(days=1))
            return {"day_offset": day_offset, "events": events, "is_demo": False}, warnings, False
        if step.tool_name == "calendar.find_free_time":
            day_offset = int(params.get("day_offset", 1))
            base = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=day_offset)
            avail = await cal.check_availability(base + timedelta(hours=9), base + timedelta(hours=18))
            return {"day_offset": day_offset, **avail}, warnings, False
        if step.tool_name == "calendar.create_event":
            res = await cal.create_event(
                summary=str(params["summary"]),
                start_iso=str(params["start"]),
                end_iso=str(params["end"]),
                description=str(params.get("description") or ""),
                attendees=list(params.get("attendees") or []),
                location=str(params.get("location") or ""),
            )
            return res, warnings, False

    if step.service == "github":
        gh = GitHubClient(token)
        if step.tool_name == "github.list_pull_requests":
            prs, warnings = await gh.list_pull_requests(repo=params.get("repo"), state=str(params.get("state") or "open"))
            return {"pull_requests": prs, "count": len(prs), "is_demo": False}, warnings, False
        if step.tool_name == "github.summarize_activity":
            repos = await gh.list_repositories()
            prs, w1 = await gh.list_pull_requests(state=str(params.get("state") or "open"))
            issues, w2 = await gh.list_issues(state=str(params.get("state") or "open"))
            return {"repositories": repos, "pull_requests": prs, "issues": issues, "is_demo": False}, sorted(set(w1 + w2)), False
        if step.tool_name == "github.create_issue":
            res = await gh.create_issue(
                repo=str(params["repo"]),
                title=str(params["title"]),
                body=str(params.get("body") or ""),
                labels=list(params.get("labels") or []),
            )
            return res, warnings, False

    raise IntegrationError(f"Unsupported tool '{step.tool_name}' on service '{step.service}'.")


async def _execute_step_with_safety(
    db: Session,
    user: User,
    step: AutomationStep,
    *,
    max_retries: int = 2,
    timeout_seconds: float = 20.0,
    tool_override: Optional[ToolOverrideFn] = None,
) -> tuple[dict[str, Any], list[str], bool]:
    """Executes one step with idempotency protection and safe retry semantics.

    READ steps may retry automatically on transient errors.
    WRITE/DESTRUCTIVE steps check `external_action_id` first so retries never duplicate external actions.
    """
    if step.external_action_id and step.result:
        # Already executed externally — never duplicate!
        return step.result, [], bool(step.result.get("is_demo", False))

    is_read = step.permission_category == PermissionCategory.READ
    effective_retries = max_retries if is_read else 0

    last_exc: Optional[Exception] = None
    for attempt in range(effective_retries + 1):
        step.attempts += 1
        step.started_at = utc_now()
        step.status = StepStatus.RUNNING
        db.commit()
        try:
            async with asyncio.timeout(timeout_seconds):
                if tool_override is not None:
                    res = tool_override(step)
                    if asyncio.iscoroutine(res):
                        res = await res
                    return res, [], bool(res.get("is_demo", False))

                if step.source_type == "mcp" and step.mcp_server_id:
                    server = db.scalar(
                        select(MCPServer).where(MCPServer.id == step.mcp_server_id, MCPServer.user_id == user.id)
                    )
                    if not server:
                        raise MCPServiceError("MCP server no longer exists.", code="mcp_missing")
                    tool = db.scalar(
                        select(MCPTool).where(MCPTool.server_id == server.id, MCPTool.name == step.tool_name)
                    )
                    if not tool:
                        raise MCPServiceError(f"MCP tool '{step.tool_name}' not found.", code="mcp_tool_missing")
                    res, warnings = await invoke_mcp_tool(db, server=server, tool=tool, arguments=step.parameters, user=user)
                    return res, warnings, False

                return await _execute_builtin_tool(db, user, step)
        except (IntegrationError, OAuthError, MCPServiceError, TimeoutError) as exc:
            last_exc = exc
            retryable = is_read and (
                isinstance(exc, TimeoutError)
                or (isinstance(exc, IntegrationError) and exc.retryable)
            )
            if retryable and attempt < effective_retries:
                await asyncio.sleep(0.2 * (2 ** attempt))
                continue
            break

    assert last_exc is not None
    raise last_exc


async def run_command(
    db: Session,
    user: User,
    command: str,
    context: Optional[dict[str, Any]] = None,
    *,
    tool_override: Optional[ToolOverrideFn] = None,
) -> tuple[AutomationRun, list[ApprovalRequest]]:
    """Plans, checks permissions, executes authorized steps, pauses sensitive actions for approval."""
    started = time.perf_counter()
    mcp_tools = list_enabled_mcp_tools(db, user.id)
    plan = await generate_execution_plan(command, mcp_tools, context)

    run = AutomationRun(
        user_id=user.id,
        command=command.strip(),
        intent=plan.intent,
        services_involved=plan.services_involved,
        planner_mode=plan.planner_mode,
        status=RunStatus.RUNNING,
        security_warnings=list(plan.security_warnings),
    )
    db.add(run)
    db.flush()

    created_approvals: list[ApprovalRequest] = []
    step_results: dict[str, Any] = {}
    errors: list[str] = []
    any_demo = False
    succeeded_count = 0
    failed_count = 0

    for idx, p_step in enumerate(plan.steps, start=1):
        action_hash = compute_action_hash(p_step.title, p_step.service, p_step.tool_name, p_step.parameters)
        step = AutomationStep(
            run_id=run.id,
            step_order=idx,
            title=p_step.title,
            service=p_step.service,
            tool_name=p_step.tool_name,
            source_type=p_step.source_type,
            mcp_server_id=p_step.mcp_server_id,
            permission_category=p_step.permission_category,
            parameters=p_step.parameters,
            action_hash=action_hash,
            idempotency_key=f"{run.id}:{idx}:{action_hash[:16]}",
            status=StepStatus.PENDING,
        )
        db.add(step)
        db.flush()

        # Respect cancellation
        db.refresh(run)
        if run.cancel_requested:
            step.status = StepStatus.CANCELLED
            step.error_message = "Run cancelled by user."
            continue

        # Backend permission enforcement (cannot be bypassed by AI tool calls)
        allowed, needs_approval, reason = evaluate_permission(
            db,
            user_id=user.id,
            service=step.service,
            tool_name=step.tool_name,
            category=step.permission_category,
        )

        if not allowed and not needs_approval:
            step.status = StepStatus.DENIED
            step.error_message = reason
            failed_count += 1
            errors.append(f"{step.title}: {reason}")
            record_audit(
                db,
                user_id=user.id,
                event_type="tool.blocked_permission",
                service=step.service,
                tool_name=step.tool_name,
                permission_category=step.permission_category,
                decision="blocked",
                action_hash=step.action_hash,
                details={"reason": reason},
            )
            continue

        if needs_approval or step.permission_category in {PermissionCategory.WRITE, PermissionCategory.DESTRUCTIVE}:
            step.status = StepStatus.AWAITING_APPROVAL
            approval = create_approval_request(
                db,
                user_id=user.id,
                run_id=run.id,
                step_id=step.id,
                service=step.service,
                tool_name=step.tool_name,
                action_name=step.title,
                affected_resource=p_step.affected_resource or step.service,
                permission_category=step.permission_category,
                parameters=step.parameters,
            )
            created_approvals.append(approval)
            continue

        # Execute authorized read-only step
        try:
            res, warnings, step_demo = await _execute_step_with_safety(
                db, user, step, tool_override=tool_override
            )
            any_demo = any_demo or step_demo
            step.result = res
            step.status = StepStatus.SUCCEEDED
            step.completed_at = utc_now()
            step.error_message = None
            step_results[step.tool_name] = res
            succeeded_count += 1
            if warnings:
                run.security_warnings = sorted(set([*(run.security_warnings or []), *warnings]))
            record_audit(
                db,
                user_id=user.id,
                event_type="tool.executed",
                service=step.service,
                tool_name=step.tool_name,
                permission_category=step.permission_category,
                decision="allowed",
                action_hash=step.action_hash,
                details={"run_id": run.id, "step_id": step.id, "attempts": step.attempts, "is_demo": step_demo},
            )
        except Exception as exc:
            step.status = StepStatus.FAILED
            step.completed_at = utc_now()
            step.error_message = str(exc)
            failed_count += 1
            errors.append(f"{step.title}: {exc}")
            record_audit(
                db,
                user_id=user.id,
                event_type="tool.failed",
                service=step.service,
                tool_name=step.tool_name,
                permission_category=step.permission_category,
                decision="error",
                action_hash=step.action_hash,
                details={"error": str(exc)[:300], "attempts": step.attempts},
            )

    run.is_demo = any_demo
    run.result_payload = step_results
    run.duration_ms = round((time.perf_counter() - started) * 1000, 2)

    if run.cancel_requested:
        run.status = RunStatus.CANCELLED
    elif created_approvals:
        run.status = RunStatus.AWAITING_APPROVAL
    elif failed_count > 0 and succeeded_count > 0:
        run.status = RunStatus.PARTIAL
    elif failed_count > 0 and succeeded_count == 0:
        run.status = RunStatus.FAILED
    else:
        run.status = RunStatus.COMPLETED

    run.summary = synthesize_results_summary(
        command=run.command,
        step_results=step_results,
        errors=errors,
        pending_count=len(created_approvals),
        is_demo=any_demo,
    )
    db.commit()
    db.refresh(run)
    return run, created_approvals


async def execute_approved_action(
    db: Session,
    user: User,
    approval: ApprovalRequest,
    *,
    tool_override: Optional[ToolOverrideFn] = None,
) -> dict[str, Any]:
    """Executes a previously APPROVED action after re-verifying its SHA-256 parameter hash."""
    verify_approval_before_execution(
        db,
        approval,
        service=approval.service,
        tool_name=approval.tool_name,
        action_name=approval.action_name,
        parameters=approval.parameters,
    )

    step = db.get(AutomationStep, approval.step_id) if approval.step_id else None

    # Idempotency check: if already executed, return cached result instead of repeating external write
    if approval.status == ApprovalStatus.EXECUTED and step and step.result:
        return step.result

    exec_step = step or AutomationStep(
        run_id=approval.run_id or "",
        step_order=1,
        title=approval.action_name,
        service=approval.service,
        tool_name=approval.tool_name,
        permission_category=approval.permission_category,
        parameters=approval.parameters,
        action_hash=approval.action_hash,
        idempotency_key=f"approval:{approval.id}:{approval.action_hash[:16]}",
        status=StepStatus.PENDING,
    )
    if step is not None:
        res, warnings, is_demo = await _execute_step_with_safety(
            db, user, step, max_retries=0, tool_override=tool_override
        )
        ext_id = str(res.get("message_id") or res.get("draft_id") or res.get("event_id") or res.get("issue_number") or "done")
        step.external_action_id = ext_id
        step.result = res
        step.status = StepStatus.SUCCEEDED
        step.completed_at = utc_now()
        step.error_message = None
    else:
        if tool_override is not None:
            raw = tool_override(exec_step)
            res = await raw if asyncio.iscoroutine(raw) else raw
            warnings, is_demo = [], bool(res.get("is_demo", False))
        else:
            res, warnings, is_demo = await _execute_builtin_tool(db, user, exec_step)
        ext_id = str(res.get("message_id") or res.get("draft_id") or res.get("event_id") or res.get("issue_number") or "done")

    approval.status = ApprovalStatus.EXECUTED
    approval.executed_at = utc_now()

    if approval.run_id:
        run = db.get(AutomationRun, approval.run_id)
        if run:
            merged = dict(run.result_payload or {})
            merged[step.tool_name] = res
            run.result_payload = merged
            run.is_demo = run.is_demo or is_demo
            if warnings:
                run.security_warnings = sorted(set([*(run.security_warnings or []), *warnings]))
            remaining_pending = db.scalars(
                select(ApprovalRequest).where(
                    ApprovalRequest.run_id == run.id,
                    ApprovalRequest.status == ApprovalStatus.PENDING,
                )
            ).all()
            run.status = RunStatus.AWAITING_APPROVAL if remaining_pending else RunStatus.COMPLETED
            run.summary = synthesize_results_summary(
                command=run.command,
                step_results=merged,
                errors=[],
                pending_count=len(remaining_pending),
                is_demo=run.is_demo,
            )

    record_audit(
        db,
        user_id=user.id,
        event_type="tool.executed_after_approval",
        service=approval.service,
        tool_name=approval.tool_name,
        permission_category=approval.permission_category,
        decision="approved",
        action_hash=approval.action_hash,
        details={"approval_id": approval.id, "external_action_id": ext_id, "is_demo": is_demo},
    )
    db.commit()
    return res


async def retry_failed_step(
    db: Session,
    user: User,
    run: AutomationRun,
    step: AutomationStep,
    *,
    tool_override: Optional[ToolOverrideFn] = None,
) -> AutomationStep:
    """Safely retries a failed step. Skips external re-execution if external_action_id already exists."""
    if step.external_action_id and step.result:
        step.status = StepStatus.SUCCEEDED
        db.commit()
        return step

    if step.permission_category in {PermissionCategory.WRITE, PermissionCategory.DESTRUCTIVE}:
        # Require approved snapshot before retrying any write step
        approval = db.scalar(
            select(ApprovalRequest).where(
                ApprovalRequest.step_id == step.id,
                ApprovalRequest.status == ApprovalStatus.APPROVED,
            )
        )
        if not approval:
            raise PermissionError("Write step requires valid approval before retrying.")

    res, warnings, is_demo = await _execute_step_with_safety(
        db, user, step, max_retries=1, tool_override=tool_override
    )
    step.result = res
    step.status = StepStatus.SUCCEEDED
    step.completed_at = utc_now()
    step.error_message = None
    if step.permission_category != PermissionCategory.READ:
        step.external_action_id = str(
            res.get("message_id") or res.get("draft_id") or res.get("event_id") or res.get("issue_number") or "done"
        )

    merged = dict(run.result_payload or {})
    merged[step.tool_name] = res
    run.result_payload = merged
    run.is_demo = run.is_demo or is_demo
    if warnings:
        run.security_warnings = sorted(set([*(run.security_warnings or []), *warnings]))

    all_steps = db.scalars(select(AutomationStep).where(AutomationStep.run_id == run.id)).all()
    if all(s.status == StepStatus.SUCCEEDED for s in all_steps):
        run.status = RunStatus.COMPLETED
    elif any(s.status == StepStatus.SUCCEEDED for s in all_steps):
        run.status = RunStatus.PARTIAL
    db.commit()
    db.refresh(step)
    return step
