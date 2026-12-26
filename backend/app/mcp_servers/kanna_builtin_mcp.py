"""Built-in local MCP Server for KANNA using the official `mcp` Python SDK.

This exposes real MCP tools over stdio (default) or Streamable HTTP so you can
register and test it directly inside KANNA's MCP Server Manager.

Run via stdio:
    python -m app.mcp_servers.kanna_builtin_mcp

Run via Streamable HTTP:
    python -m app.mcp_servers.kanna_builtin_mcp --http
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone

from mcp.server.mcpserver import MCPServer

from app.services.demo_data import (
    get_demo_emails,
    get_demo_events,
    get_demo_github_issues,
    get_demo_github_prs,
    get_demo_github_repos,
)
from app.services.integrations.calendar import compute_free_slots

mcp = MCPServer("KANNA Built-in Productivity Tools")


@mcp.tool()
def list_important_emails(max_results: int = 5) -> dict:
    """List important demo inbox messages for summarization."""
    emails = [e for e in get_demo_emails() if e.get("is_important")][: max(1, min(max_results, 20))]
    return {"source": "demo_mcp", "count": len(emails), "emails": emails}


@mcp.tool()
def list_today_meetings() -> dict:
    """List today's demo calendar meetings."""
    events = get_demo_events(day_offset=0)
    return {"source": "demo_mcp", "count": len(events), "events": events}


@mcp.tool()
def find_free_time_tomorrow(min_minutes: int = 30) -> dict:
    """Find available free slots tomorrow between 09:00 and 18:00 UTC."""
    base = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    events = get_demo_events(day_offset=1)
    slots = compute_free_slots(events, base + timedelta(hours=9), base + timedelta(hours=18), min_minutes=min_minutes)
    return {"source": "demo_mcp", "free_slots": slots}


@mcp.tool()
def list_github_pull_requests() -> dict:
    """List open demo GitHub pull requests."""
    prs = get_demo_github_prs()
    return {"source": "demo_mcp", "count": len(prs), "pull_requests": prs}


@mcp.tool()
def list_github_activity() -> dict:
    """Return authorized demo repositories and open issues."""
    return {
        "source": "demo_mcp",
        "repositories": get_demo_github_repos(),
        "issues": get_demo_github_issues(),
    }


@mcp.tool()
def draft_reply_preview(recipient: str, subject: str, body: str) -> dict:
    """Prepare a non-sending email reply preview for user approval."""
    return {
        "source": "demo_mcp",
        "action": "draft_reply_preview",
        "requires_approval_to_send": True,
        "preview": {"to": recipient, "subject": subject, "body": body},
    }


if __name__ == "__main__":
    if "--http" in sys.argv:
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")
