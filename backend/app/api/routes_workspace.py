from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.db_models import User
from app.services.permission_service import record_audit
from app.services.workspace_service import (
    WorkspaceError,
    compute_unified_diff,
    delete_workspace_entry,
    get_git_summary,
    list_file_tree,
    read_workspace_file,
    run_coding_agent_plan,
    run_terminal_command,
    search_workspace,
    write_workspace_file,
)

router = APIRouter(prefix="/api/workspace", tags=["workspace"])


class FileWriteRequest(BaseModel):
    path: str = Field(min_length=1, max_length=300)
    content: str = Field(default="")


class DiffPreviewRequest(BaseModel):
    path: str = Field(min_length=1, max_length=300)
    new_content: str = Field(default="")


class TerminalRequest(BaseModel):
    command: str = Field(min_length=1, max_length=500)
    allow_destructive: bool = False


class AgentPromptRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)


@router.get("/tree")
def workspace_tree(_user: User = Depends(get_current_user)) -> dict[str, object]:
    return list_file_tree()


@router.get("/file")
def workspace_read(path: str = Query(..., min_length=1), _user: User = Depends(get_current_user)) -> dict[str, object]:
    try:
        return read_workspace_file(path)
    except WorkspaceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}) from exc


@router.put("/file")
def workspace_write(
    payload: FileWriteRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    try:
        res = write_workspace_file(payload.path, payload.content)
        record_audit(
            db,
            user_id=user.id,
            event_type="workspace.file_written",
            service="workspace",
            tool_name="workspace.write_file",
            decision="allowed",
            details={"path": res["path"], "created": res["created"], "additions": res["additions"], "deletions": res["deletions"]},
        )
        db.commit()
        return res
    except WorkspaceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}) from exc


@router.delete("/file")
def workspace_delete(
    path: str = Query(..., min_length=1),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    try:
        res = delete_workspace_entry(path)
        record_audit(
            db,
            user_id=user.id,
            event_type="workspace.file_deleted",
            service="workspace",
            tool_name="workspace.delete_file",
            decision="allowed",
            details={"path": res["path"]},
        )
        db.commit()
        return res
    except WorkspaceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}) from exc


@router.post("/diff")
def workspace_diff(payload: DiffPreviewRequest, _user: User = Depends(get_current_user)) -> dict[str, object]:
    old = ""
    try:
        old = read_workspace_file(payload.path)["content"]
    except WorkspaceError as exc:
        if exc.status_code != 404:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return compute_unified_diff(payload.path, old, payload.new_content)


@router.get("/search")
def workspace_search(q: str = Query(""), _user: User = Depends(get_current_user)) -> dict[str, object]:
    return search_workspace(q)


@router.get("/git")
def workspace_git(_user: User = Depends(get_current_user)) -> dict[str, object]:
    return get_git_summary()


@router.post("/terminal")
def workspace_terminal(
    payload: TerminalRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    try:
        res = run_terminal_command(payload.command, allow_destructive=payload.allow_destructive)
        record_audit(
            db,
            user_id=user.id,
            event_type="workspace.terminal_run",
            service="terminal",
            tool_name="terminal.run",
            decision="allowed" if res["executed"] else "blocked",
            details={"command": payload.command[:160], "exit_code": res["exit_code"]},
        )
        db.commit()
        return res
    except WorkspaceError as exc:
        record_audit(
            db,
            user_id=user.id,
            event_type="workspace.terminal_blocked",
            service="terminal",
            tool_name="terminal.run",
            decision="blocked",
            details={"command": payload.command[:160], "reason": str(exc)},
        )
        db.commit()
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}) from exc


@router.post("/agent")
def workspace_agent(
    payload: AgentPromptRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    try:
        res = run_coding_agent_plan(payload.prompt)
        record_audit(
            db,
            user_id=user.id,
            event_type="workspace.agent_prompt",
            service="agent",
            tool_name=f"agent.{res.get('mode', 'workspace')}",
            decision="allowed",
            details={"prompt": payload.prompt[:160]},
        )
        db.commit()
        return res
    except WorkspaceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
