from __future__ import annotations

import secrets
from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "KANNA CODE"
    app_env: str = "development"
    app_secret_key: str = secrets.token_urlsafe(48)
    encryption_key: str = ""

    database_url: str = "sqlite:///./kanna.db"

    cors_origins: str = "http://localhost:3000,http://localhost:8080,http://127.0.0.1:8080"
    enable_demo_mode: bool = True

    allowed_redirect_uris: str = (
        "http://127.0.0.1:8000/api/oauth/callback/google,"
        "http://localhost:8000/api/oauth/callback/google,"
        "http://127.0.0.1:8000/api/oauth/callback/github,"
        "http://localhost:8000/api/oauth/callback/github,"
        "kanna://oauth/callback"
    )

    # Google OAuth 2.0 (Gmail + Google Calendar)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://127.0.0.1:8000/api/oauth/callback/google"

    # GitHub App / OAuth
    github_client_id: str = ""
    github_client_secret: str = ""
    github_redirect_uri: str = "http://127.0.0.1:8000/api/oauth/callback/github"
    github_app_slug: str = ""

    # LLM Provider (backend-only)
    llm_provider: str = "deterministic"  # deterministic | openai_compatible | gemini | anthropic | ollama
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str = ""

    # MCP security settings
    mcp_allow_local_stdio: bool = True
    mcp_allow_private_network_http: bool = False
    mcp_request_timeout_seconds: float = 20.0
    mcp_max_retries: int = 2

    # IDE Workspace & Terminal settings
    workspace_root: str = ""
    enable_local_terminal: bool = False
    terminal_timeout_seconds: int = 20

    # Lifetimes
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 14
    approval_expire_minutes: int = 15
    oauth_state_expire_minutes: int = 10

    @field_validator("llm_provider")
    @classmethod
    def normalize_provider(cls, value: str) -> str:
        allowed = {"deterministic", "openai_compatible", "gemini", "anthropic", "ollama"}
        normalized = value.strip().lower()
        if normalized not in allowed:
            return "deterministic"
        return normalized

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_redirect_uri_list(self) -> List[str]:
        return [u.strip() for u in self.allowed_redirect_uris.split(",") if u.strip()]

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def github_configured(self) -> bool:
        return bool(self.github_client_id and self.github_client_secret)

    @property
    def llm_configured(self) -> bool:
        if self.llm_provider == "ollama":
            return bool(self.llm_base_url or "http://localhost:11434")
        if self.llm_provider == "deterministic":
            return False
        return bool(self.llm_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
