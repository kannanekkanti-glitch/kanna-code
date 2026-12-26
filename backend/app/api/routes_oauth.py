from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.db_models import OAuthConnection, User
from app.schemas.api_schemas import (
    DemoConnectRequest,
    IntegrationAvailabilityOut,
    OAuthConnectionOut,
    OAuthStartRequest,
    OAuthStartResponse,
)
from app.services.oauth_service import (
    OAuthError,
    connect_demo_provider,
    disconnect_provider,
    handle_oauth_callback,
    start_oauth_flow,
)

router = APIRouter(prefix="/api/oauth", tags=["oauth"])


@router.get("/status", response_model=IntegrationAvailabilityOut)
def oauth_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> IntegrationAvailabilityOut:
    settings = get_settings()
    conns = db.scalars(select(OAuthConnection).where(OAuthConnection.user_id == user.id)).all()
    return IntegrationAvailabilityOut(
        google_oauth_configured=settings.google_configured,
        github_oauth_configured=settings.github_configured,
        demo_mode_allowed=settings.enable_demo_mode,
        llm_provider=settings.llm_provider,
        llm_configured=settings.llm_configured,
        connections=[OAuthConnectionOut.model_validate(c) for c in conns],
    )


@router.post("/start/{provider}", response_model=OAuthStartResponse)
def start_oauth(
    provider: str,
    payload: OAuthStartRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OAuthStartResponse:
    try:
        res = start_oauth_flow(
            db,
            user,
            provider=provider,
            services=list(payload.services),
            include_write_scopes=payload.include_write_scopes,
            redirect_uri=payload.redirect_uri,
        )
    except OAuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}) from exc
    return OAuthStartResponse(**res)


@router.get("/callback/{provider}", response_class=HTMLResponse)
async def oauth_callback(
    provider: str,
    state: str = Query(""),
    code: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    error_description: Optional[str] = Query(None),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    try:
        conn = await handle_oauth_callback(
            db,
            provider=provider,
            state=state,
            code=code,
            error=error,
            error_description=error_description,
        )
        return HTMLResponse(
            status_code=200,
            content=(
                "<html><body style='font-family:system-ui;text-align:center;padding:48px;'>"
                f"<h2>Connected {conn.provider.title()} to KANNA</h2>"
                "<p>You can safely close this window and return to the KANNA app.</p>"
                "</body></html>"
            ),
        )
    except OAuthError as exc:
        return HTMLResponse(
            status_code=exc.status_code,
            content=(
                "<html><body style='font-family:system-ui;text-align:center;padding:48px;'>"
                "<h2>Authorization Not Completed</h2>"
                f"<p>{exc}</p>"
                "<p>You can close this window and return to KANNA.</p>"
                "</body></html>"
            ),
        )


@router.post("/demo-connect", response_model=OAuthConnectionOut)
def demo_connect(
    payload: DemoConnectRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OAuthConnection:
    try:
        conn = connect_demo_provider(
            db,
            user,
            provider=payload.provider,
            services=list(payload.services),
            include_write_scopes=payload.include_write_scopes,
        )
    except OAuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}) from exc
    return conn


@router.delete("/disconnect/{provider}", status_code=status.HTTP_200_OK)
async def disconnect(
    provider: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    removed = await disconnect_provider(db, user, provider)
    if not removed:
        raise HTTPException(status_code=404, detail=f"No connection found for '{provider}'.")
    return {"provider": provider, "status": "disconnected"}
