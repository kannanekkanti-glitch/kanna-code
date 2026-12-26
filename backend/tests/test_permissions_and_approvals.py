from __future__ import annotations

from fastapi.testclient import TestClient


def test_read_only_command_executes_without_approval(client: TestClient, demo_connected_headers: dict[str, str]) -> None:
    resp = client.post(
        "/api/assistant/command",
        headers=demo_connected_headers,
        json={"command": "Summarize today's important emails."},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["run"]["status"] == "completed"
    assert body["run"]["is_demo"] is True
    assert body["pending_approvals"] == []
    assert "gmail.summarize_important" in body["run"]["result_payload"]


def test_approved_write_action_and_hash_binding(client: TestClient, demo_connected_headers: dict[str, str]) -> None:
    # Command requests a WRITE action -> must pause for approval
    cmd = client.post(
        "/api/assistant/command",
        headers=demo_connected_headers,
        json={"command": "Send an email to Rahul about tomorrow's meeting."},
    )
    assert cmd.status_code == 200, cmd.text
    data = cmd.json()
    assert data["run"]["status"] == "awaiting_approval"
    assert len(data["pending_approvals"]) == 1
    approval = data["pending_approvals"][0]
    assert approval["service"] == "gmail"
    assert approval["permission_category"] == "WRITE"
    assert approval["parameters"]["to"] == "rahul@acme.dev"

    # Approve with exact matching action hash
    decide = client.post(
        f"/api/permissions/approvals/{approval['id']}/decide",
        headers=demo_connected_headers,
        json={"decision": "approve", "expected_action_hash": approval["action_hash"]},
    )
    assert decide.status_code == 200, decide.text
    result = decide.json()
    assert result["approval"]["status"] == "executed"
    assert result["execution_result"]["status"] == "sent (demo)"

    # Audit log recorded the approval and execution
    audit = client.get("/api/permissions/audit", headers=demo_connected_headers)
    events = [e["event_type"] for e in audit.json()]
    assert "approval.requested" in events
    assert "approval.approved" in events
    assert "tool.executed_after_approval" in events


def test_denied_write_action_is_blocked(client: TestClient, demo_connected_headers: dict[str, str]) -> None:
    cmd = client.post(
        "/api/assistant/command",
        headers=demo_connected_headers,
        json={"command": "Create a GitHub issue about rate limits after approval."},
    )
    approval = cmd.json()["pending_approvals"][0]

    decide = client.post(
        f"/api/permissions/approvals/{approval['id']}/decide",
        headers=demo_connected_headers,
        json={"decision": "deny", "expected_action_hash": approval["action_hash"], "note": "Not needed yet"},
    )
    assert decide.status_code == 200
    assert decide.json()["approval"]["status"] == "denied"
    assert decide.json()["execution_result"] is None


def test_modified_action_after_approval_requires_reapproval(
    client: TestClient, demo_connected_headers: dict[str, str]
) -> None:
    cmd = client.post(
        "/api/assistant/command",
        headers=demo_connected_headers,
        json={"command": "Send an email to Rahul about launch checklist."},
    )
    approval = cmd.json()["pending_approvals"][0]
    original_hash = approval["action_hash"]

    # User edits the email body/recipient before approving -> hash MUST change!
    updated_params = {**approval["parameters"], "to": "priya@acme.dev", "subject": "Updated Security Review"}
    edit_resp = client.patch(
        f"/api/permissions/approvals/{approval['id']}/edit",
        headers=demo_connected_headers,
        json={"parameters": updated_params},
    )
    assert edit_resp.status_code == 200
    edited = edit_resp.json()
    assert edited["status"] == "pending"
    assert edited["action_hash"] != original_hash

    # Attempting to approve using the OLD stale hash MUST be blocked (409)!
    stale_attempt = client.post(
        f"/api/permissions/approvals/{approval['id']}/decide",
        headers=demo_connected_headers,
        json={"decision": "approve", "expected_action_hash": original_hash},
    )
    assert stale_attempt.status_code == 409
    assert stale_attempt.json()["detail"]["code"] == "approval_mismatch"
