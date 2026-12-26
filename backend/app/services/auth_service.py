from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_jwt_token,
    decode_jwt_token,
    hash_password,
    hash_token_identifier,
    utc_now,
    verify_password,
)
from app.models.db_models import AuditLog, PermissionCategory, PermissionGrant, User, UserSession


class AuthError(ValueError):
    pass


def seed_default_permissions(db: Session, user: User) -> None:
    """Seed least-privilege default permission grants for a new user.

    READ is disabled until the user connects or grants it explicitly,
    WRITE and DESTRUCTIVE always require explicit approval.
    """
    defaults = [
        ("gmail", PermissionCategory.READ, False, False),
        ("gmail", PermissionCategory.WRITE, False, True),
        ("gmail", PermissionCategory.DESTRUCTIVE, False, True),
        ("calendar", PermissionCategory.READ, False, False),
        ("calendar", PermissionCategory.WRITE, False, True),
        ("calendar", PermissionCategory.DESTRUCTIVE, False, True),
        ("github", PermissionCategory.READ, False, False),
        ("github", PermissionCategory.WRITE, False, True),
        ("github", PermissionCategory.DESTRUCTIVE, False, True),
    ]
    for service, category, granted, require_approval in defaults:
        exists = db.scalar(
            select(PermissionGrant).where(
                PermissionGrant.user_id == user.id,
                PermissionGrant.service == service,
                PermissionGrant.category == category,
            )
        )
        if not exists:
            db.add(
                PermissionGrant(
                    user_id=user.id,
                    service=service,
                    category=category,
                    granted=granted,
                    require_approval=require_approval,
                )
            )


def _issue_session_tokens(db: Session, user: User, device_name: str) -> dict[str, object]:
    settings = get_settings()
    access_token, _, _ = create_jwt_token(
        subject=user.id,
        token_type="access",
        extra_claims={"email": user.email},
    )
    refresh_token, refresh_jti, refresh_exp = create_jwt_token(
        subject=user.id,
        token_type="refresh",
        expires_delta=timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(
        UserSession(
            user_id=user.id,
            refresh_jti_hash=hash_token_identifier(refresh_jti),
            device_name=device_name,
            expires_at=refresh_exp,
        )
    )
    db.commit()
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
        "user": user,
    }


def register_user(db: Session, email: str, full_name: str, password: str, device_name: str = "kanna-client") -> dict[str, object]:
    normalized_email = email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing:
        raise AuthError("An account with this email already exists.")

    user = User(
        email=normalized_email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        demo_mode_enabled=False,
    )
    db.add(user)
    db.flush()
    seed_default_permissions(db, user)
    db.add(
        AuditLog(
            user_id=user.id,
            event_type="auth.register",
            decision="allowed",
            details={"email": normalized_email},
        )
    )
    return _issue_session_tokens(db, user, device_name)


def authenticate_user(db: Session, email: str, password: str, device_name: str = "kanna-client") -> dict[str, object]:
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if not user or not verify_password(password, user.password_hash):
        raise AuthError("Invalid email or password.")
    if not user.is_active:
        raise AuthError("Account is disabled.")
    db.add(
        AuditLog(
            user_id=user.id,
            event_type="auth.login",
            decision="allowed",
            details={"device_name": device_name},
        )
    )
    return _issue_session_tokens(db, user, device_name)


def refresh_session(db: Session, refresh_token: str) -> dict[str, object]:
    payload = decode_jwt_token(refresh_token, expected_type="refresh")
    user_id = str(payload.get("sub", ""))
    jti = str(payload.get("jti", ""))
    if not user_id or not jti:
        raise AuthError("Malformed refresh token.")

    jti_hash = hash_token_identifier(jti)
    session = db.scalar(select(UserSession).where(UserSession.refresh_jti_hash == jti_hash))
    if not session or session.revoked:
        raise AuthError("Session has been revoked or does not exist.")
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=utc_now().tzinfo)
    if expires_at <= utc_now():
        raise AuthError("Session expired. Please sign in again.")

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise AuthError("User account is unavailable.")

    # Rotate refresh token
    session.revoked = True
    return _issue_session_tokens(db, user, session.device_name)


def revoke_session(db: Session, refresh_token: str, user_id: str) -> None:
    try:
        payload = decode_jwt_token(refresh_token, expected_type="refresh")
        jti = str(payload.get("jti", ""))
        if not jti:
            return
        session = db.scalar(
            select(UserSession).where(
                UserSession.refresh_jti_hash == hash_token_identifier(jti),
                UserSession.user_id == user_id,
            )
        )
        if session:
            session.revoked = True
            db.add(
                AuditLog(
                    user_id=user_id,
                    event_type="auth.logout",
                    decision="allowed",
                    details={"session_id": session.id},
                )
            )
            db.commit()
    except ValueError:
        return
