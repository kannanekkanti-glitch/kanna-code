from __future__ import annotations

import base64
from email.message import EmailMessage
from typing import Any, Optional

from app.core.security import sanitize_untrusted_payload
from app.services.integrations.base import request_with_retry

GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"


def _extract_header(headers: list[dict[str, str]], name: str) -> str:
    lower = name.lower()
    for h in headers:
        if h.get("name", "").lower() == lower:
            return h.get("value", "")
    return ""


def _decode_body(payload: dict[str, Any]) -> str:
    body_data = payload.get("body", {}).get("data")
    if body_data:
        try:
            padded = body_data + "=" * (-len(body_data) % 4)
            return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")
        except Exception:
            return ""
    for part in payload.get("parts", []) or []:
        mime = part.get("mimeType", "")
        if mime == "text/plain":
            text = _decode_body(part)
            if text:
                return text
    for part in payload.get("parts", []) or []:
        text = _decode_body(part)
        if text:
            return text
    return ""


def _build_rfc2822_raw(to: str, subject: str, body: str, cc: Optional[str] = None, thread_id: Optional[str] = None) -> dict[str, str]:
    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    if cc:
        msg["Cc"] = cc
    msg.set_content(body)
    encoded = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    payload: dict[str, str] = {"raw": encoded}
    if thread_id:
        payload["threadId"] = thread_id
    return payload


class GmailClient:
    """Real Gmail REST API v1 client. External content is always sanitized as untrusted."""

    def __init__(self, access_token: str) -> None:
        self._headers = {"Authorization": f"Bearer {access_token}"}

    async def search_and_read(self, query: str = "in:inbox newer_than:1d", max_results: int = 10) -> tuple[list[dict[str, Any]], list[str]]:
        listing = await request_with_retry(
            "GET",
            f"{GMAIL_API_BASE}/messages",
            headers=self._headers,
            params={"q": query, "maxResults": min(max_results, 25)},
            idempotent=True,
        )
        messages: list[dict[str, Any]] = []
        warnings: list[str] = []
        for ref in listing.get("messages", []) or []:
            msg_id = ref.get("id")
            if not msg_id:
                continue
            detail = await request_with_retry(
                "GET",
                f"{GMAIL_API_BASE}/messages/{msg_id}",
                headers=self._headers,
                params={"format": "full"},
                idempotent=True,
            )
            payload = detail.get("payload", {})
            hdrs = payload.get("headers", []) or []
            labels = detail.get("labelIds", []) or []
            subject = _extract_header(hdrs, "Subject") or "(No Subject)"
            sender = _extract_header(hdrs, "From")
            body = _decode_body(payload) or detail.get("snippet", "")
            is_important = "IMPORTANT" in labels or any(
                kw in subject.lower() for kw in ("urgent", "review", "action", "deadline", "security", "meeting")
            )
            item = {
                "id": msg_id,
                "thread_id": detail.get("threadId"),
                "from": sender,
                "to": _extract_header(hdrs, "To"),
                "subject": subject,
                "date": _extract_header(hdrs, "Date"),
                "snippet": detail.get("snippet", ""),
                "body": body,
                "labels": labels,
                "is_important": is_important,
                "is_demo": False,
            }
            sanitized, item_warnings = sanitize_untrusted_payload(item, source_label="gmail")
            warnings.extend(item_warnings)
            messages.append(sanitized)
        return messages, sorted(set(warnings))

    async def create_draft(self, to: str, subject: str, body: str, cc: Optional[str] = None, thread_id: Optional[str] = None) -> dict[str, Any]:
        raw_message = _build_rfc2822_raw(to=to, subject=subject, body=body, cc=cc, thread_id=thread_id)
        data = await request_with_retry(
            "POST",
            f"{GMAIL_API_BASE}/drafts",
            headers=self._headers,
            json_body={"message": raw_message},
            idempotent=False,
        )
        return {
            "draft_id": data.get("id"),
            "to": to,
            "subject": subject,
            "status": "draft_created",
            "is_demo": False,
        }

    async def send_email(self, to: str, subject: str, body: str, cc: Optional[str] = None, thread_id: Optional[str] = None) -> dict[str, Any]:
        raw_message = _build_rfc2822_raw(to=to, subject=subject, body=body, cc=cc, thread_id=thread_id)
        data = await request_with_retry(
            "POST",
            f"{GMAIL_API_BASE}/messages/send",
            headers=self._headers,
            json_body=raw_message,
            idempotent=False,  # CRITICAL: never auto-retry sends on ambiguous errors
        )
        return {
            "message_id": data.get("id"),
            "thread_id": data.get("threadId"),
            "to": to,
            "subject": subject,
            "status": "sent",
            "is_demo": False,
        }


def summarize_emails(emails: list[dict[str, Any]]) -> dict[str, Any]:
    important = [e for e in emails if e.get("is_important")]
    highlights = [
        f"• {e.get('subject')} — from {e.get('from')}"
        for e in (important or emails)[:5]
    ]
    return {
        "total_count": len(emails),
        "important_count": len(important),
        "important_emails": important,
        "all_emails": emails,
        "summary_text": (
            f"Found {len(emails)} email(s) ({len(important)} important).\n" + "\n".join(highlights)
            if emails
            else "No matching emails found."
        ),
    }
