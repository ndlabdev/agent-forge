import base64
from typing import Any
from urllib.parse import quote

import httpx

from app.tools.base import Tool

_API_BASE = "https://api.github.com"
_REQUEST_TIMEOUT = 20
_MAX_OPERATIONS_PER_RUN = 15


def _rate_limit_suffix(resp: httpx.Response) -> str:
    if resp.headers.get("x-ratelimit-remaining") == "0":
        reset = resp.headers.get("x-ratelimit-reset", "")
        return f" [GitHub rate limit exhausted; resets at unix={reset}]"
    return ""


def _seg(value: str | int | None) -> str:
    """URL-encode a path segment. Strict: no slashes pass through.

    Without this, an agent-supplied owner/repo containing `..`, `/`, `?`, `#`
    can change request semantics (e.g. `owner=foo&` overrides query params).
    """
    return quote(str(value or ""), safe="")


DEFAULT_SECRET = "GITHUB_TOKEN"


class GitHubTool(Tool):
    name = "github"
    description = (
        "Interact with GitHub: browse repos, manage issues/PRs, read files, and search code. Uses the token "
        "saved as the secret GITHUB_TOKEN when there is one (needed for private repos and for writing); "
        "never ask for or write a token."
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
            },
            "owner": {
                "type": "string",
            },
            "repo": {
                "type": "string",
            },
            "title": {
                "type": "string",
            },
            "body": {
                "type": "string",
            },
            "path": {
                "type": "string",
            },
            "query": {
                "type": "string",
            },
            "issue_number": {
                "type": "integer",
            },
            "state": {
                "type": "string",
                "enum": ["open", "closed", "all"],
            },
        },
        "required": ["operation", "owner", "repo"],
    }

    def __init__(self) -> None:
        super().__init__()
        self._op_count = 0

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
        # The saved token; a token in the call is honoured for agents made before.
        token = token or await self._saved_secret(DEFAULT_SECRET)
        if token:
            headers["Authorization"] = f"Bearer {token}"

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

        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT) as client:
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
        resp = await client.get(f"{_API_BASE}/repos/{_seg(owner)}/{_seg(repo)}", headers=headers)

        if resp.status_code != 200:
            return f"Error: HTTP {resp.status_code} — {resp.text[:200]}{_rate_limit_suffix(resp)}"

        data = resp.json()
        parts = [
            f"{data['full_name']} ★{data.get('stargazers_count', 0)} ⑂{data.get('forks_count', 0)}",
            f"lang={data.get('language') or '-'} branch={data.get('default_branch', 'main')} open_issues={data.get('open_issues_count', 0)}",
        ]
        if data.get("description"):
            parts.append(data["description"])
        parts.append(data.get("html_url", ""))
        return "\n".join(parts)

    async def _list_issues(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, state: str = "open", **kwargs: Any) -> str:
        resp = await client.get(
            f"{_API_BASE}/repos/{_seg(owner)}/{_seg(repo)}/issues",
            headers=headers,
            params={"state": state, "per_page": 20},
        )

        if resp.status_code != 200:
            return f"Error: HTTP {resp.status_code} — {resp.text[:200]}{_rate_limit_suffix(resp)}"

        issues = resp.json()
        if not issues:
            return f"No {state} issues."

        lines = []
        for issue in issues:
            labels = ",".join(label["name"] for label in issue.get("labels", []))
            tail = f" [{labels}]" if labels else ""
            lines.append(
                f"#{issue['number']} ({issue['state']}, @{issue['user']['login']}){tail} {issue['title']}"
            )
        return "\n".join(lines)

    async def _create_issue(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, title: str | None = None, body: str | None = None, **kwargs: Any) -> str:
        if not title:
            return "Error: 'title' is required to create an issue"

        resp = await client.post(
            f"{_API_BASE}/repos/{_seg(owner)}/{_seg(repo)}/issues",
            headers=headers,
            json={"title": title, "body": body or ""},
        )

        if resp.status_code not in (200, 201):
            return f"Error creating issue: HTTP {resp.status_code} — {resp.text[:200]}{_rate_limit_suffix(resp)}"

        data = resp.json()
        return f"Issue created: #{data['number']} — {data['title']}\nURL: {data['html_url']}"

    async def _get_file(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, path: str | None = None, **kwargs: Any) -> str:
        if not path:
            return "Error: 'path' is required to get a file"

        encoded_path = quote(path, safe="/")
        resp = await client.get(
            f"{_API_BASE}/repos/{_seg(owner)}/{_seg(repo)}/contents/{encoded_path}",
            headers=headers,
        )

        if resp.status_code != 200:
            return f"Error: HTTP {resp.status_code} — {resp.text[:200]}{_rate_limit_suffix(resp)}"

        data = resp.json()

        if isinstance(data, list):
            return "\n".join(
                f"{'d' if item['type'] == 'dir' else 'f'} {item['name']}"
                for item in data
            )

        if data.get("encoding") == "base64":
            content = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
            return content

        return f"{path} (binary)"

    async def _search_code(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, query: str | None = None, **kwargs: Any) -> str:
        if not query:
            return "Error: 'query' is required for code search"

        # Note: search_query is passed via params (httpx encodes it); only
        # the q-string content itself remains LLM-controlled — the repo qualifier
        # is a GitHub filter, not a path.
        search_query = f"{query} repo:{owner}/{repo}"

        resp = await client.get(
            f"{_API_BASE}/search/code",
            headers=headers,
            params={"q": search_query, "per_page": 10},
        )

        if resp.status_code != 200:
            return f"Error: HTTP {resp.status_code} — {resp.text[:200]}{_rate_limit_suffix(resp)}"

        data = resp.json()
        items = data.get("items", [])

        if not items:
            return "No matches."

        total = data.get("total_count", 0)
        lines = [f"{len(items)}/{total} matches:"] + [item["path"] for item in items]
        return "\n".join(lines)

    async def _list_pulls(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, state: str = "open", **kwargs: Any) -> str:
        resp = await client.get(
            f"{_API_BASE}/repos/{_seg(owner)}/{_seg(repo)}/pulls",
            headers=headers,
            params={"state": state, "per_page": 20},
        )

        if resp.status_code != 200:
            return f"Error: HTTP {resp.status_code} — {resp.text[:200]}{_rate_limit_suffix(resp)}"

        pulls = resp.json()
        if not pulls:
            return f"No {state} PRs."

        lines = []
        for pr in pulls:
            lines.append(
                f"#{pr['number']} ({pr['head']['ref']}→{pr['base']['ref']}, @{pr['user']['login']}) {pr['title']}"
            )
        return "\n".join(lines)

    async def _create_comment(self, client: httpx.AsyncClient, owner: str, repo: str, headers: dict, issue_number: int | None = None, body: str | None = None, **kwargs: Any) -> str:
        if not issue_number:
            return "Error: 'issue_number' is required to create a comment"
        if not body:
            return "Error: 'body' is required to create a comment"

        resp = await client.post(
            f"{_API_BASE}/repos/{_seg(owner)}/{_seg(repo)}/issues/{_seg(issue_number)}/comments",
            headers=headers,
            json={"body": body},
        )

        if resp.status_code not in (200, 201):
            return f"Error creating comment: HTTP {resp.status_code} — {resp.text[:200]}{_rate_limit_suffix(resp)}"

        data = resp.json()
        return f"Comment added to #{issue_number}\nURL: {data['html_url']}"
