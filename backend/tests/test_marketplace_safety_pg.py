"""Marketplace MK0 (docs/MARKETPLACE_PLAN.md): taking someone else's agent is
safe, public pages show no account ids or full names, and only people who used
an agent review it. Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

PUBLISHER, CLONER, OTHER = 0, 1, 2


@pytest.fixture(autouse=True)
def open_limits(w, monkeypatch):
    from app.core import database, rate_limit
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None
    for module in ("app.api.v1.marketplace", "app.api.v1.reviews", "app.api.v1.agent_templates"):
        monkeypatch.setattr(__import__(module, fromlist=["x"]), "check_rate_limit", no_limit)
    monkeypatch.setattr(database, "AsyncSessionFactory", w.factory)


async def _public_agent(w: World, **fields: Any) -> str:
    from app.models.agent import Agent
    agent_id = await w.agent(PUBLISHER)
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == agent_id).values(is_public=True, **fields))
        await db.commit()
    return agent_id


async def _set_name(w: World, who: int, name: str) -> None:
    from app.models.user import User
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[who].id).values(name=name))
        await db.commit()


# ── public pages: no ids, no full names, no publisher statistics ─────────────

async def test_public_agent_shows_a_public_name_and_no_account_data(w):
    await _set_name(w, PUBLISHER, "Long Dang Nguyen")
    agent_id = await _public_agent(w, total_runs=1500, success_rate=12)
    w.as_user(CLONER)
    listed = (await w.client.get("/api/v1/marketplace")).json()["data"]
    detail = (await w.client.get(f"/api/v1/marketplace/{agent_id}")).json()["data"]
    for data in (next(a for a in listed if a["id"] == agent_id), detail):
        assert data["creator_name"] == "Long N."
        assert data["is_mine"] is False
        for hidden in ("creator_id", "user_id", "total_runs", "success_rate"):
            assert hidden not in data
        assert w.users[PUBLISHER].id not in str(data)
    w.as_user(PUBLISHER)
    assert (await w.client.get(f"/api/v1/marketplace/{agent_id}")).json()["data"]["is_mine"] is True


def test_public_name():
    from app.core.marketplace_safety import public_name
    assert public_name("Long Dang Nguyen") == "Long N."
    assert public_name("  ana  ") == "ana"
    assert public_name(None) == public_name("") == "Heedpilot user"


# ── clone: usable tools only, approvals on for what acts outside ─────────────

async def test_clone_keeps_usable_tools_and_asks_before_acting_outside(w):
    agent_id = await _public_agent(w, tools=["web_search", "email_send", "code_interpreter", "http_request", "browser"],
                                   approval_config=None)
    w.as_user(CLONER)
    r = await w.client.post(f"/api/v1/marketplace/{agent_id}/clone")
    assert r.status_code == 201, r.text
    body = r.json()
    clone = body["data"]
    assert clone["tools"] == ["web_search", "email_send", "http_request", "browser"]
    assert body["meta"]["left_out"] == ["code_interpreter"]
    assert body["meta"]["asks_before"] == ["email_send", "http_request"]
    assert clone["approval_config"]["enabled"] is True
    assert set(clone["approval_config"]["tools"]) == {"email_send", "http_request"}  # not search, not browser
    from app.models.agent import Agent
    async with w.factory() as db:
        copy = await db.get(Agent, clone["id"])
        assert copy.source_agent_id == agent_id and copy.user_id == w.users[CLONER].id and not copy.is_public


async def test_clone_keeps_the_sources_own_approvals(w):
    agent_id = await _public_agent(w, tools=["web_search", "file_create"],
                                   approval_config={"enabled": True, "tools": ["file_create"], "timeout_seconds": 600})
    w.as_user(CLONER)
    clone = (await w.client.post(f"/api/v1/marketplace/{agent_id}/clone")).json()["data"]
    assert clone["approval_config"] == {"enabled": True, "tools": ["file_create"], "timeout_seconds": 600}


async def test_template_install_asks_before_acting_outside(w):
    from app.models.agent_template import AgentTemplate
    async with w.factory() as db:
        tpl = AgentTemplate(name="Mailer", description="d", system_prompt="p", tools=["web_search", "email_send"],
                            category="c", icon="i-lucide-mail")
        db.add(tpl)
        await db.commit()
        tpl_id = tpl.id
    w.as_user(CLONER)
    agent = (await w.client.post(f"/api/v1/templates/{tpl_id}/clone")).json()["data"]
    assert agent["approval_config"]["tools"] == ["email_send"]


# ── reviews: only from people who used it ────────────────────────────────────

async def test_review_needs_three_successful_runs_of_a_clone(w):
    agent_id = await _public_agent(w)
    w.as_user(CLONER)
    review = {"rating": 5, "comment": "Works well."}
    r = await w.client.post(f"/api/v1/marketplace/{agent_id}/reviews", json=review)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "USE_FIRST"

    clone_id = (await w.client.post(f"/api/v1/marketplace/{agent_id}/clone")).json()["data"]["id"]
    await w.finished_run(clone_id, CLONER)
    await w.finished_run(clone_id, CLONER)
    await w.finished_run(clone_id, CLONER, status="error")           # a failure doesn't count
    await w.finished_run(clone_id, CLONER, origin="eval")             # nor does an eval's run
    assert (await w.client.post(f"/api/v1/marketplace/{agent_id}/reviews", json=review)).status_code == 403

    await w.finished_run(clone_id, CLONER)
    r = await w.client.post(f"/api/v1/marketplace/{agent_id}/reviews", json=review)
    assert r.status_code == 201, r.text
    out = r.json()["data"]
    assert out["is_mine"] is True and "user_id" not in out and w.users[CLONER].id not in str(out)

    w.as_user(OTHER)  # someone else sees it, not as theirs, without the reviewer's id
    listed = (await w.client.get(f"/api/v1/marketplace/{agent_id}/reviews")).json()["data"]
    assert listed[0]["is_mine"] is False and w.users[CLONER].id not in str(listed)


async def test_runs_of_someone_elses_clone_dont_count(w):
    agent_id = await _public_agent(w)
    w.as_user(OTHER)
    other_clone = (await w.client.post(f"/api/v1/marketplace/{agent_id}/clone")).json()["data"]["id"]
    for _ in range(3):
        await w.finished_run(other_clone, OTHER)
    w.as_user(CLONER)
    r = await w.client.post(f"/api/v1/marketplace/{agent_id}/reviews", json={"rating": 1})
    assert r.status_code == 403


# ── prompt marketplace ───────────────────────────────────────────────────────

async def test_public_prompts_show_no_account_ids(w):
    from app.models.prompt_template import PromptTemplate
    await _set_name(w, PUBLISHER, "Carol Ann Le")
    async with w.factory() as db:
        t = PromptTemplate(user_id=w.users[PUBLISHER].id, name="P", slug=f"p-{w.users[PUBLISHER].id[:6]}",
                           is_public=True, is_active=True)
        db.add(t)
        await db.commit()
    w.as_user(CLONER)
    data = (await w.client.get("/api/v1/marketplace/prompts")).json()["data"]
    row = next(p for p in data if p["name"] == "P")
    assert row["creator_name"] == "Carol L." and "creator_id" not in row and row["is_mine"] is False


# ── seed data never on a live site ───────────────────────────────────────────

def test_seed_scripts_refuse_in_production(monkeypatch):
    from types import SimpleNamespace

    from scripts import _guard
    monkeypatch.setattr("app.config.get_settings", lambda: SimpleNamespace(APP_ENV="production"))
    with pytest.raises(SystemExit, match="refused"):
        _guard.refuse_in_production("seed_marketplace")
    monkeypatch.setattr("app.config.get_settings", lambda: SimpleNamespace(APP_ENV="development"))
    _guard.refuse_in_production("seed_marketplace")  # no exit
