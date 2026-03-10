import base64
from typing import Any

import httpx

from app.tools.base import Tool

_API_BASE = "https://api.github.com"
_REQUEST_TIMEOUT = 20
_MAX_OPERATIONS_PER_RUN = 15


class GitHubTool(Tool):
    name = "github"
    description = (
        "Interact with GitHub repositories — read files, list issues, "
        "create issues, search code, and get repo info. "
        "Requires a GitHub personal access token for private repos or write operations. "
        f"Max {_MAX_OPERATIONS_PER_RUN} operations per run."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": [
                    "get_repo",
                    "list_issues",
                    "create_issue",
                    "get_file",
                    "search_code",
                    "list_pulls",
                    "create_comment",
                ],
                "description": "The GitHub operation to perform",
            },
            "owner": {
                "type": "string",
                "description": "Repository owner (user or org)",
            },
            "repo": {
                "type": "string",
                "description": "Repository name",
            },
            "token": {
                "type": "string",
                "description": "GitHub personal access token (required for private repos or write operations)",
            },
            "title": {
                "type": "string",
                "description": "For create_issue: issue title",
            },
            "body": {
                "type": "string",
                "description": "For create_issue/create_comment: body text (markdown supported)",
            },
            "path": {
                "type": "string",
                "description": "For get_file: file path in the repository",
            },
            "query": {
                "type": "string",
                "description": "For search_code: search query",
            },
            "issue_number": {
                "type": "integer",
                "description": "For create_comment: issue or PR number",
            },
            "state": {
                "type": "string",
                "enum": ["open", "closed", "all"],
                "description": "For list_issues/list_pulls: filter by state (default: open)",
            },
        },
        "required": ["operation", "owner", "repo"],
    }

    def __init__(self) -> None:
        super().__init__()
        self._op_count = 0
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Reuse a single httpx client across operations."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=_REQUEST_TIMEOUT)
        return self._client

    async def _run(
        self,
        operation: str,
        owner: str,
        repo: str,
        token: str | None = None,
        title: str | None = None,
        body: str | None = None,
        path: str | None = None,
        query: str | None = None,
        issue_number: int | None = None,
        state: str = "open",
        **kwargs: Any,
    ) -> str:
        self._op_count += 1
        if self._op_count > _MAX_OPERATIONS_PER_RUN:
            return f"Error: operation limit reached ({_MAX_OPERATIONS_PER_RUN} per run)"

        headers: dict[str, str] = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"

        client = await self._get_client()

        handlers = {
            "get_repo": self._get_repo,
            "list_issues": self._list_issues,
            "create_issue": self._create_issue,
            "get_file": self._get_file,
            "search_code": self._search_code,
            "list_pulls": self._list_pulls,
            "create_comment": self._create_comment,
        }

        handler = handlers.get(operation)
        if not handler:
            return f"Error: unknown operation '{operation}'"

        return await handler(
            client=client,
            owner=owner,
            repo=repo,
            headers=headers,
            title=title,
            body=body,
            path=path,
            query=query,
            issue_number=issue_number,
            state=state,
        )

    async def _get_repo(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, **kwargs: Any) -> str:
        resp = await client.get(f"{_API_BASE}/repos/{owner}/{repo}", headers=headers)

        if resp.status_code != 200:
            return f"Error: HTTP {resp.status_code} — {resp.text[:200]}"

        data = resp.json()
        return (
            f"Repository: {data['full_name']}\n"
            f"Description: {data.get('description', 'N/A')}\n"
            f"Stars: {data.get('stargazers_count', 0)} | Forks: {data.get('forks_count', 0)}\n"
            f"Language: {data.get('language', 'N/A')}\n"
            f"Default branch: {data.get('default_branch', 'main')}\n"
            f"Open issues: {data.get('open_issues_count', 0)}\n"
            f"URL: {data.get('html_url', '')}"
        )

    async def _list_issues(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, state: str = "open", **kwargs: Any) -> str:
        resp = await client.get(
            f"{_API_BASE}/repos/{owner}/{repo}/issues",
            headers=headers,
            params={"state": state, "per_page": 20},
        )

        if resp.status_code != 200:
            return f"Error: HTTP {resp.status_code} — {resp.text[:200]}"

        issues = resp.json()
        if not issues:
            return f"No {state} issues found."

        lines = [f"{state.capitalize()} issues for {owner}/{repo}:\n"]
        for issue in issues:
            labels = ", ".join(label["name"] for label in issue.get("labels", []))
            lines.append(
                f"#{issue['number']} — {issue['title']}\n"
                f"  State: {issue['state']} | Labels: {labels or 'none'} | "
                f"By: {issue['user']['login']}"
            )

        return "\n\n".join(lines)

    async def _create_issue(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, title: str | None = None, body: str | None = None, **kwargs: Any) -> str:
        if not title:
            return "Error: 'title' is required to create an issue"

        resp = await client.post(
            f"{_API_BASE}/repos/{owner}/{repo}/issues",
            headers=headers,
            json={"title": title, "body": body or ""},
        )

        if resp.status_code not in (200, 201):
            return f"Error creating issue: HTTP {resp.status_code} — {resp.text[:200]}"

        data = resp.json()
        return f"Issue created: #{data['number']} — {data['title']}\nURL: {data['html_url']}"

    async def _get_file(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, path: str | None = None, **kwargs: Any) -> str:
        if not path:
            return "Error: 'path' is required to get a file"

        resp = await client.get(
            f"{_API_BASE}/repos/{owner}/{repo}/contents/{path}",
            headers=headers,
        )

        if resp.status_code != 200:
            return f"Error: HTTP {resp.status_code} — {resp.text[:200]}"

        data = resp.json()

        # Directory listing
        if isinstance(data, list):
            lines = [f"Directory: {path}\n"]
            for item in data:
                icon = "dir" if item["type"] == "dir" else "file"
                lines.append(f"  [{icon}] {item['name']}")
            return "\n".join(lines)

        # File content
        if data.get("encoding") == "base64":
            content = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
            return f"File: {path} ({data.get('size', 0)} bytes)\n\n{content}"

        return f"File: {path} (binary or unsupported encoding)"

    async def _search_code(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, query: str | None = None, **kwargs: Any) -> str:
        if not query:
            return "Error: 'query' is required for code search"

        search_query = f"{query} repo:{owner}/{repo}"

        resp = await client.get(
            f"{_API_BASE}/search/code",
            headers=headers,
            params={"q": search_query, "per_page": 10},
        )

        if resp.status_code != 200:
            return f"Error: HTTP {resp.status_code} — {resp.text[:200]}"

        data = resp.json()
        items = data.get("items", [])

        if not items:
            return f"No code matches found for '{query}'"

        lines = [f"Code search results for '{query}' ({data.get('total_count', 0)} total):\n"]
        for item in items:
            lines.append(f"  {item['path']} (score: {item.get('score', 'N/A')})")

        return "\n".join(lines)

    async def _list_pulls(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, state: str = "open", **kwargs: Any) -> str:
        resp = await client.get(
            f"{_API_BASE}/repos/{owner}/{repo}/pulls",
            headers=headers,
            params={"state": state, "per_page": 20},
        )

        if resp.status_code != 200:
            return f"Error: HTTP {resp.status_code} — {resp.text[:200]}"

        pulls = resp.json()
        if not pulls:
            return f"No {state} pull requests found."

        lines = [f"{state.capitalize()} PRs for {owner}/{repo}:\n"]
        for pr in pulls:
            lines.append(
                f"#{pr['number']} — {pr['title']}\n"
                f"  {pr['head']['ref']} → {pr['base']['ref']} | By: {pr['user']['login']}"
            )

        return "\n\n".join(lines)

    async def _create_comment(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, issue_number: int | None = None, body: str | None = None, **kwargs: Any) -> str:
        if not issue_number:
            return "Error: 'issue_number' is required to create a comment"
        if not body:
            return "Error: 'body' is required to create a comment"

        resp = await client.post(
            f"{_API_BASE}/repos/{owner}/{repo}/issues/{issue_number}/comments",
            headers=headers,
            json={"body": body},
        )

        if resp.status_code not in (200, 201):
            return f"Error creating comment: HTTP {resp.status_code} — {resp.text[:200]}"

        data = resp.json()
        return f"Comment added to #{issue_number}\nURL: {data['html_url']}"
