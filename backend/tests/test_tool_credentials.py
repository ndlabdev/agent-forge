"""Slack, GitHub and Google Sheets take their credential from Settings →
Secrets, not as an argument the model writes (docs/CORE_CAPABILITIES_ANALYSIS.md
C2). An agent made before, whose run still passes it, keeps working. Which
secret a run may read: tests/test_org_scope_pg.py."""

from __future__ import annotations

import httpx
import pytest

from app.tools import slack_notify
from app.tools.github_tool import GitHubTool
from app.tools.google_sheets import GoogleSheetsTool
from app.tools.slack_notify import SlackNotifyTool


def _saved(values: dict[str, str]):
    asked: list[str] = []

    async def saved(self, name: str):
        asked.append(name)
        return values.get(name)
    return saved, asked


@pytest.mark.parametrize("tool,credential", [
    (SlackNotifyTool, "webhook_url"), (GitHubTool, "token"), (GoogleSheetsTool, "service_account_key"),
])
def test_the_model_is_never_asked_for_the_credential(tool, credential):
    schema = tool.input_schema
    assert credential not in schema["properties"]
    assert credential not in schema.get("required", [])
    assert "never ask" in tool.description.lower()


@pytest.fixture
def slack_posts(monkeypatch):
    posts: list[tuple[str, dict]] = []

    async def pinned(url):
        return url, "hooks.slack.com", {}
    monkeypatch.setattr(slack_notify, "resolve_pinned", pinned)
    real = httpx.AsyncClient

    def client(*a, **kw):
        def handler(request: httpx.Request) -> httpx.Response:
            import json
            posts.append((str(request.url), json.loads(request.content)))
            return httpx.Response(200, text="ok")
        kw["transport"] = httpx.MockTransport(handler)
        return real(*a, **kw)
    monkeypatch.setattr(slack_notify.httpx, "AsyncClient", client)
    return posts


@pytest.mark.asyncio
async def test_slack_posts_through_the_saved_webhook(monkeypatch, slack_posts):
    saved, asked = _saved({"SLACK_WEBHOOK_URL": "https://hooks.slack.com/services/T0/B0/x"})
    monkeypatch.setattr(SlackNotifyTool, "_saved_secret", saved)
    assert await SlackNotifyTool()._run(message="Deployed") == "Sent."
    assert asked == ["SLACK_WEBHOOK_URL"]
    assert slack_posts == [("https://hooks.slack.com/services/T0/B0/x", {"text": "Deployed"})]


@pytest.mark.asyncio
async def test_slack_another_saved_webhook_by_name(monkeypatch, slack_posts):
    saved, asked = _saved({"SLACK_OPS": "https://hooks.slack.com/services/T0/B1/y"})
    monkeypatch.setattr(SlackNotifyTool, "_saved_secret", saved)
    assert await SlackNotifyTool()._run(message="hi", webhook_secret="SLACK_OPS") == "Sent."
    assert asked == ["SLACK_OPS"] and slack_posts[0][0].endswith("/B1/y")


@pytest.mark.asyncio
async def test_slack_without_a_saved_webhook_says_where_to_save_it(monkeypatch, slack_posts):
    saved, _ = _saved({})
    monkeypatch.setattr(SlackNotifyTool, "_saved_secret", saved)
    out = await SlackNotifyTool()._run(message="hi")
    assert out.startswith("Error: no Slack webhook saved as the secret SLACK_WEBHOOK_URL")
    assert "Settings → Secrets" in out and "don't ask for the URL" in out
    assert slack_posts == []


@pytest.mark.asyncio
async def test_slack_an_agent_made_before_still_passes_the_url(monkeypatch, slack_posts):
    saved, asked = _saved({})
    monkeypatch.setattr(SlackNotifyTool, "_saved_secret", saved)
    out = await SlackNotifyTool()._run(message="hi", webhook_url="https://hooks.slack.com/services/T0/B2/z")
    assert out == "Sent." and asked == []


@pytest.mark.asyncio
async def test_github_uses_the_saved_token(monkeypatch):
    saved, asked = _saved({"GITHUB_TOKEN": "ghp_saved"})
    monkeypatch.setattr(GitHubTool, "_saved_secret", saved)
    seen = {}

    async def get_repo(self, client, owner, repo, headers, **kw):
        seen["auth"] = headers.get("Authorization")
        return "repo"
    monkeypatch.setattr(GitHubTool, "_get_repo", get_repo)
    assert await GitHubTool()._run(operation="get_repo", owner="a", repo="b") == "repo"
    assert seen["auth"] == "Bearer ghp_saved" and asked == ["GITHUB_TOKEN"]


@pytest.mark.asyncio
async def test_github_without_a_token_reads_public_repos(monkeypatch):
    saved, _ = _saved({})
    monkeypatch.setattr(GitHubTool, "_saved_secret", saved)
    seen = {}

    async def get_repo(self, client, owner, repo, headers, **kw):
        seen["auth"] = headers.get("Authorization")
        return "repo"
    monkeypatch.setattr(GitHubTool, "_get_repo", get_repo)
    await GitHubTool()._run(operation="get_repo", owner="a", repo="b")
    assert seen["auth"] is None


@pytest.mark.asyncio
async def test_sheets_without_a_saved_key_says_where_to_save_it(monkeypatch):
    saved, asked = _saved({})
    monkeypatch.setattr(GoogleSheetsTool, "_saved_secret", saved)
    out = await GoogleSheetsTool()._run(operation="read", spreadsheet_id="s", range="A1:B2")
    assert out.startswith("Error: no service-account key saved as the secret GOOGLE_SERVICE_ACCOUNT_KEY")
    assert asked == ["GOOGLE_SERVICE_ACCOUNT_KEY"]


@pytest.mark.asyncio
async def test_sheets_reads_the_key_by_name(monkeypatch):
    saved, asked = _saved({"SHEETS_KEY": "{not json"})
    monkeypatch.setattr(GoogleSheetsTool, "_saved_secret", saved)
    out = await GoogleSheetsTool()._run(operation="read", spreadsheet_id="s", range="A1", key_secret="SHEETS_KEY")
    assert out == "Error: invalid service account key JSON" and asked == ["SHEETS_KEY"]
