from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    routes_assistant,
    routes_auth,
    routes_mcp,
    routes_oauth,
    routes_permissions,
    routes_services,
    routes_settings,
)
from app.core.config import get_settings
from app.core.database import init_db
from app.core.logging import configure_logging


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="KANNA AI Automation API",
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
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
        # Never leak stack traces or secrets to clients
        return JSONResponse(status_code=500, content={"detail": "Internal server error."})

    app.include_router(routes_auth.router)
    app.include_router(routes_oauth.router)
    app.include_router(routes_services.router)
    app.include_router(routes_mcp.router)
    app.include_router(routes_assistant.router)
    app.include_router(routes_permissions.router)
    app.include_router(routes_settings.router)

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
