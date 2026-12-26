from __future__ import annotations

from typing import Any, Optional

from app.core.security import sanitize_untrusted_payload
from app.services.integrations.base import request_with_retry

GITHUB_API_BASE = "https://api.github.com"


class GitHubClient:
    """Real GitHub REST API client (compatible with GitHub App user-to-server & OAuth tokens)."""

    def __init__(self, access_token: str) -> None:
        self._headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    async def list_repositories(self, per_page: int = 15) -> list[dict[str, Any]]:
        # GitHub returns a JSON list; wrap with httpx directly via base client handling
        import httpx
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{GITHUB_API_BASE}/user/repos",
                headers=self._headers,
                params={"sort": "updated", "per_page": min(per_page, 50)},
            )
            if resp.status_code == 401:
                from app.services.integrations.base import IntegrationError
                raise IntegrationError("GitHub token expired or unauthorized.", status_code=401, token_expired=True)
            if resp.status_code >= 400:
                from app.services.integrations.base import IntegrationError
                raise IntegrationError(f"GitHub API error ({resp.status_code}).", status_code=resp.status_code)
            raw_list = resp.json()
        repos = [
            {
                "full_name": r.get("full_name"),
                "private": bool(r.get("private")),
                "default_branch": r.get("default_branch", "main"),
                "open_issues_count": r.get("open_issues_count", 0),
                "updated_at": r.get("updated_at"),
                "description": r.get("description") or "",
                "is_demo": False,
            }
            for r in (raw_list or [])
        ]
        sanitized, _ = sanitize_untrusted_payload(repos, source_label="github")
        return sanitized

    async def list_issues(self, repo: Optional[str] = None, state: str = "open", per_page: int = 15) -> tuple[list[dict[str, Any]], list[str]]:
        import httpx
        from app.services.integrations.base import IntegrationError
        url = f"{GITHUB_API_BASE}/repos/{repo}/issues" if repo else f"{GITHUB_API_BASE}/issues"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                url,
                headers=self._headers,
                params={"state": state, "per_page": min(per_page, 30)},
            )
            if resp.status_code == 401:
                raise IntegrationError("GitHub token expired or unauthorized.", status_code=401, token_expired=True)
            if resp.status_code == 429:
                raise IntegrationError("GitHub API rate limit reached.", status_code=429, rate_limited=True, retryable=True)
            if resp.status_code >= 400:
                raise IntegrationError(f"GitHub API error ({resp.status_code}).", status_code=resp.status_code)
            raw_list = resp.json()

        items = []
        for it in (raw_list or []):
            if "pull_request" in it:
                continue  # Keep PRs separate from issues
            items.append(
                {
                    "number": it.get("number"),
                    "repo": repo or it.get("repository", {}).get("full_name", ""),
                    "title": it.get("title"),
                    "state": it.get("state"),
                    "author": it.get("user", {}).get("login", ""),
                    "labels": [lb.get("name") for lb in (it.get("labels", []) or [])],
                    "created_at": it.get("created_at"),
                    "html_url": it.get("html_url"),
                    "is_demo": False,
                }
            )
        return sanitize_untrusted_payload(items, source_label="github")

    async def list_pull_requests(self, repo: Optional[str] = None, state: str = "open", per_page: int = 15) -> tuple[list[dict[str, Any]], list[str]]:
        import httpx
        from app.services.integrations.base import IntegrationError
        warnings: list[str] = []
        prs: list[dict[str, Any]] = []
        if repo:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{GITHUB_API_BASE}/repos/{repo}/pulls",
                    headers=self._headers,
                    params={"state": state, "per_page": min(per_page, 30)},
                )
                if resp.status_code == 401:
                    raise IntegrationError("GitHub token expired or unauthorized.", status_code=401, token_expired=True)
                if resp.status_code >= 400:
                    raise IntegrationError(f"GitHub API error ({resp.status_code}).", status_code=resp.status_code)
                for p in resp.json() or []:
                    prs.append(
                        {
                            "number": p.get("number"),
                            "repo": repo,
                            "title": p.get("title"),
                            "state": p.get("state"),
                            "draft": bool(p.get("draft")),
                            "author": p.get("user", {}).get("login", ""),
                            "head": p.get("head", {}).get("ref", ""),
                            "base": p.get("base", {}).get("ref", ""),
                            "updated_at": p.get("updated_at"),
                            "html_url": p.get("html_url"),
                            "is_demo": False,
                        }
                    )
        else:
            data = await request_with_retry(
                "GET",
                f"{GITHUB_API_BASE}/search/issues",
                headers=self._headers,
                params={"q": f"is:pr is:{state} involves:@me", "per_page": min(per_page, 20)},
                idempotent=True,
            )
            for p in data.get("items", []) or []:
                repo_url = p.get("repository_url", "")
                repo_name = "/".join(repo_url.split("/")[-2:]) if repo_url else ""
                prs.append(
                    {
                        "number": p.get("number"),
                        "repo": repo_name,
                        "title": p.get("title"),
                        "state": p.get("state"),
                        "draft": bool(p.get("draft")),
                        "author": p.get("user", {}).get("login", ""),
                        "updated_at": p.get("updated_at"),
                        "html_url": p.get("html_url"),
                        "is_demo": False,
                    }
                )
        sanitized, w = sanitize_untrusted_payload(prs, source_label="github")
        warnings.extend(w)
        return sanitized, sorted(set(warnings))

    async def create_issue(
        self,
        repo: str,
        title: str,
        body: str = "",
        labels: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"title": title, "body": body}
        if labels:
            payload["labels"] = labels
        data = await request_with_retry(
            "POST",
            f"{GITHUB_API_BASE}/repos/{repo}/issues",
            headers=self._headers,
            json_body=payload,
            idempotent=False,  # Prevent duplicate issues on ambiguous retry
        )
        return {
            "issue_number": data.get("number"),
            "repo": repo,
            "title": data.get("title", title),
            "html_url": data.get("html_url"),
            "status": "created",
            "is_demo": False,
        }
