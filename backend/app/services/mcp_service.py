from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Optional

import jsonschema
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    SSRFBlockedError,
    decrypt_secret,
    encrypt_secret,
    sanitize_untrusted_payload,
    utc_now,
    validate_remote_url,
)
from app.models.db_models import (
    ConnectionStatus,
    MCPServer,
    MCPTool,
    MCPTransportType,
    PermissionCategory,
    User,
)
from app.services.permission_service import record_audit


class MCPServiceError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 400, code: str = "mcp_error") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


# Conservative executable allowlist check for warnings/safety; arbitrary shell execution is blocked.
_DISALLOWED_STDIO_SHELLS = {"sh", "bash", "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh", "zsh"}


def _infer_permission_category(tool_name: str, description: str, default_cat: PermissionCategory) -> PermissionCategory:
    combined = f"{tool_name} {description}".lower()
    if any(k in combined for k in ("delete", "remove", "drop", "destroy", "purge", "revoke", "wipe")):
        return PermissionCategory.DESTRUCTIVE
    if any(k in combined for k in ("send", "create", "update", "write", "post", "modify", "edit", "patch", "draft")):
        return PermissionCategory.WRITE
    if any(k in combined for k in ("get", "list", "read", "search", "find", "check", "view", "fetch", "summar")):
        return PermissionCategory.READ
    return default_cat


def _validate_server_config(server_data: dict[str, Any]) -> None:
    settings = get_settings()
    transport = server_data["transport"]

    if transport == MCPTransportType.STREAMABLE_HTTP:
        url = server_data.get("endpoint_url")
        if not url:
            raise MCPServiceError("Streamable HTTP MCP server requires an endpoint_url.")
        allow_private = bool(server_data.get("allow_private_network", False)) and settings.mcp_allow_private_network_http
        if server_data.get("allow_private_network") and not settings.mcp_allow_private_network_http:
            # Allow explicit opt-in per-server only if backend policy allows it; still guard metadata IPs.
            allow_private = False
        try:
            validate_remote_url(
                url,
                allow_private_network=allow_private,
                allow_http_in_dev=True,
            )
        except SSRFBlockedError as exc:
            raise MCPServiceError(str(exc), status_code=400, code="ssrf_blocked") from exc

    elif transport == MCPTransportType.STDIO:
        if not settings.mcp_allow_local_stdio:
            raise MCPServiceError(
                "Local stdio MCP servers are disabled by server policy.",
                status_code=403,
                code="stdio_disabled",
            )
        command = (server_data.get("command") or "").strip()
        if not command:
            raise MCPServiceError("Local stdio MCP server requires a command executable.")
        base_exe = os.path.basename(command).lower()
        if base_exe in _DISALLOWED_STDIO_SHELLS:
            raise MCPServiceError(
                f"Direct shell executable '{base_exe}' is blocked for security. Specify the MCP server executable directly.",
                status_code=400,
                code="unsafe_command",
            )


def create_mcp_server(db: Session, user: User, payload: dict[str, Any]) -> MCPServer:
    _validate_server_config(payload)

    auth_headers = payload.get("auth_headers") or {}
    env = payload.get("env") or {}
    server = MCPServer(
        user_id=user.id,
        name=payload["name"].strip(),
        description=(payload.get("description") or "").strip(),
        transport=payload["transport"],
        endpoint_url=payload.get("endpoint_url"),
        auth_headers_encrypted=encrypt_secret(json.dumps(auth_headers)) if auth_headers else "",
        command=payload.get("command"),
        args=payload.get("args") or [],
        env_encrypted=encrypt_secret(json.dumps(env)) if env else "",
        # Never automatically trust unknown MCP servers
        trusted_by_user=bool(payload.get("trusted_by_user", False)),
        stdio_execution_consent=bool(payload.get("stdio_execution_consent", False)),
        default_permission=payload.get("default_permission", PermissionCategory.READ),
        allow_private_network=bool(payload.get("allow_private_network", False)),
        status=ConnectionStatus.DISCONNECTED,
    )
    db.add(server)
    record_audit(
        db,
        user_id=user.id,
        event_type="mcp.server_added",
        service=f"mcp:{server.name}",
        decision="allowed",
        details={
            "transport": server.transport.value,
            "trusted_by_user": server.trusted_by_user,
            "stdio_execution_consent": server.stdio_execution_consent,
        },
    )
    db.commit()
    db.refresh(server)
    return server


@asynccontextmanager
async def _open_mcp_session(server: MCPServer) -> AsyncIterator[Any]:
    """Opens a real MCP ClientSession using the official `mcp` Python SDK."""
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
    from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

    settings = get_settings()
    if not server.trusted_by_user:
        raise MCPServiceError(
            "This MCP server is untrusted. Explicitly mark it as trusted before connecting.",
            status_code=403,
            code="server_untrusted",
        )

    if server.transport == MCPTransportType.STREAMABLE_HTTP:
        if not server.endpoint_url:
            raise MCPServiceError("Missing endpoint_url for Streamable HTTP server.")
        allow_private = server.allow_private_network and settings.mcp_allow_private_network_http
        try:
            validate_remote_url(server.endpoint_url, allow_private_network=allow_private, allow_http_in_dev=True)
        except SSRFBlockedError as exc:
            raise MCPServiceError(str(exc), status_code=400, code="ssrf_blocked") from exc

        headers: dict[str, str] = {}
        if server.auth_headers_encrypted:
            headers = json.loads(decrypt_secret(server.auth_headers_encrypted))

        async with create_mcp_http_client(headers=headers or None) as http_client:
            async with streamable_http_client(server.endpoint_url, http_client=http_client) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    yield session
        return

    # Local stdio transport
    if not settings.mcp_allow_local_stdio:
        raise MCPServiceError("Local stdio MCP servers are disabled by policy.", status_code=403, code="stdio_disabled")
    if not server.stdio_execution_consent:
        raise MCPServiceError(
            "Explicit user consent is required before executing a local stdio MCP server command.",
            status_code=403,
            code="stdio_consent_required",
        )
    if not server.command:
        raise MCPServiceError("Missing command for local stdio MCP server.")

    env_override: dict[str, str] = {}
    if server.env_encrypted:
        env_override = json.loads(decrypt_secret(server.env_encrypted))
    merged_env = {**env_override} if env_override else None

    params = StdioServerParameters(command=server.command, args=list(server.args or []), env=merged_env)
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            yield session


def _extract_tool_schema(tool_obj: Any) -> dict[str, Any]:
    # Support both mcp v2 (input_schema) and mcp v1 (inputSchema)
    schema = getattr(tool_obj, "input_schema", None)
    if schema is None:
        schema = getattr(tool_obj, "inputSchema", None)
    if isinstance(schema, dict):
        return schema
    if hasattr(schema, "model_dump"):
        return schema.model_dump()
    return {"type": "object", "properties": {}}


def _extract_capabilities(init_result: Any) -> dict[str, Any]:
    caps = getattr(init_result, "capabilities", None)
    if caps is None:
        return {}
    if hasattr(caps, "model_dump"):
        return caps.model_dump(exclude_none=True)
    return dict(caps) if isinstance(caps, dict) else {"raw": str(caps)}


async def connect_and_discover_tools(db: Session, server: MCPServer, user: User) -> MCPServer:
    """Connects to an MCP server, negotiates capabilities, and discovers available tools."""
    settings = get_settings()
    try:
        async with asyncio.timeout(settings.mcp_request_timeout_seconds):
            async with _open_mcp_session(server) as session:
                init_result = await session.initialize()
                protocol_version = str(getattr(init_result, "protocolVersion", None) or getattr(init_result, "protocol_version", "unknown"))
                capabilities = _extract_capabilities(init_result)
                tools_result = await session.list_tools()
                discovered = list(getattr(tools_result, "tools", []) or [])
    except MCPServiceError as exc:
        server.status = ConnectionStatus.ERROR
        server.last_error = str(exc)
        db.commit()
        raise
    except TimeoutError as exc:
        server.status = ConnectionStatus.ERROR
        server.last_error = "Connection to MCP server timed out."
        db.commit()
        raise MCPServiceError(server.last_error, status_code=504, code="mcp_timeout") from exc
    except Exception as exc:
        server.status = ConnectionStatus.ERROR
        server.last_error = f"Failed to connect to MCP server: {type(exc).__name__}: {exc}"
        record_audit(
            db,
            user_id=user.id,
            event_type="mcp.connect_failed",
            service=f"mcp:{server.id}",
            decision="error",
            details={"error": server.last_error[:300]},
        )
        db.commit()
        raise MCPServiceError(server.last_error, status_code=502, code="mcp_connect_failed") from exc

    server.status = ConnectionStatus.CONNECTED
    server.protocol_version = protocol_version
    server.capabilities = capabilities
    server.last_error = None
    server.last_connected_at = utc_now()

    existing_tools = {t.name: t for t in server.tools}
    for t_obj in discovered:
        t_name = str(t_obj.name)
        t_desc = str(getattr(t_obj, "description", "") or "")
        t_schema = _extract_tool_schema(t_obj)
        inferred_cat = _infer_permission_category(t_name, t_desc, server.default_permission)
        if t_name in existing_tools:
            tool_row = existing_tools[t_name]
            tool_row.description = t_desc
            tool_row.input_schema = t_schema
            tool_row.discovered_at = utc_now()
        else:
            db.add(
                MCPTool(
                    server_id=server.id,
                    name=t_name,
                    description=t_desc,
                    input_schema=t_schema,
                    permission_category=inferred_cat,
                    enabled=True,
                    requires_approval=inferred_cat != PermissionCategory.READ,
                    discovered_at=utc_now(),
                )
            )

    record_audit(
        db,
        user_id=user.id,
        event_type="mcp.connected",
        service=f"mcp:{server.id}",
        decision="allowed",
        details={
            "server_name": server.name,
            "protocol_version": protocol_version,
            "tool_count": len(discovered),
        },
    )
    db.commit()
    db.refresh(server)
    return server


def disconnect_mcp_server(db: Session, server: MCPServer, user: User) -> MCPServer:
    server.status = ConnectionStatus.DISCONNECTED
    server.last_error = None
    record_audit(
        db,
        user_id=user.id,
        event_type="mcp.disconnected",
        service=f"mcp:{server.id}",
        decision="allowed",
        details={"server_name": server.name},
    )
    db.commit()
    db.refresh(server)
    return server


def validate_tool_arguments(schema: dict[str, Any], arguments: dict[str, Any]) -> None:
    if not schema:
        return
    try:
        jsonschema.validate(instance=arguments, schema=schema)
    except jsonschema.ValidationError as exc:
        raise MCPServiceError(
            f"Invalid tool arguments: {exc.message}",
            status_code=400,
            code="invalid_tool_input",
        ) from exc


async def invoke_mcp_tool(
    db: Session,
    *,
    server: MCPServer,
    tool: MCPTool,
    arguments: dict[str, Any],
    user: User,
) -> tuple[dict[str, Any], list[str]]:
    """Validates tool state + schema and calls a tool on a connected, trusted MCP server."""
    if server.status != ConnectionStatus.CONNECTED:
        raise MCPServiceError(
            f"MCP server '{server.name}' is disconnected. Connect it before running tools.",
            status_code=409,
            code="mcp_disconnected",
        )
    if not tool.enabled:
        raise MCPServiceError(
            f"MCP tool '{tool.name}' on '{server.name}' is disabled.",
            status_code=403,
            code="mcp_tool_disabled",
        )
    validate_tool_arguments(tool.input_schema, arguments)

    settings = get_settings()
    try:
        async with asyncio.timeout(settings.mcp_request_timeout_seconds):
            async with _open_mcp_session(server) as session:
                await session.initialize()
                result = await session.call_tool(tool.name, arguments=arguments)
    except TimeoutError as exc:
        raise MCPServiceError(
            f"MCP tool '{tool.name}' timed out.",
            status_code=504,
            code="mcp_timeout",
        ) from exc
    except MCPServiceError:
        raise
    except Exception as exc:
        server.status = ConnectionStatus.ERROR
        server.last_error = f"Tool execution error: {type(exc).__name__}: {exc}"
        db.commit()
        raise MCPServiceError(server.last_error, status_code=502, code="mcp_tool_failed") from exc

    content_blocks = []
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        content_blocks.append(text if text is not None else str(item))

    payload = {
        "server": server.name,
        "tool": tool.name,
        "is_error": bool(getattr(result, "isError", False) or getattr(result, "is_error", False)),
        "content": content_blocks,
        "structured": getattr(result, "structuredContent", None) or getattr(result, "structured_content", None),
    }
    sanitized, warnings = sanitize_untrusted_payload(payload, source_label=f"mcp:{server.name}:{tool.name}")
    return sanitized, warnings


def list_enabled_mcp_tools(db: Session, user_id: str) -> list[dict[str, Any]]:
    rows = db.execute(
        select(MCPTool, MCPServer)
        .join(MCPServer, MCPTool.server_id == MCPServer.id)
        .where(
            MCPServer.user_id == user_id,
            MCPServer.status == ConnectionStatus.CONNECTED,
            MCPServer.trusted_by_user.is_(True),
            MCPTool.enabled.is_(True),
        )
    ).all()
    catalog: list[dict[str, Any]] = []
    for tool, server in rows:
        catalog.append(
            {
                "server_id": server.id,
                "server_name": server.name,
                "tool_id": tool.id,
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.input_schema,
                "permission_category": tool.permission_category.value,
                "requires_approval": tool.requires_approval,
                "service": f"mcp:{server.id}",
            }
        )
    return catalog
