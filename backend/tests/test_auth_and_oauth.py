from __future__ import annotations

from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import redact_secrets
from app.core.security import encrypt_secret, utc_now
from app.models.db_models import AuditLog, ConnectionStatus, OAuthConnection, User
from app.services.oauth_service import (
    OAuthError,
    get_valid_access_token,
    handle_oauth_callback,
)


def _mock_google_transport(token_status: int = 200, token_body: dict | None = None) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if "oauth2.googleapis.com/token" in str(request.url):
            return httpx.Response(
                token_status,
                json=token_body
                or {
                    "access_token": "ya29.mock-access-token",
                    "refresh_token": "1//mock-refresh-token",
                    "expires_in": 3600,
                    "scope": "openid email https://www.googleapis.com/auth/gmail.readonly",
                },
            )
        if "googleapis.com/oauth2/v3/userinfo" in str(request.url):
            return httpx.Response(200, json={"email": "alice@gmail.com", "name": "Alice"})
        return httpx.Response(404, json={"error": "not_found"})

    return httpx.MockTransport(handler)


def test_register_login_refresh_and_account_isolation(client: TestClient) -> None:
    r1 = client.post(
        "/api/auth/register",
        json={"email": "alice@kanna.dev", "full_name": "Alice", "password": "Password!123"},
    )
    assert r1.status_code == 201
    tokens = r1.json()
    alice_headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    # Duplicate register fails
    dup = client.post(
        "/api/auth/register",
        json={"email": "alice@kanna.dev", "full_name": "Alice", "password": "Password!123"},
    )
    assert dup.status_code == 409

    # Login succeeds
    login = client.post("/api/auth/login", json={"email": "alice@kanna.dev", "password": "Password!123"})
    assert login.status_code == 200

    # Refresh rotates token
    ref = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref.status_code == 200
    reused = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 401

    # Demo connect for Alice must not leak to Bob
    client.post(
        "/api/oauth/demo-connect",
        headers=alice_headers,
        json={"provider": "google", "services": ["gmail"], "include_write_scopes": False},
    )
    r2 = client.post(
        "/api/auth/register",
        json={"email": "bob@kanna.dev", "full_name": "Bob", "password": "Password!123"},
    )
    bob_headers = {"Authorization": f"Bearer {r2.json()['access_token']}"}
    bob_status = client.get("/api/oauth/status", headers=bob_headers)
    assert bob_status.status_code == 200
    assert bob_status.json()["connections"] == []


@pytest.mark.asyncio
async def test_successful_oauth_account_connection_pkce(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    start = client.post(
        "/api/oauth/start/google",
        headers=auth_headers,
        json={"services": ["gmail"], "include_write_scopes": False},
    )
    assert start.status_code == 200, start.text
    data = start.json()
    assert data["pkce_enabled"] is True
    assert "code_challenge_method=S256" in data["authorization_url"]
    assert "gmail.readonly" in data["requested_scopes"][-1]
    assert not any("gmail.send" in s for s in data["requested_scopes"])  # Least privilege!

    async with httpx.AsyncClient(transport=_mock_google_transport()) as mock_http:
        conn = await handle_oauth_callback(
            db_session,
            provider="google",
            state=data["state"],
            code="valid-auth-code",
            http_client=mock_http,
        )
    assert conn.status == ConnectionStatus.CONNECTED
    assert conn.account_email == "alice@gmail.com"
    assert conn.is_demo is False
    assert conn.access_token_encrypted != "ya29.mock-access-token"  # Encrypted at rest!

    # Reusing single-use OAuth state must fail
    with pytest.raises(OAuthError) as exc_info:
        await handle_oauth_callback(db_session, provider="google", state=data["state"], code="replay")
    assert exc_info.value.code == "state_reused"


@pytest.mark.asyncio
async def test_user_denies_oauth_permission(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    start = client.post(
        "/api/oauth/start/google",
        headers=auth_headers,
        json={"services": ["gmail", "calendar"], "include_write_scopes": True},
    )
    state = start.json()["state"]

    with pytest.raises(OAuthError) as exc_info:
        await handle_oauth_callback(
            db_session,
            provider="google",
            state=state,
            error="access_denied",
            error_description="User cancelled consent screen",
        )
    assert exc_info.value.code == "access_denied"

    audit = db_session.scalar(select(AuditLog).where(AuditLog.event_type == "oauth.denied"))
    assert audit is not None
    assert audit.decision == "denied"


@pytest.mark.asyncio
async def test_expired_token_refresh_failure_marks_expired_or_revoked(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    user = db_session.scalar(select(User).where(User.email == "tester@kanna.dev"))
    assert user is not None

    conn = OAuthConnection(
        user_id=user.id,
        provider="google",
        services=["gmail"],
        access_token_encrypted=encrypt_secret("ya29.expired-token"),
        refresh_token_encrypted=encrypt_secret("1//stale-refresh"),
        granted_scopes=["https://www.googleapis.com/auth/gmail.readonly"],
        token_expires_at=utc_now() - timedelta(minutes=10),
        status=ConnectionStatus.CONNECTED,
        is_demo=False,
    )
    db_session.add(conn)
    db_session.commit()

    revoked_transport = _mock_google_transport(
        token_status=400, token_body={"error": "invalid_grant", "error_description": "Token has been revoked."}
    )
    async with httpx.AsyncClient(transport=revoked_transport) as mock_http:
        with pytest.raises(OAuthError) as exc_info:
            await get_valid_access_token(db_session, conn, http_client=mock_http)
    assert exc_info.value.code == "token_revoked"
    assert conn.status == ConnectionStatus.REVOKED


def test_secret_log_redaction() -> None:
    sample = "Authorization: Bearer ya29.supersecretvalue12345 api_key=sk-1234567890abcdef123456"
    redacted = redact_secrets(sample)
    assert "supersecretvalue" not in redacted
    assert "sk-1234567890abcdef123456" not in redacted
    assert "[REDACTED" in redacted
