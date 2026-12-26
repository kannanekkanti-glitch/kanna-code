from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.core.security import sanitize_untrusted_payload
from app.services.integrations.base import request_with_retry

CALENDAR_API_BASE = "https://www.googleapis.com/calendar/v3"


def compute_free_slots(
    events: list[dict[str, Any]],
    day_start: datetime,
    day_end: datetime,
    min_minutes: int = 30,
) -> list[dict[str, Any]]:
    """Calculates available free slots inside [day_start, day_end] from event list."""
    intervals: list[tuple[datetime, datetime]] = []
    for evt in events:
        raw_start = evt.get("start")
        raw_end = evt.get("end")
        if not raw_start or not raw_end:
            continue
        try:
            start = datetime.fromisoformat(raw_start.replace("Z", "+00:00"))
            end = datetime.fromisoformat(raw_end.replace("Z", "+00:00"))
        except ValueError:
            continue
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        clipped_start = max(start, day_start)
        clipped_end = min(end, day_end)
        if clipped_end > clipped_start:
            intervals.append((clipped_start, clipped_end))

    intervals.sort(key=lambda pair: pair[0])
    merged: list[tuple[datetime, datetime]] = []
    for s, e in intervals:
        if not merged or s > merged[-1][1]:
            merged.append((s, e))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))

    free_slots: list[dict[str, Any]] = []
    cursor = day_start
    for s, e in merged:
        if (s - cursor).total_seconds() >= min_minutes * 60:
            free_slots.append(
                {
                    "start": cursor.isoformat(),
                    "end": s.isoformat(),
                    "duration_minutes": int((s - cursor).total_seconds() // 60),
                }
            )
        cursor = max(cursor, e)

    if (day_end - cursor).total_seconds() >= min_minutes * 60:
        free_slots.append(
            {
                "start": cursor.isoformat(),
                "end": day_end.isoformat(),
                "duration_minutes": int((day_end - cursor).total_seconds() // 60),
            }
        )
    return free_slots


class GoogleCalendarClient:
    """Real Google Calendar REST API v3 client."""

    def __init__(self, access_token: str) -> None:
        self._headers = {"Authorization": f"Bearer {access_token}"}

    async def list_events(
        self,
        time_min: Optional[datetime] = None,
        time_max: Optional[datetime] = None,
        calendar_id: str = "primary",
        max_results: int = 25,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        now = datetime.now(timezone.utc)
        start = time_min or now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = time_max or (start + timedelta(days=1))

        data = await request_with_retry(
            "GET",
            f"{CALENDAR_API_BASE}/calendars/{calendar_id}/events",
            headers=self._headers,
            params={
                "timeMin": start.isoformat(),
                "timeMax": end.isoformat(),
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": max_results,
            },
            idempotent=True,
        )
        events: list[dict[str, Any]] = []
        warnings: list[str] = []
        for raw in data.get("items", []) or []:
            item = {
                "id": raw.get("id"),
                "summary": raw.get("summary", "(Untitled Event)"),
                "start": raw.get("start", {}).get("dateTime") or raw.get("start", {}).get("date"),
                "end": raw.get("end", {}).get("dateTime") or raw.get("end", {}).get("date"),
                "location": raw.get("location", ""),
                "description": raw.get("description", ""),
                "attendees": [a.get("email") for a in (raw.get("attendees", []) or []) if a.get("email")],
                "html_link": raw.get("htmlLink"),
                "is_demo": False,
            }
            sanitized, item_warnings = sanitize_untrusted_payload(item, source_label="calendar")
            warnings.extend(item_warnings)
            events.append(sanitized)
        return events, sorted(set(warnings))

    async def check_availability(
        self,
        time_min: datetime,
        time_max: datetime,
        calendar_id: str = "primary",
    ) -> dict[str, Any]:
        data = await request_with_retry(
            "POST",
            f"{CALENDAR_API_BASE}/freeBusy",
            headers=self._headers,
            json_body={
                "timeMin": time_min.isoformat(),
                "timeMax": time_max.isoformat(),
                "items": [{"id": calendar_id}],
            },
            idempotent=True,
        )
        busy = data.get("calendars", {}).get(calendar_id, {}).get("busy", []) or []
        events_like = [{"start": b.get("start"), "end": b.get("end")} for b in busy]
        free = compute_free_slots(events_like, time_min, time_max)
        return {"busy": busy, "free_slots": free, "is_demo": False}

    async def create_event(
        self,
        summary: str,
        start_iso: str,
        end_iso: str,
        description: str = "",
        attendees: Optional[list[str]] = None,
        location: str = "",
        calendar_id: str = "primary",
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "summary": summary,
            "description": description,
            "location": location,
            "start": {"dateTime": start_iso},
            "end": {"dateTime": end_iso},
        }
        if attendees:
            body["attendees"] = [{"email": email} for email in attendees]
        data = await request_with_retry(
            "POST",
            f"{CALENDAR_API_BASE}/calendars/{calendar_id}/events",
            headers=self._headers,
            json_body=body,
            idempotent=False,
        )
        return {
            "event_id": data.get("id"),
            "summary": data.get("summary", summary),
            "start": start_iso,
            "end": end_iso,
            "html_link": data.get("htmlLink"),
            "status": "created",
            "is_demo": False,
        }

    async def update_event(
        self,
        event_id: str,
        updates: dict[str, Any],
        calendar_id: str = "primary",
    ) -> dict[str, Any]:
        data = await request_with_retry(
            "PATCH",
            f"{CALENDAR_API_BASE}/calendars/{calendar_id}/events/{event_id}",
            headers=self._headers,
            json_body=updates,
            idempotent=False,
        )
        return {
            "event_id": data.get("id", event_id),
            "summary": data.get("summary"),
            "html_link": data.get("htmlLink"),
            "status": "updated",
            "is_demo": False,
        }
