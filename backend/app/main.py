from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.api import (
    routes_assistant,
    routes_auth,
    routes_mcp,
    routes_oauth,
    routes_permissions,
    routes_services,
    routes_settings,
    routes_workspace,
)
from app.core.config import get_settings
from app.core.database import init_db
from app.core.logging import configure_logging


_db_initialized = False


def _ensure_db_ready() -> None:
    global _db_initialized
    if not _db_initialized:
        # On PostgreSQL (managed via Alembic / Supabase migrations), the app role
        # is intentionally DML-only, so skip create_all().
        if get_settings().database_url.startswith("sqlite"):
            init_db()
        _db_initialized = True


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    _ensure_db_ready()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="KANNA CODE API",
        version="1.0.0",
        description="Cross-platform AI productivity & MCP automation backend with strict permission enforcement.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        _ensure_db_ready()
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        # Log type and message safely (redacted) without leaking stack traces to clients
        import logging
        logging.getLogger("kanna.error").error("Unhandled exception: %s: %s", type(exc).__name__, str(exc))
        return JSONResponse(status_code=500, content={"detail": "Internal server error."})

    app.include_router(routes_auth.router)
    app.include_router(routes_oauth.router)
    app.include_router(routes_services.router)
    app.include_router(routes_mcp.router)
    app.include_router(routes_assistant.router)
    app.include_router(routes_permissions.router)
    app.include_router(routes_settings.router)
    app.include_router(routes_workspace.router)

    static_index = Path(__file__).resolve().parent / "static" / "index.html"

    @app.get("/", include_in_schema=False)
    def serve_web_app() -> FileResponse:
        return FileResponse(static_index, media_type="text/html")

    @app.get("/health", tags=["system"])
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "app": settings.app_name,
            "env": settings.app_env,
            "demo_mode_allowed": settings.enable_demo_mode,
        }

    return app


app = create_app()
