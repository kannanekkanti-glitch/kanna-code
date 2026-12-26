from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.db_models import MCPServer, MCPTool, MCPTransportType, PermissionCategory, User
from app.services.mcp_service import MCPServiceError, invoke_mcp_tool, validate_tool_arguments


def test_ssrf_blocks_metadata_and_private_ips(client: TestClient, auth_headers: dict[str, str]) -> None:
    for bad_url in [
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://127.0.0.1:9000/mcp",
        "https://10.0.0.5/mcp",
        "file:///etc/passwd",
    ]:
        resp = client.post(
            "/api/mcp/servers",
            headers=auth_headers,
            json={
                "name": "Bad SSRF Server",
                "transport": "streamable_http",
                "endpoint_url": bad_url,
                "trusted_by_user": True,
            },
        )
        assert resp.status_code == 400, f"Expected SSRF block for {bad_url}, got {resp.status_code}: {resp.text}"
        assert resp.json()["detail"]["code"] == "ssrf_blocked"


def test_untrusted_server_and_stdio_consent_enforced(client: TestClient, auth_headers: dict[str, str]) -> None:
    # Add untrusted remote server
    add_resp = client.post(
        "/api/mcp/servers",
        headers=auth_headers,
        json={
            "name": "External MCP",
            "transport": "streamable_http",
            "endpoint_url": "https://mcp.example.com/mcp",
            "trusted_by_user": False,
        },
    )
    assert add_resp.status_code == 201
    server_id = add_resp.json()["id"]

    # Connect must fail while untrusted
    conn_resp = client.post(f"/api/mcp/servers/{server_id}/connect", headers=auth_headers)
    assert conn_resp.status_code == 403
    assert conn_resp.json()["detail"]["code"] == "server_untrusted"

    # Shell executable blocked for stdio
    bad_stdio = client.post(
        "/api/mcp/servers",
        headers=auth_headers,
        json={
            "name": "Shell Trap",
            "transport": "stdio",
            "command": "powershell.exe",
            "args": ["-c", "whoami"],
            "trusted_by_user": True,
            "stdio_execution_consent": True,
        },
    )
    assert bad_stdio.status_code == 400
    assert bad_stdio.json()["detail"]["code"] == "unsafe_command"

    # Stdio without explicit consent blocked on connect
    stdio_resp = client.post(
        "/api/mcp/servers",
        headers=auth_headers,
        json={
            "name": "Local Kanna MCP",
            "transport": "stdio",
            "command": "python",
            "args": ["-m", "app.mcp_servers.kanna_builtin_mcp"],
            "trusted_by_user": True,
            "stdio_execution_consent": False,
        },
    )
    assert stdio_resp.status_code == 201
    stdio_id = stdio_resp.json()["id"]
    connect_stdio = client.post(f"/api/mcp/servers/{stdio_id}/connect", headers=auth_headers)
    assert connect_stdio.status_code == 403
    assert connect_stdio.json()["detail"]["code"] == "stdio_consent_required"


@pytest.mark.asyncio
async def test_mcp_server_disconnected_blocks_tool_execution(
    db_session: Session, client: TestClient, auth_headers: dict[str, str]
) -> None:
    from sqlalchemy import select

    user = db_session.scalar(select(User).where(User.email == "tester@kanna.dev"))
    assert user is not None

    server = MCPServer(
        user_id=user.id,
        name="Offline MCP",
        transport=MCPTransportType.STREAMABLE_HTTP,
        endpoint_url="https://mcp.example.com/mcp",
        trusted_by_user=True,
    )
    db_session.add(server)
    db_session.flush()
    tool = MCPTool(
        server_id=server.id,
        name="fetch_notes",
        description="Read notes",
        input_schema={"type": "object", "properties": {"topic": {"type": "string"}}, "required": ["topic"]},
        permission_category=PermissionCategory.READ,
        enabled=True,
    )
    db_session.add(tool)
    db_session.commit()

    with pytest.raises(MCPServiceError) as exc_info:
        await invoke_mcp_tool(db_session, server=server, tool=tool, arguments={"topic": "security"}, user=user)
    assert exc_info.value.code == "mcp_disconnected"

    # Schema validation rejects missing required parameter
    with pytest.raises(MCPServiceError) as schema_exc:
        validate_tool_arguments(tool.input_schema, {})
    assert schema_exc.value.code == "invalid_tool_input"
