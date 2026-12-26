from __future__ import annotations

import difflib
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Optional

from app.core.config import get_settings
from app.core.logging import redact_secrets

# Safety limits
MAX_FILE_BYTES = 512_000
MAX_TREE_ENTRIES = 300
MAX_SEARCH_RESULTS = 80
MAX_TERMINAL_OUTPUT = 16_000

_IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".dart_tool",
    ".pytest_cache",
    "build",
    "dist",
    ".vercel",
}

_DESTRUCTIVE_CMD_PATTERNS = [
    re.compile(r"\brm\s+-[rf]+", re.IGNORECASE),
    re.compile(r"\bremove-item\b.*-recurse", re.IGNORECASE),
    re.compile(r"\bdel\s+/s", re.IGNORECASE),
    re.compile(r"\bformat\s+[a-z]:", re.IGNORECASE),
    re.compile(r"\bgit\s+push\s+.*--force\b", re.IGNORECASE),
    re.compile(r"\bgit\s+reset\s+--hard\b", re.IGNORECASE),
    re.compile(r"\bdrop\s+(table|database)\b", re.IGNORECASE),
    re.compile(r"\bshutdown\b|\breboot\b", re.IGNORECASE),
    re.compile(r"\bcurl\b.*\|\s*(sh|bash)\b", re.IGNORECASE),
]

_STARTER_FILES: dict[str, str] = {
    "README.md": (
        "# KANNA CODE Workspace\n\n"
        "Welcome to the **Antigravity-style** agentic IDE workspace inside **KANNA CODE**.\n\n"
        "Try asking the Agent on the right:\n"
        "- `List files in workspace`\n"
        "- `Read main.py`\n"
        "- `Create a file notes.md with my sprint goals`\n"
        "- `Prepare my daily plan using Gmail, Calendar and GitHub.`\n"
        "- `Send an email to Rahul about tomorrow's meeting.`\n"
    ),
    "app/main.py": (
        '"""Sample FastAPI entry point inside the KANNA CODE workspace."""\n'
        "from fastapi import FastAPI\n\n"
        'app = FastAPI(title="KANNA Sample Service")\n\n\n'
        '@app.get("/health")\n'
        "def health() -> dict[str, str]:\n"
        '    return {"status": "ok", "service": "kanna-code"}\n'
    ),
    "app/agent_demo.py": (
        '"""Example helper demonstrating structured task planning."""\n\n'
        "def plan_tasks(goal: str) -> list[str]:\n"
        "    return [\n"
        '        f"Understand goal: {goal}",\n'
        '        "Inspect workspace files",\n'
        '        "Draft minimal diff",\n'
        '        "Verify with tests",\n'
        "    ]\n"
    ),
    "tests/test_sample.py": (
        "from app.agent_demo import plan_tasks\n\n\n"
        "def test_plan_tasks_returns_steps() -> None:\n"
        '    steps = plan_tasks("Add auth middleware")\n'
        "    assert len(steps) == 4\n"
    ),
}


class WorkspaceError(ValueError):
    def __init__(self, message: str, *, status_code: int = 400, code: str = "workspace_error") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def get_workspace_root() -> Path:
    settings = get_settings()
    if settings.workspace_root:
        root = Path(settings.workspace_root).resolve()
    elif os.getenv("VERCEL"):
        root = Path("/tmp/kanna_workspace").resolve()
    else:
        root = (Path(__file__).resolve().parents[3] / "kanna_workspace").resolve()
    root.mkdir(parents=True, exist_ok=True)
    # Seed starter files only when workspace is completely empty
    if not any(root.iterdir()):
        for rel_path, content in _STARTER_FILES.items():
            target = root / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
    return root


def resolve_safe_path(rel_path: str) -> Path:
    """Resolves a relative path strictly inside workspace_root (blocks path traversal)."""
    root = get_workspace_root()
    cleaned = (rel_path or "").replace("\\", "/").lstrip("/")
    if not cleaned or cleaned == ".":
        return root
    if ".." in Path(cleaned).parts:
        raise WorkspaceError("Path traversal ('..') is blocked.", status_code=403, code="path_traversal")
    resolved = (root / cleaned).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise WorkspaceError("Access outside the workspace root is blocked.", status_code=403, code="path_traversal") from exc
    return resolved


def list_file_tree() -> dict[str, Any]:
    root = get_workspace_root()
    entries: list[dict[str, Any]] = []

    def _walk(directory: Path) -> None:
        if len(entries) >= MAX_TREE_ENTRIES:
            return
        try:
            children = sorted(directory.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            return
        for child in children:
            if len(entries) >= MAX_TREE_ENTRIES:
                return
            if child.name in _IGNORED_DIRS:
                continue
            rel = child.relative_to(root).as_posix()
            if child.is_dir():
                entries.append({"path": rel, "name": child.name, "type": "dir"})
                _walk(child)
            elif child.is_file():
                try:
                    size = child.stat().st_size
                except OSError:
                    size = 0
                entries.append({
                    "path": rel,
                    "name": child.name,
                    "type": "file",
                    "size": size,
                    "ext": child.suffix.lstrip(".").lower(),
                })

    _walk(root)
    return {"root_name": root.name, "entries": entries, "truncated": len(entries) >= MAX_TREE_ENTRIES}


def read_workspace_file(rel_path: str) -> dict[str, Any]:
    path = resolve_safe_path(rel_path)
    if not path.exists() or not path.is_file():
        raise WorkspaceError(f"File '{rel_path}' not found.", status_code=404, code="file_not_found")
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise WorkspaceError(f"File exceeds {MAX_FILE_BYTES // 1024} KB preview limit.", status_code=413, code="file_too_large")
    content = path.read_text(encoding="utf-8", errors="replace")
    return {
        "path": path.relative_to(get_workspace_root()).as_posix(),
        "name": path.name,
        "ext": path.suffix.lstrip(".").lower(),
        "size": size,
        "content": content,
    }


def compute_unified_diff(rel_path: str, old_content: str, new_content: str) -> dict[str, Any]:
    old_lines = old_content.splitlines(keepends=True)
    new_lines = new_content.splitlines(keepends=True)
    diff_lines = list(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
        )
    )
    additions = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    deletions = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    return {
        "path": rel_path,
        "diff": "".join(diff_lines),
        "additions": additions,
        "deletions": deletions,
        "has_changes": bool(diff_lines),
    }


def write_workspace_file(rel_path: str, content: str) -> dict[str, Any]:
    path = resolve_safe_path(rel_path)
    if path == get_workspace_root():
        raise WorkspaceError("Invalid file path.")
    old_content = path.read_text(encoding="utf-8", errors="replace") if path.exists() and path.is_file() else ""
    created = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    norm_rel = path.relative_to(get_workspace_root()).as_posix()
    diff_info = compute_unified_diff(norm_rel, old_content, content)
    return {
        "path": norm_rel,
        "created": created,
        "bytes": len(content.encode("utf-8")),
        **diff_info,
    }


def delete_workspace_entry(rel_path: str) -> dict[str, Any]:
    path = resolve_safe_path(rel_path)
    root = get_workspace_root()
    if path == root:
        raise WorkspaceError("Cannot delete workspace root.", status_code=403)
    if not path.exists():
        raise WorkspaceError(f"Path '{rel_path}' not found.", status_code=404)
    norm_rel = path.relative_to(root).as_posix()
    if path.is_file():
        path.unlink()
    else:
        import shutil
        shutil.rmtree(path)
    return {"path": norm_rel, "deleted": True}


def search_workspace(query: str) -> dict[str, Any]:
    needle = (query or "").strip()
    if not needle:
        return {"query": "", "matches": []}
    lower_needle = needle.lower()
    root = get_workspace_root()
    matches: list[dict[str, Any]] = []

    for entry in list_file_tree()["entries"]:
        if entry["type"] != "file":
            continue
        p = root / entry["path"]
        try:
            if p.stat().st_size > MAX_FILE_BYTES:
                continue
            lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for idx, line in enumerate(lines, start=1):
            if lower_needle in line.lower():
                matches.append({
                    "path": entry["path"],
                    "line": idx,
                    "preview": line.strip()[:160],
                })
                if len(matches) >= MAX_SEARCH_RESULTS:
                    return {"query": needle, "matches": matches, "truncated": True}
    return {"query": needle, "matches": matches, "truncated": False}


def is_destructive_command(command: str) -> bool:
    return any(pat.search(command) for pat in _DESTRUCTIVE_CMD_PATTERNS)


def run_terminal_command(command: str, *, allow_destructive: bool = False) -> dict[str, Any]:
    """Runs a shell command scoped to workspace_root when ENABLE_LOCAL_TERMINAL=true."""
    cmd = (command or "").strip()
    if not cmd:
        raise WorkspaceError("Command cannot be empty.")

    if is_destructive_command(cmd) and not allow_destructive:
        raise WorkspaceError(
            "Command blocked: looks destructive. Explicit approval is required before running it.",
            status_code=403,
            code="destructive_command_blocked",
        )

    settings = get_settings()
    if not settings.enable_local_terminal:
        return {
            "command": cmd,
            "executed": False,
            "exit_code": None,
            "stdout": "",
            "stderr": (
                "Local terminal execution is disabled on this public serverless deployment for security.\n"
                "Run KANNA CODE locally with ENABLE_LOCAL_TERMINAL=true in backend/.env to execute real shell commands."
            ),
            "cwd": get_workspace_root().name,
        }

    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(get_workspace_root()),
            capture_output=True,
            text=True,
            timeout=settings.terminal_timeout_seconds,
        )
        stdout = redact_secrets(proc.stdout or "")[:MAX_TERMINAL_OUTPUT]
        stderr = redact_secrets(proc.stderr or "")[:MAX_TERMINAL_OUTPUT]
        return {
            "command": cmd,
            "executed": True,
            "exit_code": proc.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "cwd": get_workspace_root().name,
        }
    except subprocess.TimeoutExpired:
        return {
            "command": cmd,
            "executed": True,
            "exit_code": -1,
            "stdout": "",
            "stderr": f"Command timed out after {settings.terminal_timeout_seconds}s.",
            "cwd": get_workspace_root().name,
        }


def get_git_summary() -> dict[str, Any]:
    root = get_workspace_root()
    if not (root / ".git").exists():
        return {"is_repo": False, "branch": None, "changes": [], "diff": ""}
    try:
        branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout.strip()
        status_out = subprocess.run(
            ["git", "status", "--short"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout
        diff_out = subprocess.run(
            ["git", "diff", "--no-color"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout[:MAX_TERMINAL_OUTPUT]
        changes = [ln for ln in status_out.splitlines() if ln.strip()]
        return {"is_repo": True, "branch": branch or "main", "changes": changes, "diff": diff_out}
    except Exception:
        return {"is_repo": False, "branch": None, "changes": [], "diff": ""}


def run_coding_agent_plan(prompt: str) -> dict[str, Any]:
    """Deterministic local IDE agent planner producing live steps, tool calls, and proposed diffs."""
    text = (prompt or "").strip()
    lower = text.lower()
    steps: list[dict[str, str]] = []
    tool_calls: list[dict[str, Any]] = []
    proposed_diff: Optional[dict[str, Any]] = None
    artifact: Optional[dict[str, str]] = None
    reply = ""

    # 1. List files
    if any(k in lower for k in ("list file", "show file", "workspace file", "explorer", "tree")):
        tree = list_file_tree()
        steps = [
            {"title": "Scan workspace root", "status": "done"},
            {"title": "Format directory tree", "status": "done"},
        ]
        tool_calls = [{"tool": "workspace.list_tree", "status": "succeeded", "summary": f"{len(tree['entries'])} entries"}]
        listing = "\n".join(f"{'📁' if e['type'] == 'dir' else '📄'} {e['path']}" for e in tree["entries"])
        reply = f"Found **{len(tree['entries'])}** item(s) in workspace `{tree['root_name']}`:\n\n{listing}"
        return {"mode": "workspace", "reply": reply, "steps": steps, "tool_calls": tool_calls, "proposed_diff": None, "artifact": None}

    # 2. Create / generate a file -> produce proposed diff (requires user click to Apply!)
    create_match = re.search(r"(?:create|write|make|generate)\s+(?:a\s+)?(?:file\s+)?([a-zA-Z0-9_./-]+\.[a-zA-Z0-9]+)", text, re.IGNORECASE)
    if create_match:
        rel_path = create_match.group(1)
        safe_path = resolve_safe_path(rel_path)
        rel_path = safe_path.relative_to(get_workspace_root()).as_posix()
        if rel_path.endswith(".py"):
            content = (
                f'"""Generated by KANNA CODE Agent for: {text}"""\n\n'
                "def main() -> None:\n"
                f'    print("Hello from {rel_path}")\n\n\n'
                'if __name__ == "__main__":\n'
                "    main()\n"
            )
        elif rel_path.endswith(".md"):
            content = f"# {rel_path}\n\nGenerated by **KANNA CODE Agent**.\n\n## Request\n{text}\n\n## Next Steps\n- [ ] Review generated content\n- [ ] Refine requirements\n"
        elif rel_path.endswith(".html"):
            content = (
                "<!DOCTYPE html>\n<html><head><meta charset='UTF-8'><title>KANNA Artifact</title></head>"
                "<body style='font-family:system-ui;padding:32px;background:#0f172a;color:#f1f5f9;'>"
                f"<h1>KANNA CODE Preview</h1><p>Generated for: {text}</p></body></html>\n"
            )
        else:
            content = f"// Generated by KANNA CODE Agent\n// Request: {text}\n"

        old = ""
        try:
            old = read_workspace_file(rel_path)["content"]
        except WorkspaceError:
            pass
        diff_info = compute_unified_diff(rel_path, old, content)
        proposed_diff = {**diff_info, "new_content": content, "is_new_file": old == ""}
        steps = [
            {"title": "Analyze file request", "status": "done"},
            {"title": f"Draft {rel_path}", "status": "done"},
            {"title": "Await approval to write diff", "status": "in_progress"},
        ]
        tool_calls = [{"tool": "workspace.propose_write", "status": "awaiting_approval", "summary": rel_path}]
        artifact = {"title": rel_path, "type": "markdown" if rel_path.endswith(".md") else "code", "content": content}
        reply = f"Drafted **`{rel_path}`** (+{diff_info['additions']} / -{diff_info['deletions']}). Review the diff and click **Apply Change** to write it to the workspace."
        return {"mode": "workspace", "reply": reply, "steps": steps, "tool_calls": tool_calls, "proposed_diff": proposed_diff, "artifact": artifact}

    # 3. Read a file
    read_match = re.search(r"(?:read|open|show|inspect|explain)\s+([a-zA-Z0-9_./-]+\.[a-zA-Z0-9]+)", text, re.IGNORECASE)
    if read_match:
        rel_path = read_match.group(1)
        try:
            f = read_workspace_file(rel_path)
            lines_count = len(f["content"].splitlines())
            steps = [
                {"title": f"Locate {rel_path}", "status": "done"},
                {"title": f"Read {lines_count} lines", "status": "done"},
            ]
            tool_calls = [{"tool": "workspace.read_file", "status": "succeeded", "summary": f"{rel_path} ({lines_count} lines)"}]
            artifact = {"title": f["path"], "type": "code", "content": f["content"]}
            reply = f"Opened **`{f['path']}`** ({lines_count} lines, {f['size']} bytes) in the Artifacts pane."
            return {"mode": "workspace", "reply": reply, "steps": steps, "tool_calls": tool_calls, "proposed_diff": None, "artifact": artifact}
        except WorkspaceError as exc:
            return {
                "mode": "workspace",
                "reply": f"Could not read `{rel_path}`: {exc}",
                "steps": [{"title": f"Locate {rel_path}", "status": "failed"}],
                "tool_calls": [{"tool": "workspace.read_file", "status": "failed", "summary": str(exc)}],
                "proposed_diff": None,
                "artifact": None,
            }

    # 4. Run terminal command
    if lower.startswith("run ") or lower.startswith("exec ") or "pytest" in lower:
        cmd = text[4:].strip() if lower.startswith("run ") else (text[5:].strip() if lower.startswith("exec ") else "pytest -q")
        term = run_terminal_command(cmd)
        steps = [
            {"title": "Validate command safety", "status": "done"},
            {"title": f"Execute `{cmd}`", "status": "done" if term["executed"] and term["exit_code"] == 0 else "pending"},
        ]
        tool_calls = [{"tool": "terminal.run", "status": "succeeded" if term["executed"] else "blocked", "summary": cmd}]
        out = (term["stdout"] or term["stderr"]).strip()
        reply = f"Terminal (`{cmd}`):\n```\n{out[:1200]}\n```"
        return {"mode": "workspace", "reply": reply, "steps": steps, "tool_calls": tool_calls, "proposed_diff": None, "artifact": None, "terminal_result": term}

    # Otherwise delegate to productivity / MCP automation engine
    return {"mode": "automation"}
