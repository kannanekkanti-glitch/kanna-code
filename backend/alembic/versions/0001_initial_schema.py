"""Initial KANNA database schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-26 00:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

permission_cat_enum = sa.Enum("READ", "WRITE", "DESTRUCTIVE", name="permissioncategory")
conn_status_enum = sa.Enum("connected", "disconnected", "expired", "revoked", "error", name="connectionstatus")
transport_enum = sa.Enum("streamable_http", "stdio", name="mcptransporttype")
approval_status_enum = sa.Enum("pending", "approved", "denied", "expired", "executed", "invalidated", name="approvalstatus")
run_status_enum = sa.Enum("planned", "awaiting_approval", "running", "completed", "partial", "failed", "cancelled", name="runstatus")
step_status_enum = sa.Enum("pending", "awaiting_approval", "running", "succeeded", "failed", "skipped", "denied", "cancelled", name="stepstatus")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("theme_preference", sa.String(20), nullable=False, server_default="system"),
        sa.Column("demo_mode_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("refresh_jti_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("device_name", sa.String(120), nullable=False, server_default="unknown"),
        sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])

    op.create_table(
        "oauth_states",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("state_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("code_verifier_encrypted", sa.Text(), nullable=False),
        sa.Column("redirect_uri", sa.String(512), nullable=False),
        sa.Column("requested_scopes", sa.JSON(), nullable=False),
        sa.Column("requested_services", sa.JSON(), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "oauth_connections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("services", sa.JSON(), nullable=False),
        sa.Column("account_email", sa.String(255), nullable=True),
        sa.Column("account_label", sa.String(255), nullable=True),
        sa.Column("access_token_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("granted_scopes", sa.JSON(), nullable=False),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", conn_status_enum, nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "provider", name="uq_user_provider"),
    )

    op.create_table(
        "mcp_servers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("transport", transport_enum, nullable=False),
        sa.Column("endpoint_url", sa.String(512), nullable=True),
        sa.Column("auth_headers_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("command", sa.String(255), nullable=True),
        sa.Column("args", sa.JSON(), nullable=False),
        sa.Column("env_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("trusted_by_user", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("stdio_execution_consent", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("default_permission", permission_cat_enum, nullable=False),
        sa.Column("allow_private_network", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", conn_status_enum, nullable=False),
        sa.Column("protocol_version", sa.String(64), nullable=True),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_connected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "mcp_tools",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("server_id", sa.String(36), sa.ForeignKey("mcp_servers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("input_schema", sa.JSON(), nullable=False),
        sa.Column("permission_category", permission_cat_enum, nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("discovered_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("server_id", "name", name="uq_server_tool_name"),
    )

    op.create_table(
        "permission_grants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("service", sa.String(80), nullable=False),
        sa.Column("category", permission_cat_enum, nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("require_approval", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "service", "category", name="uq_user_service_category"),
    )

    op.create_table(
        "automation_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command", sa.Text(), nullable=False),
        sa.Column("intent", sa.String(120), nullable=False, server_default="general"),
        sa.Column("services_involved", sa.JSON(), nullable=False),
        sa.Column("planner_mode", sa.String(60), nullable=False, server_default="deterministic"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", run_status_enum, nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("result_payload", sa.JSON(), nullable=False),
        sa.Column("security_warnings", sa.JSON(), nullable=False),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "automation_steps",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("automation_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("service", sa.String(80), nullable=False),
        sa.Column("tool_name", sa.String(160), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False, server_default="builtin"),
        sa.Column("mcp_server_id", sa.String(36), nullable=True),
        sa.Column("permission_category", permission_cat_enum, nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("action_hash", sa.String(64), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False, unique=True),
        sa.Column("external_action_id", sa.String(255), nullable=True),
        sa.Column("status", step_status_enum, nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "approval_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("automation_runs.id", ondelete="CASCADE"), nullable=True),
        sa.Column("step_id", sa.String(36), sa.ForeignKey("automation_steps.id", ondelete="CASCADE"), nullable=True),
        sa.Column("service", sa.String(80), nullable=False),
        sa.Column("tool_name", sa.String(160), nullable=False),
        sa.Column("action_name", sa.String(200), nullable=False),
        sa.Column("affected_resource", sa.String(512), nullable=False),
        sa.Column("permission_category", permission_cat_enum, nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("action_hash", sa.String(64), nullable=False),
        sa.Column("status", approval_status_enum, nullable=False),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("service", sa.String(80), nullable=True),
        sa.Column("tool_name", sa.String(160), nullable=True),
        sa.Column("permission_category", permission_cat_enum, nullable=True),
        sa.Column("decision", sa.String(40), nullable=True),
        sa.Column("action_hash", sa.String(64), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "scheduled_workflows",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("command", sa.Text(), nullable=False),
        sa.Column("cron_expression", sa.String(64), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    for table in [
        "scheduled_workflows",
        "audit_logs",
        "approval_requests",
        "automation_steps",
        "automation_runs",
        "permission_grants",
        "mcp_tools",
        "mcp_servers",
        "oauth_connections",
        "oauth_states",
        "user_sessions",
        "users",
    ]:
        op.drop_table(table)
