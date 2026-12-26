from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.db_models import MCPServer, MCPTool, User
from app.schemas.api_schemas import (
    MCPServerCreate,
    MCPServerOut,
    MCPServerUpdate,
    MCPToolOut,
    MCPToolUpdate,
)
from app.services.mcp_service import (
    MCPServiceError,
    connect_and_discover_tools,
    create_mcp_server,
    disconnect_mcp_server,
    _validate_server_config,
)
from app.services.permission_service import record_audit

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


def _get_user_server(db: Session, user: User, server_id: str) -> MCPServer:
    server = db.scalar(select(MCPServer).where(MCPServer.id == server_id, MCPServer.user_id == user.id))
    if not server:
        raise HTTPException(status_code=404, detail="MCP server not found.")
    return server


@router.get("/servers", response_model=list[MCPServerOut])
def list_servers(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[MCPServer]:
    return list(db.scalars(select(MCPServer).where(MCPServer.user_id == user.id)).all())


@router.post("/servers", response_model=MCPServerOut, status_code=status.HTTP_201_CREATED)
def add_server(
    payload: MCPServerCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MCPServer:
    try:
        return create_mcp_server(db, user, payload.model_dump())
    except MCPServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}) from exc


@router.patch("/servers/{server_id}", response_model=MCPServerOut)
def update_server(
    server_id: str,
    payload: MCPServerUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MCPServer:
    server = _get_user_server(db, user, server_id)
    data = payload.model_dump(exclude_unset=True)
    if "endpoint_url" in data and data["endpoint_url"]:
        try:
            _validate_server_config(
                {
                    "transport": server.transport,
                    "endpoint_url": data["endpoint_url"],
                    "allow_private_network": data.get("allow_private_network", server.allow_private_network),
                }
            )
        except MCPServiceError as exc:
            raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}) from exc

    if "auth_headers" in data and data["auth_headers"] is not None:
        import json
        from app.core.security import encrypt_secret
        server.auth_headers_encrypted = encrypt_secret(json.dumps(data.pop("auth_headers")))
    for k, v in data.items():
        setattr(server, k, v)
    record_audit(
        db,
        user_id=user.id,
        event_type="mcp.server_updated",
        service=f"mcp:{server.id}",
        decision="allowed",
        details={"updated_fields": list(data.keys())},
    )
    db.commit()
    db.refresh(server)
    return server


@router.post("/servers/{server_id}/connect", response_model=MCPServerOut)
async def connect_server(
    server_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MCPServer:
    server = _get_user_server(db, user, server_id)
    try:
        return await connect_and_discover_tools(db, server, user)
    except MCPServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}) from exc


@router.post("/servers/{server_id}/disconnect", response_model=MCPServerOut)
def disconnect_server(
    server_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MCPServer:
    server = _get_user_server(db, user, server_id)
    return disconnect_mcp_server(db, server, user)


@router.delete("/servers/{server_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_server(
    server_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    server = _get_user_server(db, user, server_id)
    record_audit(
        db,
        user_id=user.id,
        event_type="mcp.server_deleted",
        service=f"mcp:{server.id}",
        decision="allowed",
        details={"name": server.name},
    )
    db.delete(server)
    db.commit()


@router.patch("/servers/{server_id}/tools/{tool_id}", response_model=MCPToolOut)
def update_tool(
    server_id: str,
    tool_id: str,
    payload: MCPToolUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MCPTool:
    server = _get_user_server(db, user, server_id)
    tool = db.scalar(select(MCPTool).where(MCPTool.id == tool_id, MCPTool.server_id == server.id))
    if not tool:
        raise HTTPException(status_code=404, detail="MCP tool not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(tool, k, v)
    record_audit(
        db,
        user_id=user.id,
        event_type="mcp.tool_updated",
        service=f"mcp:{server.id}",
        tool_name=tool.name,
        permission_category=tool.permission_category,
        decision="allowed" if tool.enabled else "denied",
        details={"enabled": tool.enabled, "requires_approval": tool.requires_approval},
    )
    db.commit()
    db.refresh(tool)
    return tool
