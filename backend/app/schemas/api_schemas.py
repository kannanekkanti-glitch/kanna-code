from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.db_models import (
    ApprovalStatus,
    ConnectionStatus,
    MCPTransportType,
    PermissionCategory,
    RunStatus,
    StepStatus,
)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    device_name: str = Field(default="kanna-client", max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    device_name: str = Field(default="kanna-client", max_length=120)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    theme_preference: str
    demo_mode_enabled: bool
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserProfile


# ---------------------------------------------------------------------------
# OAuth & Connected Services
# ---------------------------------------------------------------------------
class OAuthStartRequest(BaseModel):
    services: list[Literal["gmail", "calendar", "github"]] = Field(min_length=1)
    include_write_scopes: bool = False
    redirect_uri: Optional[str] = None


class OAuthStartResponse(BaseModel):
    provider: str
    authorization_url: str
    state: str
    requested_scopes: list[str]
    pkce_enabled: bool = True


class DemoConnectRequest(BaseModel):
    provider: Literal["google", "github"]
    services: list[Literal["gmail", "calendar", "github"]] = Field(min_length=1)
    include_write_scopes: bool = True


class OAuthConnectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    provider: str
    services: list[str]
    account_email: Optional[str] = None
    account_label: Optional[str] = None
    granted_scopes: list[str]
    token_expires_at: Optional[datetime] = None
    status: ConnectionStatus
    is_demo: bool
    last_error: Optional[str] = None
    connected_at: datetime
    updated_at: datetime


class IntegrationAvailabilityOut(BaseModel):
    google_oauth_configured: bool
    github_oauth_configured: bool
    demo_mode_allowed: bool
    llm_provider: str
    llm_configured: bool
    connections: list[OAuthConnectionOut]


# ---------------------------------------------------------------------------
# MCP Servers & Tools
# ---------------------------------------------------------------------------
class MCPServerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    transport: MCPTransportType
    endpoint_url: Optional[str] = Field(default=None, max_length=512)
    auth_headers: dict[str, str] = Field(default_factory=dict)
    command: Optional[str] = Field(default=None, max_length=255)
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    trusted_by_user: bool = False
    stdio_execution_consent: bool = False
    default_permission: PermissionCategory = PermissionCategory.READ
    allow_private_network: bool = False


class MCPServerUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    endpoint_url: Optional[str] = Field(default=None, max_length=512)
    auth_headers: Optional[dict[str, str]] = None
    trusted_by_user: Optional[bool] = None
    stdio_execution_consent: Optional[bool] = None
    default_permission: Optional[PermissionCategory] = None
    allow_private_network: Optional[bool] = None


class MCPToolOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    server_id: str
    name: str
    description: str
    input_schema: dict[str, Any]
    permission_category: PermissionCategory
    enabled: bool
    requires_approval: bool
    discovered_at: datetime


class MCPToolUpdate(BaseModel):
    enabled: Optional[bool] = None
    permission_category: Optional[PermissionCategory] = None
    requires_approval: Optional[bool] = None


class MCPServerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    transport: MCPTransportType
    endpoint_url: Optional[str] = None
    command: Optional[str] = None
    args: list[str]
    trusted_by_user: bool
    stdio_execution_consent: bool
    default_permission: PermissionCategory
    allow_private_network: bool
    status: ConnectionStatus
    protocol_version: Optional[str] = None
    capabilities: dict[str, Any]
    last_error: Optional[str] = None
    last_connected_at: Optional[datetime] = None
    created_at: datetime
    tools: list[MCPToolOut] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Permissions, Approvals, Audit
# ---------------------------------------------------------------------------
class PermissionGrantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    service: str
    category: PermissionCategory
    granted: bool
    require_approval: bool
    updated_at: datetime


class PermissionGrantUpdate(BaseModel):
    service: str = Field(min_length=2, max_length=80)
    category: PermissionCategory
    granted: bool
    require_approval: bool = True


class ApprovalRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: Optional[str] = None
    step_id: Optional[str] = None
    service: str
    tool_name: str
    action_name: str
    affected_resource: str
    permission_category: PermissionCategory
    parameters: dict[str, Any]
    action_hash: str
    status: ApprovalStatus
    decision_note: Optional[str] = None
    expires_at: datetime
    decided_at: Optional[datetime] = None
    executed_at: Optional[datetime] = None
    created_at: datetime


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approve", "deny"]
    expected_action_hash: str = Field(min_length=64, max_length=64)
    note: Optional[str] = Field(default=None, max_length=500)


class ApprovalEditRequest(BaseModel):
    parameters: dict[str, Any]
    note: Optional[str] = Field(default=None, max_length=500)


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    event_type: str
    service: Optional[str] = None
    tool_name: Optional[str] = None
    permission_category: Optional[PermissionCategory] = None
    decision: Optional[str] = None
    action_hash: Optional[str] = None
    details: dict[str, Any]
    created_at: datetime


# ---------------------------------------------------------------------------
# AI Assistant & Automation Engine
# ---------------------------------------------------------------------------
class CommandRequest(BaseModel):
    command: str = Field(min_length=2, max_length=2000)
    context: dict[str, Any] = Field(default_factory=dict)


class AutomationStepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    step_order: int
    title: str
    service: str
    tool_name: str
    source_type: str
    mcp_server_id: Optional[str] = None
    permission_category: PermissionCategory
    parameters: dict[str, Any]
    action_hash: str
    status: StepStatus
    attempts: int
    result: Optional[dict[str, Any]] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class AutomationRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    command: str
    intent: str
    services_involved: list[str]
    planner_mode: str
    is_demo: bool
    status: RunStatus
    summary: Optional[str] = None
    result_payload: dict[str, Any]
    security_warnings: list[str]
    cancel_requested: bool
    duration_ms: Optional[float] = None
    created_at: datetime
    updated_at: datetime
    steps: list[AutomationStepOut] = Field(default_factory=list)


class CommandExecutionResponse(BaseModel):
    run: AutomationRunOut
    pending_approvals: list[ApprovalRequestOut] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Settings & Future Architecture Contracts
# ---------------------------------------------------------------------------
class SettingsUpdateRequest(BaseModel):
    theme_preference: Optional[Literal["system", "light", "dark"]] = None
    demo_mode_enabled: Optional[bool] = None
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)


class ScheduledWorkflowCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    command: str = Field(min_length=2, max_length=2000)
    cron_expression: str = Field(min_length=9, max_length=64)
    timezone: str = Field(default="UTC", max_length=64)
    enabled: bool = False


class ScheduledWorkflowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    command: str
    cron_expression: str
    timezone: str
    enabled: bool
    last_run_at: Optional[datetime] = None
    created_at: datetime
