from __future__ import annotations

from datetime import timedelta
from typing import Any, Optional
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    decrypt_secret,
    encrypt_secret,
    generate_oauth_state,
    generate_pkce_pair,
    hash_token_identifier,
    utc_now,
)
from app.models.db_models import (
    AuditLog,
    ConnectionStatus,
    OAuthConnection,
    OAuthState,
    PermissionCategory,
    PermissionGrant,
    User,
)

# Official OAuth 2.0 endpoints
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"

GITHUB_AUTH_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_USER_URL = "https://api.github.com/user"

# Least-privilege incremental scopes
GOOGLE_SERVICE_SCOPES: dict[str, dict[str, list[str]]] = {
    "gmail": {
        "read": ["openid", "email", "profile", "https://www.googleapis.com/auth/gmail.readonly"],
        "write": [
            "https://www.googleapis.com/auth/gmail.compose",
            "https://www.googleapis.com/auth/gmail.send",
        ],
    },
    "calendar": {
        "read": ["openid", "email", "profile", "https://www.googleapis.com/auth/calendar.readonly"],
        "write": ["https://www.googleapis.com/auth/calendar.events"],
    },
}

GITHUB_SERVICE_SCOPES: dict[str, list[str]] = {
    "read": ["read:user", "user:email", "repo"],
    # Fine-grained GitHub App permissions are configured in the GitHub App settings;
    # for classic OAuth fallback, `repo` covers reading and creating issues on authorized repos.
    "write": ["read:user", "user:email", "repo"],
}


class OAuthError(ValueError):
    def __init__(self, message: str, *, status_code: int = 400, code: str = "oauth_error") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def _validate_redirect_uri(redirect_uri: str) -> str:
    settings = get_settings()
    allowed = settings.allowed_redirect_uri_list
    if redirect_uri not in allowed:
        raise OAuthError(
            f"Redirect URI '{redirect_uri}' is not in the server allowlist.",
            status_code=400,
            code="invalid_redirect_uri",
        )
    return redirect_uri


def compute_requested_scopes(provider: str, services: list[str], include_write_scopes: bool) -> list[str]:
    scopes: list[str] = []
    if provider == "google":
        for svc in services:
            cfg = GOOGLE_SERVICE_SCOPES.get(svc)
            if not cfg:
                raise OAuthError(f"Unsupported Google service '{svc}'.")
            scopes.extend(cfg["read"])
            if include_write_scopes:
                scopes.extend(cfg["write"])
    elif provider == "github":
        scopes.extend(GITHUB_SERVICE_SCOPES["write" if include_write_scopes else "read"])
    else:
        raise OAuthError(f"Unsupported OAuth provider '{provider}'.")
    # Preserve order while deduplicating
    return list(dict.fromkeys(scopes))


def _sync_permission_grants(
    db: Session,
    user_id: str,
    services: list[str],
    *,
    read_granted: bool,
    write_granted: bool,
) -> None:
    for service in services:
        for category, is_granted, req_approval in (
            (PermissionCategory.READ, read_granted, False),
            (PermissionCategory.WRITE, write_granted, True),
            (PermissionCategory.DESTRUCTIVE, False, True),
        ):
            grant = db.scalar(
                select(PermissionGrant).where(
                    PermissionGrant.user_id == user_id,
                    PermissionGrant.service == service,
                    PermissionGrant.category == category,
                )
            )
            if grant:
                grant.granted = is_granted
                grant.require_approval = req_approval
            else:
                db.add(
                    PermissionGrant(
                        user_id=user_id,
                        service=service,
                        category=category,
                        granted=is_granted,
                        require_approval=req_approval,
                    )
                )


def start_oauth_flow(
    db: Session,
    user: User,
    provider: str,
    services: list[str],
    include_write_scopes: bool = False,
    redirect_uri: Optional[str] = None,
) -> dict[str, Any]:
    settings = get_settings()
    if provider == "google":
        if not settings.google_configured:
            raise OAuthError(
                "Google OAuth is not configured on the backend. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env, or use clearly labelled Demo Mode.",
                status_code=503,
                code="google_not_configured",
            )
        target_redirect = _validate_redirect_uri(redirect_uri or settings.google_redirect_uri)
        client_id = settings.google_client_id
    elif provider == "github":
        if not settings.github_configured:
            raise OAuthError(
                "GitHub App/OAuth is not configured on the backend. Set GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET in .env, or use clearly labelled Demo Mode.",
                status_code=503,
                code="github_not_configured",
            )
        target_redirect = _validate_redirect_uri(redirect_uri or settings.github_redirect_uri)
        client_id = settings.github_client_id
    else:
        raise OAuthError(f"Unsupported provider '{provider}'.")

    scopes = compute_requested_scopes(provider, services, include_write_scopes)
    state = generate_oauth_state()
    code_verifier, code_challenge = generate_pkce_pair()

    oauth_state = OAuthState(
        user_id=user.id,
        provider=provider,
        state_hash=hash_token_identifier(state),
        code_verifier_encrypted=encrypt_secret(code_verifier),
        redirect_uri=target_redirect,
        requested_scopes=scopes,
        requested_services=services,
        expires_at=utc_now() + timedelta(minutes=settings.oauth_state_expire_minutes),
    )
    db.add(oauth_state)
    db.add(
        AuditLog(
            user_id=user.id,
            event_type="oauth.start",
            service=provider,
            decision="pending",
            details={"services": services, "scopes": scopes, "pkce": True},
        )
    )
    db.commit()

    if provider == "google":
        params = {
            "client_id": client_id,
            "redirect_uri": target_redirect,
            "response_type": "code",
            "scope": " ".join(scopes),
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "include_granted_scopes": "true",
            "prompt": "consent",
        }
        auth_url = f"{GOOGLE_AUTH_URL}?{urlencode(params)}"
    else:
        params = {
            "client_id": client_id,
            "redirect_uri": target_redirect,
            "scope": " ".join(scopes),
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        auth_url = f"{GITHUB_AUTH_URL}?{urlencode(params)}"

    return {
        "provider": provider,
        "authorization_url": auth_url,
        "state": state,
        "requested_scopes": scopes,
        "pkce_enabled": True,
    }


async def handle_oauth_callback(
    db: Session,
    provider: str,
    state: str,
    code: Optional[str] = None,
    error: Optional[str] = None,
    error_description: Optional[str] = None,
    http_client: Optional[httpx.AsyncClient] = None,
) -> OAuthConnection:
    """Validates OAuth state + redirect URI + PKCE verifier and exchanges code for tokens."""
    if not state:
        raise OAuthError("Missing OAuth state parameter.", code="invalid_state")

    oauth_state = db.scalar(
        select(OAuthState).where(
            OAuthState.state_hash == hash_token_identifier(state),
            OAuthState.provider == provider,
        )
    )
    if not oauth_state:
        raise OAuthError("Invalid OAuth state parameter.", code="invalid_state")
    if oauth_state.used:
        raise OAuthError("OAuth state has already been consumed.", code="state_reused")

    expires_at = oauth_state.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=utc_now().tzinfo)
    if expires_at <= utc_now():
        oauth_state.used = True
        db.commit()
        raise OAuthError("OAuth authorization session expired. Please try again.", code="state_expired")

    # Mark single-use state consumed immediately
    oauth_state.used = True

    if error:
        db.add(
            AuditLog(
                user_id=oauth_state.user_id,
                event_type="oauth.denied",
                service=provider,
                decision="denied",
                details={"error": error, "description": error_description or "User denied permission."},
            )
        )
        db.commit()
        raise OAuthError(
            f"Authorization was denied by the user or provider: {error_description or error}",
            status_code=403,
            code="access_denied",
        )

    if not code:
        db.commit()
        raise OAuthError("Missing authorization code.", code="missing_code")

    _validate_redirect_uri(oauth_state.redirect_uri)
    code_verifier = decrypt_secret(oauth_state.code_verifier_encrypted)
    settings = get_settings()

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=15.0)
    try:
        if provider == "google":
            token_resp = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "code": code,
                    "code_verifier": code_verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": oauth_state.redirect_uri,
                },
                headers={"Accept": "application/json"},
            )
            if token_resp.status_code >= 400:
                raise OAuthError(
                    "Failed to exchange Google authorization code for tokens.",
                    status_code=502,
                    code="token_exchange_failed",
                )
            token_data = token_resp.json()
            access_token = token_data.get("access_token", "")
            refresh_token = token_data.get("refresh_token", "")
            expires_in = token_data.get("expires_in", 3600)
            granted_scopes = (token_data.get("scope") or "").split() or list(oauth_state.requested_scopes)

            account_email = None
            account_label = "Google Account"
            try:
                profile_resp = await client.get(
                    GOOGLE_USERINFO_URL,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                if profile_resp.status_code == 200:
                    prof = profile_resp.json()
                    account_email = prof.get("email")
                    account_label = prof.get("name") or account_email or account_label
            except Exception:
                pass
        elif provider == "github":
            token_resp = await client.post(
                GITHUB_TOKEN_URL,
                data={
                    "client_id": settings.github_client_id,
                    "client_secret": settings.github_client_secret,
                    "code": code,
                    "code_verifier": code_verifier,
                    "redirect_uri": oauth_state.redirect_uri,
                },
                headers={"Accept": "application/json"},
            )
            if token_resp.status_code >= 400:
                raise OAuthError(
                    "Failed to exchange GitHub authorization code for tokens.",
                    status_code=502,
                    code="token_exchange_failed",
                )
            token_data = token_resp.json()
            if token_data.get("error"):
                raise OAuthError(
                    f"GitHub token exchange failed: {token_data.get('error_description') or token_data['error']}",
                    status_code=400,
                    code="token_exchange_failed",
                )
            access_token = token_data.get("access_token", "")
            refresh_token = token_data.get("refresh_token", "")
            expires_in = token_data.get("expires_in")
            raw_scope = token_data.get("scope", "")
            granted_scopes = [s.strip() for s in raw_scope.replace(",", " ").split() if s.strip()] or list(
                oauth_state.requested_scopes
            )

            account_email = None
            account_label = "GitHub Account"
            try:
                profile_resp = await client.get(
                    GITHUB_USER_URL,
                    headers={"Authorization": f"Bearer {access_token}", "Accept": "application/vnd.github+json"},
                )
                if profile_resp.status_code == 200:
                    prof = profile_resp.json()
                    account_email = prof.get("email")
                    account_label = prof.get("login") or account_label
            except Exception:
                pass
        else:
            raise OAuthError(f"Unsupported provider '{provider}'.")
    finally:
        if owns_client:
            await client.aclose()

    if not access_token:
        raise OAuthError("Provider did not return an access token.", status_code=502, code="missing_access_token")

    conn = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == oauth_state.user_id,
            OAuthConnection.provider == provider,
        )
    )
    token_expires_at = utc_now() + timedelta(seconds=int(expires_in)) if expires_in else None
    merged_services = list(dict.fromkeys([*(conn.services if conn else []), *oauth_state.requested_services]))

    if conn:
        conn.services = merged_services
        conn.account_email = account_email or conn.account_email
        conn.account_label = account_label
        conn.access_token_encrypted = encrypt_secret(access_token)
        if refresh_token:
            conn.refresh_token_encrypted = encrypt_secret(refresh_token)
        conn.granted_scopes = list(dict.fromkeys([*conn.granted_scopes, *granted_scopes]))
        conn.token_expires_at = token_expires_at
        conn.status = ConnectionStatus.CONNECTED
        conn.is_demo = False
        conn.last_error = None
    else:
        conn = OAuthConnection(
            user_id=oauth_state.user_id,
            provider=provider,
            services=merged_services,
            account_email=account_email,
            account_label=account_label,
            access_token_encrypted=encrypt_secret(access_token),
            refresh_token_encrypted=encrypt_secret(refresh_token) if refresh_token else "",
            granted_scopes=granted_scopes,
            token_expires_at=token_expires_at,
            status=ConnectionStatus.CONNECTED,
            is_demo=False,
        )
        db.add(conn)

    has_write = any(
        s in granted_scopes
        for s in (
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/gmail.compose",
            "https://www.googleapis.com/auth/calendar.events",
            "repo",
        )
    )
    _sync_permission_grants(db, oauth_state.user_id, merged_services, read_granted=True, write_granted=has_write)
    db.add(
        AuditLog(
            user_id=oauth_state.user_id,
            event_type="oauth.connected",
            service=provider,
            decision="allowed",
            details={"services": merged_services, "granted_scopes": granted_scopes, "is_demo": False},
        )
    )
    db.commit()
    db.refresh(conn)
    return conn


def connect_demo_provider(
    db: Session,
    user: User,
    provider: str,
    services: list[str],
    include_write_scopes: bool = True,
) -> OAuthConnection:
    """Explicitly connects a clearly labelled DEMO account (never pretends to be real OAuth)."""
    settings = get_settings()
    if not settings.enable_demo_mode:
        raise OAuthError("Demo mode is disabled on this server.", status_code=403, code="demo_disabled")

    valid_map = {"google": {"gmail", "calendar"}, "github": {"github"}}
    allowed_svcs = valid_map.get(provider, set())
    for svc in services:
        if svc not in allowed_svcs:
            raise OAuthError(f"Service '{svc}' does not belong to provider '{provider}'.")

    scopes = [f"demo:{s}:read" for s in services]
    if include_write_scopes:
        scopes.extend([f"demo:{s}:write" for s in services])

    conn = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user.id,
            OAuthConnection.provider == provider,
        )
    )
    label = "DEMO Google Workspace" if provider == "google" else "DEMO GitHub Account"
    email = f"demo.{user.email.split('@')[0]}@example.test"
    if conn:
        conn.services = list(dict.fromkeys([*conn.services, *services]))
        conn.granted_scopes = list(dict.fromkeys(scopes))
        conn.account_email = email
        conn.account_label = label
        conn.status = ConnectionStatus.CONNECTED
        conn.is_demo = True
        conn.last_error = None
        conn.token_expires_at = utc_now() + timedelta(days=30)
    else:
        conn = OAuthConnection(
            user_id=user.id,
            provider=provider,
            services=services,
            account_email=email,
            account_label=label,
            access_token_encrypted="",
            refresh_token_encrypted="",
            granted_scopes=scopes,
            token_expires_at=utc_now() + timedelta(days=30),
            status=ConnectionStatus.CONNECTED,
            is_demo=True,
        )
        db.add(conn)

    user.demo_mode_enabled = True
    _sync_permission_grants(db, user.id, services, read_granted=True, write_granted=include_write_scopes)
    db.add(
        AuditLog(
            user_id=user.id,
            event_type="oauth.demo_connected",
            service=provider,
            decision="allowed",
            details={"services": services, "is_demo": True, "warning": "Simulated demo connection only"},
        )
    )
    db.commit()
    db.refresh(conn)
    return conn


async def get_valid_access_token(
    db: Session,
    conn: OAuthConnection,
    http_client: Optional[httpx.AsyncClient] = None,
) -> str:
    """Returns a valid decrypted access token, refreshing it automatically when expired."""
    if conn.is_demo:
        return ""
    if conn.status == ConnectionStatus.REVOKED:
        raise OAuthError(
            f"{conn.provider.title()} access was revoked. Please reconnect your account.",
            status_code=401,
            code="token_revoked",
        )
    if conn.status == ConnectionStatus.DISCONNECTED:
        raise OAuthError(
            f"{conn.provider.title()} is not connected.",
            status_code=401,
            code="not_connected",
        )

    now = utc_now()
    expires_at = conn.token_expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=now.tzinfo)

    is_expired = expires_at is not None and expires_at <= (now + timedelta(seconds=60))
    if not is_expired and conn.access_token_encrypted:
        return decrypt_secret(conn.access_token_encrypted)

    # Attempt refresh if we have a refresh token
    if not conn.refresh_token_encrypted:
        conn.status = ConnectionStatus.EXPIRED
        conn.last_error = "Access token expired and no refresh token is available. Please reconnect."
        db.commit()
        raise OAuthError(conn.last_error, status_code=401, code="token_expired")

    settings = get_settings()
    refresh_token = decrypt_secret(conn.refresh_token_encrypted)
    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=15.0)
    try:
        if conn.provider == "google":
            resp = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
                headers={"Accept": "application/json"},
            )
        elif conn.provider == "github":
            resp = await client.post(
                GITHUB_TOKEN_URL,
                data={
                    "client_id": settings.github_client_id,
                    "client_secret": settings.github_client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
                headers={"Accept": "application/json"},
            )
        else:
            raise OAuthError(f"Refresh unsupported for provider '{conn.provider}'.")

        if resp.status_code >= 400:
            body_text = resp.text.lower()
            is_revoked = "invalid_grant" in body_text or "revoked" in body_text
            conn.status = ConnectionStatus.REVOKED if is_revoked else ConnectionStatus.EXPIRED
            conn.last_error = (
                "Authorization was revoked by the provider. Please reconnect."
                if is_revoked
                else "Token refresh failed (token expired). Please reconnect."
            )
            db.add(
                AuditLog(
                    user_id=conn.user_id,
                    event_type="oauth.refresh_failed",
                    service=conn.provider,
                    decision="blocked",
                    details={"status": conn.status.value},
                )
            )
            db.commit()
            raise OAuthError(conn.last_error, status_code=401, code="token_revoked" if is_revoked else "token_expired")

        data = resp.json()
        new_access = data.get("access_token", "")
        if not new_access:
            conn.status = ConnectionStatus.EXPIRED
            conn.last_error = "Refresh response did not include an access token."
            db.commit()
            raise OAuthError(conn.last_error, status_code=401, code="token_expired")

        conn.access_token_encrypted = encrypt_secret(new_access)
        if data.get("refresh_token"):
            conn.refresh_token_encrypted = encrypt_secret(data["refresh_token"])
        if data.get("expires_in"):
            conn.token_expires_at = utc_now() + timedelta(seconds=int(data["expires_in"]))
        conn.status = ConnectionStatus.CONNECTED
        conn.last_error = None
        db.commit()
        return new_access
    finally:
        if owns_client:
            await client.aclose()


async def disconnect_provider(db: Session, user: User, provider: str) -> bool:
    conn = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user.id,
            OAuthConnection.provider == provider,
        )
    )
    if not conn:
        return False

    # Best-effort remote token revocation for real Google tokens
    if not conn.is_demo and conn.provider == "google" and conn.access_token_encrypted:
        try:
            raw_token = decrypt_secret(conn.access_token_encrypted)
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(GOOGLE_REVOKE_URL, params={"token": raw_token})
        except Exception:
            pass

    services = list(conn.services or [])
    conn.access_token_encrypted = ""
    conn.refresh_token_encrypted = ""
    conn.granted_scopes = []
    conn.status = ConnectionStatus.DISCONNECTED
    conn.is_demo = False
    conn.last_error = None

    _sync_permission_grants(db, user.id, services, read_granted=False, write_granted=False)
    db.add(
        AuditLog(
            user_id=user.id,
            event_type="oauth.disconnected",
            service=provider,
            decision="allowed",
            details={"services_revoked": services},
        )
    )
    db.commit()
    return True
