"""Clearly labelled Demo Mode fixtures used ONLY when the user enables Demo Mode.

Never used to fake real OAuth authentication.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def _iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat()


def get_demo_emails() -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)
    return [
        {
            "id": "demo-msg-101",
            "thread_id": "demo-thread-101",
            "from": "Rahul Verma <rahul@acme.dev>",
            "to": "you@acme.dev",
            "subject": "Urgent: Q1 Launch Architecture Review Tomorrow",
            "date": _iso(now - timedelta(hours=2)),
            "snippet": "Hey, can we confirm tomorrow's 10:30 AM architecture review? We need to finalize the API rate-limit strategy and rollout checklist.",
            "body": (
                "Hi,\n\n"
                "Can we confirm tomorrow's 10:30 AM architecture review? We need to finalize the "
                "API rate-limit strategy, OAuth redirect configuration, and rollout checklist before Friday.\n\n"
                "Best,\nRahul"
            ),
            "labels": ["INBOX", "IMPORTANT", "UNREAD"],
            "is_important": True,
            "is_demo": True,
        },
        {
            "id": "demo-msg-102",
            "thread_id": "demo-thread-102",
            "from": "Priya Nair <priya@acme.dev>",
            "to": "you@acme.dev",
            "subject": "Security Audit Follow-up: MCP Allowlist",
            "date": _iso(now - timedelta(hours=4)),
            "snippet": "Please review the SSRF egress rules and confirm unknown MCP servers remain untrusted by default.",
            "body": (
                "Hello,\n\n"
                "Thanks for sending the threat model. Two action items from our review:\n"
                "1. Verify SSRF protection blocks link-local metadata endpoints.\n"
                "2. Keep unknown MCP servers untrusted until explicit user approval.\n\n"
                "Thanks,\nPriya"
            ),
            "labels": ["INBOX", "IMPORTANT"],
            "is_important": True,
            "is_demo": True,
        },
        {
            "id": "demo-msg-103",
            "thread_id": "demo-thread-103",
            "from": "Cloud Digest <noreply@newsletter.example>",
            "to": "you@acme.dev",
            "subject": "Weekly Infrastructure Newsletter",
            "date": _iso(now - timedelta(hours=9)),
            "snippet": "Top stories this week: container cold starts, PostgreSQL 17 benchmarks, and Dart 3.6 updates.",
            "body": "Weekly digest of cloud engineering articles. No action required.",
            "labels": ["INBOX", "CATEGORY_PROMOTIONS"],
            "is_important": False,
            "is_demo": True,
        },
    ]


def get_demo_events(day_offset: int = 0) -> list[dict[str, Any]]:
    base = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=day_offset)
    if day_offset == 0:
        return [
            {
                "id": "demo-evt-201",
                "summary": "Daily Engineering Standup",
                "start": _iso(base + timedelta(hours=9, minutes=30)),
                "end": _iso(base + timedelta(hours=10)),
                "location": "Google Meet",
                "attendees": ["rahul@acme.dev", "priya@acme.dev"],
                "description": "Quick sync on blockers and sprint priorities.",
                "is_demo": True,
            },
            {
                "id": "demo-evt-202",
                "summary": "Product Roadmap Sync",
                "start": _iso(base + timedelta(hours=13)),
                "end": _iso(base + timedelta(hours=14)),
                "location": "Room 4B / Meet",
                "attendees": ["pm@acme.dev", "design@acme.dev"],
                "description": "Prioritize Q1 AI automation milestones.",
                "is_demo": True,
            },
            {
                "id": "demo-evt-203",
                "summary": "Security & OAuth Design Check-in",
                "start": _iso(base + timedelta(hours=16)),
                "end": _iso(base + timedelta(hours=16, minutes=45)),
                "location": "Google Meet",
                "attendees": ["priya@acme.dev"],
                "description": "Review PKCE, encrypted token storage, and audit trail.",
                "is_demo": True,
            },
        ]
    return [
        {
            "id": "demo-evt-301",
            "summary": "Q1 Launch Architecture Review",
            "start": _iso(base + timedelta(hours=10, minutes=30)),
            "end": _iso(base + timedelta(hours=11, minutes=30)),
            "location": "Google Meet",
            "attendees": ["rahul@acme.dev", "infra@acme.dev"],
            "description": "Finalize API rate limits and rollout plan.",
            "is_demo": True,
        },
        {
            "id": "demo-evt-302",
            "summary": "1:1 with Engineering Lead",
            "start": _iso(base + timedelta(hours=15)),
            "end": _iso(base + timedelta(hours=15, minutes=30)),
            "location": "Google Meet",
            "attendees": ["lead@acme.dev"],
            "description": "Career growth and upcoming project ownership.",
            "is_demo": True,
        },
    ]


def get_demo_github_repos() -> list[dict[str, Any]]:
    return [
        {
            "full_name": "acme/kanna-assistant",
            "private": True,
            "default_branch": "main",
            "open_issues_count": 3,
            "updated_at": _iso(datetime.now(timezone.utc) - timedelta(hours=1)),
            "description": "Cross-platform AI automation assistant (Demo Repository)",
            "is_demo": True,
        },
        {
            "full_name": "acme/mcp-tools-gateway",
            "private": True,
            "default_branch": "main",
            "open_issues_count": 1,
            "updated_at": _iso(datetime.now(timezone.utc) - timedelta(hours=5)),
            "description": "Policy-enforced MCP Streamable HTTP gateway (Demo Repository)",
            "is_demo": True,
        },
    ]


def get_demo_github_issues() -> list[dict[str, Any]]:
    return [
        {
            "number": 42,
            "repo": "acme/kanna-assistant",
            "title": "Add exponential backoff for Gmail 429 rate limits",
            "state": "open",
            "author": "rahul-dev",
            "labels": ["backend", "reliability"],
            "created_at": _iso(datetime.now(timezone.utc) - timedelta(days=1)),
            "html_url": "https://github.com/acme/kanna-assistant/issues/42",
            "is_demo": True,
        },
        {
            "number": 47,
            "repo": "acme/kanna-assistant",
            "title": "Improve Flutter desktop keyboard shortcuts for command palette",
            "state": "open",
            "author": "priya-sec",
            "labels": ["frontend", "ux"],
            "created_at": _iso(datetime.now(timezone.utc) - timedelta(hours=10)),
            "html_url": "https://github.com/acme/kanna-assistant/issues/47",
            "is_demo": True,
        },
    ]


def get_demo_github_prs() -> list[dict[str, Any]]:
    return [
        {
            "number": 108,
            "repo": "acme/kanna-assistant",
            "title": "feat(security): enforce SHA-256 parameter binding on approvals",
            "state": "open",
            "draft": False,
            "author": "priya-sec",
            "head": "feat/approval-hash-binding",
            "base": "main",
            "updated_at": _iso(datetime.now(timezone.utc) - timedelta(hours=2)),
            "html_url": "https://github.com/acme/kanna-assistant/pull/108",
            "review_status": "review_requested",
            "is_demo": True,
        },
        {
            "number": 112,
            "repo": "acme/mcp-tools-gateway",
            "title": "fix(ssrf): reject link-local and metadata hostnames before connect",
            "state": "open",
            "draft": True,
            "author": "rahul-dev",
            "head": "fix/ssrf-guard",
            "base": "main",
            "updated_at": _iso(datetime.now(timezone.utc) - timedelta(hours=3)),
            "html_url": "https://github.com/acme/mcp-tools-gateway/pull/112",
            "review_status": "draft",
            "is_demo": True,
        },
    ]
