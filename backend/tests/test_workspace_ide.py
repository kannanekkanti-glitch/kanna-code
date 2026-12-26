from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient


def test_workspace_tree_read_write_diff_search_and_delete(
    client: TestClient, auth_headers: dict[str, str], tmp_path: Path
) -> None:
    os.environ["WORKSPACE_ROOT"] = str(tmp_path)
    from app.core.config import get_settings
    get_settings.cache_clear()
    try:
        tree = client.get("/api/workspace/tree", headers=auth_headers)
        assert tree.status_code == 200
        paths = [e["path"] for e in tree.json()["entries"]]
        assert "README.md" in paths
        assert "app/main.py" in paths

        # Write new file and verify unified diff
        w = client.put(
            "/api/workspace/file",
            headers=auth_headers,
            json={"path": "notes.md", "content": "# Sprint\n- Ship Antigravity IDE\n"},
        )
        assert w.status_code == 200
        assert w.json()["created"] is True
        assert w.json()["additions"] >= 2

        # Read back
        r = client.get("/api/workspace/file", headers=auth_headers, params={"path": "notes.md"})
        assert r.status_code == 200
        assert "Antigravity IDE" in r.json()["content"]

        # Search
        s = client.get("/api/workspace/search", headers=auth_headers, params={"q": "Antigravity"})
        assert s.status_code == 200
        assert any(m["path"] == "notes.md" for m in s.json()["matches"])

        # Delete
        d = client.delete("/api/workspace/file", headers=auth_headers, params={"path": "notes.md"})
        assert d.status_code == 200
        assert d.json()["deleted"] is True
    finally:
        os.environ.pop("WORKSPACE_ROOT", None)
        get_settings.cache_clear()


def test_workspace_blocks_path_traversal_and_destructive_terminal(
    client: TestClient, auth_headers: dict[str, str], tmp_path: Path
) -> None:
    os.environ["WORKSPACE_ROOT"] = str(tmp_path)
    from app.core.config import get_settings
    get_settings.cache_clear()
    try:
        bad = client.get("/api/workspace/file", headers=auth_headers, params={"path": "../../etc/passwd"})
        assert bad.status_code == 403
        assert bad.json()["detail"]["code"] == "path_traversal"

        bad_term = client.post("/api/workspace/terminal", headers=auth_headers, json={"command": "rm -rf /"})
        assert bad_term.status_code == 403
        assert bad_term.json()["detail"]["code"] == "destructive_command_blocked"

        # Agent drafting a file produces proposed diff
        agent = client.post("/api/workspace/agent", headers=auth_headers, json={"prompt": "Create hello.py"})
        assert agent.status_code == 200
        data = agent.json()
        assert data["mode"] == "workspace"
        assert data["proposed_diff"]["path"] == "hello.py"
        assert data["artifact"]["title"] == "hello.py"
    finally:
        os.environ.pop("WORKSPACE_ROOT", None)
        get_settings.cache_clear()
