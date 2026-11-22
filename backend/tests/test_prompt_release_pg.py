"""Prompt Library PL0 (docs/PROMPT_LIBRARY_PLAN.md §7.1–7.2): a linked prompt
is checked when it is linked and on every run — scope, released version,
values — and a run never uses other instructions in its place; versions are
released (or rolled back) explicitly; deleting a prompt in use detaches its
agents. On real Postgres; skipped unless TEST_PG_URL is set."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select, update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def quiet(w, monkeypatch):
    """No rate limiter (Redis), no cache (Redis); sessions the code opens use the test database."""
    from app.api.v1 import agent_versions
    from app.core import database, rate_limit, response_cache
    from app.services import prompt_resolver
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None

    async def nothing(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(response_cache, "cache_invalidate", nothing)
    monkeypatch.setattr(agent_versions, "check_rate_limit", nothing)
    monkeypatch.setattr(prompt_resolver, "cache_get", nothing)
    monkeypatch.setattr(prompt_resolver, "cache_set", nothing)
    monkeypatch.setattr(database, "AsyncSessionFactory", w.factory)


@pytest.fixture()
def llm(w, monkeypatch):
    """The fake model; records the system prompt of each call."""
    from app.config import get_settings
    from app.core.providers.fake_adapter import FakeAdapter
    from app.workers import tasks
    systems: list[str] = []
    original = FakeAdapter.call

    async def call(self: Any, model: str, system_prompt: str, messages: list, tools: Any = None, **kw: Any):
        systems.append(system_prompt)
        return await original(self, model, system_prompt, messages, tools, **kw)
    settings = get_settings()
    monkeypatch.setattr(settings, "FAKE_LLM_ENABLED", True)
    monkeypatch.setattr(settings, "FAKE_LLM_LATENCY_MS", 0)
    monkeypatch.setattr(settings, "OTEL_EXPORTER_OTLP_ENDPOINT", "")
    monkeypatch.setattr(FakeAdapter, "call", call)

    async def publish(*_a: Any) -> None:
        return None
    monkeypatch.setattr(tasks.infra, "_publish", publish)
    monkeypatch.setattr(tasks.store_run_memory_task, "delay", lambda *_a: None)
    monkeypatch.setattr(tasks.export_run_trace_task, "delay", lambda *_a: None)
    return systems


async def _role(w: World, org: str, who: int, role: str) -> None:
    from app.models.org_member import OrgMember
    async with w.factory() as db:
        await db.execute(update(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[who].id)
                         .values(role=role))
        await db.commit()


async def _prompt(w: World, who: int, content: str = "Be brief about {{topic}}.", *, share: bool = False,
                  required: bool = True, name: str | None = None) -> str:
    import uuid
    w.as_user(who)
    r = await w.client.post("/api/v1/prompt-templates", json={
        "name": name or f"p-{uuid.uuid4().hex[:6]}", "content": content, "share_with_org": share,
        "variables": [{"name": "topic", "required": required}] if "{{topic}}" in content else []})
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


async def _agent(w: World, owner: int, org: str | None = None) -> str:
    from app.models.agent import Agent
    aid = await w.agent(owner, org)
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(
            model_preference="loadtest-fake", system_prompt="OLD INLINE PROMPT"))
        await db.commit()
    return aid


async def _link(w: World, who: int, aid: str, pid: str, values: dict | None = None, pinned: int | None = None):
    w.as_user(who)
    return await w.client.put(f"/api/v1/agents/{aid}", json={
        "prompt_template_id": pid, "prompt_template_values": {"topic": "cats"} if values is None else values,
        "prompt_version_pinned": pinned})


async def _set(w: World, aid: str, **values: Any) -> None:
    """Bypass the API: a link from before these checks (or one that went stale)."""
    from app.models.agent import Agent
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(**values))
        await db.commit()


async def _run(w: World, aid: str, owner: int) -> Any:
    from app.models.run import Run
    from app.workers import tasks
    async with w.factory() as db:
        run = Run(agent_id=aid, user_id=w.users[owner].id, task="go")
        db.add(run)
        await db.commit()
    await tasks.agent_run._execute_inner(run.id, object())
    async with w.factory() as db:
        return (await db.execute(select(Run).where(Run.id == run.id))).scalar_one()


async def _notes(w: World, event: str) -> list[Any]:
    from app.models.notification import Notification
    async with w.factory() as db:
        return list((await db.execute(select(Notification).where(Notification.event == event)
                                      .order_by(Notification.created_at))).scalars().all())


# ── Linking ──────────────────────────────────────────────────


async def test_an_organizations_agent_cant_link_a_personal_prompt(w):
    org = await w.org(0, [1])
    aid = await _agent(w, 0, org)
    personal = await _prompt(w, 0)
    r = await _link(w, 0, aid, personal)
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "PROMPT_OUT_OF_SCOPE")
    shared = await _prompt(w, 0, share=True)
    assert (await _link(w, 0, aid, shared)).status_code == 200


async def test_a_personal_agent_links_its_owners_prompt_or_one_of_their_organization(w):
    org = await w.org(0, [1])
    assert org
    aid = await _agent(w, 1)
    assert (await _link(w, 1, aid, await _prompt(w, 1))).status_code == 200
    assert (await _link(w, 1, aid, await _prompt(w, 0, share=True))).status_code == 200
    # someone else's personal prompt: not even seen
    r = await _link(w, 1, aid, await _prompt(w, 0))
    assert (r.status_code, r.json()["detail"]["code"]) == (404, "PROMPT_NOT_FOUND")


async def test_a_viewers_personal_agent_cant_link_the_organizations_prompt(w):
    org = await w.org(0, [1])
    await _role(w, org, 1, "viewer")
    aid = await _agent(w, 1)
    r = await _link(w, 1, aid, await _prompt(w, 0, share=True))
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "PROMPT_OUT_OF_SCOPE")


async def test_a_link_must_fill_in_the_required_variables(w):
    aid = await _agent(w, 0)
    pid = await _prompt(w, 0)
    r = await _link(w, 0, aid, pid, values={})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "PROMPT_VARIABLES_INVALID"
    assert r.json()["detail"]["variable"] == "topic"
    r = await _link(w, 0, aid, pid, values={"nope": "x"})
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "PROMPT_VARIABLES_INVALID")
    assert (await _link(w, 0, aid, pid)).status_code == 200
    # emptying a required value later is refused too
    r = await w.client.put(f"/api/v1/agents/{aid}", json={"prompt_template_values": {}})
    assert r.status_code == 422
    # … while saving something else isn't held up by the link
    assert (await w.client.put(f"/api/v1/agents/{aid}", json={"name": "renamed"})).status_code == 200


async def test_a_pinned_version_must_exist_and_be_released(w):
    aid = await _agent(w, 0)
    pid = await _prompt(w, 0)
    r = await _link(w, 0, aid, pid, pinned=9)
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "PROMPT_VERSION_NOT_RELEASED")
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions",
                            json={"content": "Draft about {{topic}}.", "variables": [{"name": "topic"}],
                                  "release": False})
    assert r.status_code == 201 and r.json()["data"]["status"] == "draft"
    r = await _link(w, 0, aid, pid, pinned=2)
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "PROMPT_VERSION_NOT_RELEASED")
    assert (await _link(w, 0, aid, pid, pinned=1)).status_code == 200


# ── Runs ─────────────────────────────────────────────────────


async def test_a_run_uses_the_rendered_prompt_and_records_its_version(w, llm):
    aid = await _agent(w, 0)
    pid = await _prompt(w, 0, name="Brief writer")
    assert (await _link(w, 0, aid, pid)).status_code == 200
    run = await _run(w, aid, 0)
    assert run.status == "success", run.error_message
    assert "Be brief about cats." in llm[0] and "OLD INLINE PROMPT" not in llm[0]
    assert (run.prompt_template_id, run.prompt_version) == (pid, 1)
    w.as_user(0)
    d = (await w.client.get(f"/api/v1/runs/{run.id}")).json()["data"]
    assert (d["prompt_template_id"], d["prompt_version"], d["prompt_name"]) == (pid, 1, "Brief writer")


async def test_an_agent_without_a_prompt_runs_its_own_and_records_none(w, llm):
    aid = await _agent(w, 0)
    run = await _run(w, aid, 0)
    assert run.status == "success"
    assert "OLD INLINE PROMPT" in llm[0]
    assert run.prompt_template_id is None and run.prompt_version is None


async def test_who_left_the_organization_stops_running_its_prompt_never_the_old_one(w, llm):
    org = await w.org(0, [1])
    aid = await _agent(w, 1)
    pid = await _prompt(w, 0, share=True)
    assert (await _link(w, 1, aid, pid)).status_code == 200
    assert (await _run(w, aid, 1)).status == "success"
    w.as_user(1)
    assert (await w.client.post("/api/v1/orgs/leave")).status_code == 200
    llm.clear()
    run = await _run(w, aid, 1)
    assert run.status == "error"
    assert run.error_message.startswith("PROMPT_UNAVAILABLE:")
    assert "isn't available to this agent" in run.error_message
    assert llm == []  # no model call at all — not the inline prompt either
    assert run.credits_used == 0
    notes = await _notes(w, "prompt_unavailable")
    assert [n.user_id for n in notes] == [w.users[1].id]
    # a second failing run the same day: no second notification
    await _run(w, aid, 1)
    assert len(await _notes(w, "prompt_unavailable")) == 1
    assert org


async def test_an_organizations_agent_with_a_stale_personal_link_stops(w, llm):
    org = await w.org(0, [1])
    aid = await _agent(w, 0, org)
    personal = await _prompt(w, 0)
    await _set(w, aid, prompt_template_id=personal, prompt_template_values={"topic": "x"})
    run = await _run(w, aid, 0)
    assert run.status == "error" and "PROMPT_UNAVAILABLE" in run.error_message
    assert llm == []


@pytest.mark.parametrize("stale, reason", [
    ({"prompt_version_pinned": 7}, "isn't released"),
    ({"prompt_template_values": {}}, "Missing required variable"),
])
async def test_a_run_stops_when_its_link_went_stale(w, llm, stale, reason):
    aid = await _agent(w, 0)
    pid = await _prompt(w, 0)
    assert (await _link(w, 0, aid, pid)).status_code == 200
    await _set(w, aid, **stale)
    run = await _run(w, aid, 0)
    assert run.status == "error" and reason in run.error_message, run.error_message
    assert llm == []


async def test_a_turned_off_prompt_stops_its_agents(w, llm):
    aid = await _agent(w, 0)
    pid = await _prompt(w, 0)
    assert (await _link(w, 0, aid, pid)).status_code == 200
    assert (await w.client.patch(f"/api/v1/prompt-templates/{pid}", json={"is_active": False})).status_code == 200
    run = await _run(w, aid, 0)
    assert run.status == "error" and "turned off" in run.error_message
    assert llm == []


async def test_an_eval_draft_prompt_replaces_the_linked_one(w):
    from app.models.agent import Agent
    from app.workers import eval_runner
    aid = await _agent(w, 0)
    pid = await _prompt(w, 0)
    assert (await _link(w, 0, aid, pid)).status_code == 200
    async with w.factory() as db:
        agent = (await db.execute(select(Agent).where(Agent.id == aid))).scalar_one()
        eval_runner.apply_draft(db, agent, {"model_preference": "x"})
        assert agent.prompt_template_id == pid  # no draft instructions: the prompt stays
        agent2 = (await db.execute(select(Agent).where(Agent.id == aid))).scalar_one()
        eval_runner.apply_draft(db, agent2, {"system_prompt": "Draft instructions"})
        assert agent2.prompt_template_id is None and agent2.system_prompt == "Draft instructions"
    async with w.factory() as db:  # nothing written
        assert (await db.execute(select(Agent.prompt_template_id).where(Agent.id == aid))).scalar_one() == pid


# ── Versions: draft, release, roll back ──────────────────────


async def test_a_draft_changes_nothing_until_released_and_an_earlier_version_can_be_released_again(w, llm):
    aid = await _agent(w, 0)
    pid = await _prompt(w, 0)
    assert (await _link(w, 0, aid, pid)).status_code == 200
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={
        "content": "Be thorough about {{topic}}.", "variables": [{"name": "topic", "required": True}],
        "release": False})
    assert r.json()["data"]["version"] == 2
    run = await _run(w, aid, 0)
    assert run.prompt_version == 1 and "Be brief about cats." in llm[-1]
    # the detail and render still show the live version
    d = (await w.client.get(f"/api/v1/prompt-templates/{pid}")).json()["data"]
    assert (d["current_version"], d["current"]["version"]) == (1, 1)
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/render", json={"values": {"topic": "x"}})
    assert r.json()["data"]["version"] == 1
    versions = (await w.client.get(f"/api/v1/prompt-templates/{pid}/versions")).json()["data"]
    assert [(v["version"], v["status"]) for v in versions] == [(2, "draft"), (1, "released")]

    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/2/release")
    assert r.status_code == 200, r.text
    assert (r.json()["data"]["version"], r.json()["data"]["previous_version"]) == (2, 1)
    run = await _run(w, aid, 0)
    assert run.prompt_version == 2 and "Be thorough about cats." in llm[-1]

    # roll back: release v1 again
    assert (await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/1/release")).status_code == 200
    run = await _run(w, aid, 0)
    assert run.prompt_version == 1 and "Be brief about cats." in llm[-1]
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/1/release")
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "ALREADY_LIVE")


async def test_a_pinned_agent_keeps_its_version_through_releases(w, llm):
    aid = await _agent(w, 0)
    pid = await _prompt(w, 0)
    assert (await _link(w, 0, aid, pid, pinned=1)).status_code == 200
    await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={
        "content": "New {{topic}}.", "variables": [{"name": "topic"}]})
    run = await _run(w, aid, 0)
    assert run.prompt_version == 1 and "Be brief about cats." in llm[-1]


async def test_new_versions_number_after_the_newest_even_when_an_older_one_is_live(w):
    pid = await _prompt(w, 0)
    for text in ("v2 {{topic}}", "v3 {{topic}}"):
        r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions",
                                json={"content": text, "variables": [{"name": "topic"}], "release": True})
        assert r.status_code == 201
    assert (await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/1/release")).status_code == 200
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions",
                            json={"content": "v4 {{topic}}", "variables": [{"name": "topic"}]})
    assert r.json()["data"]["version"] == 4


async def test_same_text_and_variables_is_refused_with_the_version_to_release(w):
    pid = await _prompt(w, 0)
    body = {"content": "Be brief about {{topic}}.", "variables": [{"name": "topic", "required": True}], "release": True}
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json=body)
    assert (r.status_code, r.json()["detail"]["code"], r.json()["detail"]["version"]) == (409, "DUPLICATE_CONTENT", 1)
    # a change to the variables alone is a new version
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={
        **body, "variables": [{"name": "topic", "required": False, "default": "dogs"}]})
    assert r.status_code == 201 and r.json()["data"]["version"] == 2
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json=body)
    assert r.status_code == 409 and "release v1 instead" in r.json()["detail"]["message"]


async def test_drafts_are_capped(w):
    pid = await _prompt(w, 0)
    for i in range(3):
        r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions",
                                json={"content": f"d{i}", "release": False})
        assert r.status_code == 201
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={"content": "d9", "release": False})
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "TOO_MANY_DRAFTS")


async def test_only_who_manages_the_prompt_releases_and_followers_managers_hear_of_it(w):
    org = await w.org(0, [1, 2])
    await _role(w, org, 2, "admin")
    pid = await _prompt(w, 0, share=True)
    follower = await _agent(w, 1)
    assert (await _link(w, 1, follower, pid)).status_code == 200
    pinned = await _agent(w, 1)
    assert (await _link(w, 1, pinned, pid, pinned=1)).status_code == 200
    # the organization's agent: managed by its owner (0) and the admin who releases (2)
    org_agent = await _agent(w, 0, org)
    assert (await _link(w, 0, org_agent, pid)).status_code == 200
    w.as_user(0)
    await w.client.post(f"/api/v1/prompt-templates/{pid}/versions",
                        json={"content": "v2 {{topic}}", "variables": [{"name": "topic"}], "release": False})
    w.as_user(1)  # a member uses it, doesn't release it
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/2/release")
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "ORG_ADMIN_REQUIRED")
    w.as_user(2)  # an admin
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/2/release")
    assert r.status_code == 200 and r.json()["data"]["agents_told"] == 2
    notes = await _notes(w, "prompt_released")
    # who follows the live version hears of it — not a pinned agent, not who released it
    assert sorted((n.user_id, n.agent_id) for n in notes) == sorted(
        [(w.users[1].id, follower), (w.users[0].id, org_agent)])
    from app.models.audit_log import AuditLog
    async with w.factory() as db:
        audits = (await db.execute(select(AuditLog.details).where(
            AuditLog.action == "prompt.released", AuditLog.user_id == w.users[2].id))).scalars().all()
    assert any(f"template_id={pid} from=v1 to=v2" in a for a in audits)


# ── Deleting a prompt in use ─────────────────────────────────


async def test_deleting_a_prompt_in_use_is_refused_or_detaches_its_agents_with_its_text(w, llm):
    org = await w.org(0, [1])
    pid = await _prompt(w, 0, share=True)
    mine = await _agent(w, 0)
    theirs = await _agent(w, 1)
    assert (await _link(w, 0, mine, pid, values={"topic": "mine"})).status_code == 200
    assert (await _link(w, 1, theirs, pid, values={"topic": "theirs"})).status_code == 200
    w.as_user(0)
    r = await w.client.delete(f"/api/v1/prompt-templates/{pid}")
    assert (r.status_code, r.json()["detail"]["code"], r.json()["detail"]["agents"]) == (409, "PROMPT_IN_USE", 2)
    assert (await w.client.delete(f"/api/v1/prompt-templates/{pid}?detach=true")).status_code == 204
    from app.models.agent import Agent
    from app.models.agent_version import AgentVersion
    async with w.factory() as db:
        rows = {a.id: a for a in (await db.execute(select(Agent).where(Agent.id.in_([mine, theirs])))).scalars()}
        kept = (await db.execute(select(AgentVersion).where(AgentVersion.agent_id == theirs)
                                 .order_by(AgentVersion.version.desc()).limit(1))).scalar_one()
    assert rows[mine].system_prompt == "Be brief about mine." and rows[mine].prompt_template_id is None
    assert rows[theirs].system_prompt == "Be brief about theirs." and rows[theirs].prompt_template_values is None
    # what it was — linked to the prompt — is in its History
    assert (kept.system_prompt, kept.settings["prompt_template_id"]) == ("OLD INLINE PROMPT", pid)
    # the other agent's manager is told; the one who deleted it isn't
    assert [n.user_id for n in await _notes(w, "prompt_detached")] == [w.users[1].id]
    run = await _run(w, theirs, 1)
    assert run.status == "success" and "Be brief about theirs." in llm[-1]
    assert org


async def test_a_prompt_nobody_uses_is_simply_deleted(w):
    pid = await _prompt(w, 0)
    assert (await w.client.delete(f"/api/v1/prompt-templates/{pid}")).status_code == 204


# ── Restoring an agent version ───────────────────────────────


async def test_restoring_an_agent_version_drops_a_link_it_can_no_longer_use(w):
    org = await w.org(0, [1])
    aid = await _agent(w, 1)
    pid = await _prompt(w, 0, share=True)
    assert (await _link(w, 1, aid, pid)).status_code == 200
    assert (await w.client.put(f"/api/v1/agents/{aid}", json={
        "prompt_template_id": None, "prompt_template_values": None, "system_prompt": "own"})).status_code == 200
    w.as_user(1)
    assert (await w.client.post("/api/v1/orgs/leave")).status_code == 200
    versions = (await w.client.get(f"/api/v1/agents/{aid}/versions")).json()["data"]
    linked_version = max(v["version"] for v in versions)
    r = await w.client.post(f"/api/v1/agents/{aid}/versions/{linked_version}/restore")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["prompt_template_id"] is None
    assert any("Prompt Library" in m for m in r.json()["left_out"])
    assert org


async def test_managers_of_many_matches_managers_of(w):
    from app.core.agent_access import managers_of, managers_of_many
    from app.models.agent import Agent
    from app.models.agent_assignment import AgentAssignment
    org = await w.org(0, [1, 2])
    await _role(w, org, 1, "viewer")
    shared = await _agent(w, 0, org)
    plain = await _agent(w, 2, org)
    personal = await _agent(w, 2)
    async with w.factory() as db:
        for who in (2, 1):  # a member with manage counts; a viewer with manage doesn't
            db.add(AgentAssignment(org_id=org, agent_id=shared, user_id=w.users[who].id, level="manage"))
        await db.commit()
        agents = list((await db.execute(select(Agent).where(Agent.id.in_([shared, plain, personal])))).scalars())
        many = await managers_of_many(db, agents)
        for a in agents:
            assert sorted(many[a.id]) == sorted(await managers_of(db, a)), a.id
    assert w.users[2].id in many[shared] and w.users[1].id not in many[shared]
    assert sorted(many[plain]) == sorted([w.users[0].id, w.users[2].id])  # the owner, and its maker (shared at manage)
    assert many[personal] == [w.users[2].id]


async def test_a_release_that_would_stop_following_agents_is_refused_unless_forced(w, llm):
    aid = await _agent(w, 0)
    pid = await _prompt(w, 0)
    assert (await _link(w, 0, aid, pid)).status_code == 200
    pinned = await _agent(w, 0)
    assert (await _link(w, 0, pinned, pid, pinned=1)).status_code == 200
    breaking = {"content": "About {{topic}} in a {{tone}} tone.", "release": True,
                "variables": [{"name": "topic", "required": True}, {"name": "tone", "required": True}]}
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json=breaking)
    d = r.json()["detail"]
    assert (r.status_code, d["code"], d["agents"], d["variable"]) == (409, "RELEASE_WOULD_STOP_AGENTS", 1, "tone")
    # as a draft it's fine, and releasing that draft is refused the same way
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={**breaking, "release": False})
    assert r.status_code == 201
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/2/release")
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "RELEASE_WOULD_STOP_AGENTS")
    assert (await _run(w, aid, 0)).prompt_version == 1  # nothing changed
    # a default keeps them running
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={
        **breaking, "variables": [{"name": "topic", "required": True}, {"name": "tone", "default": "friendly"}]})
    assert r.status_code == 201 and r.json()["data"]["version"] == 3
    run = await _run(w, aid, 0)
    assert run.prompt_version == 3 and "About cats in a friendly tone." in llm[-1]
    # forced: released, and the follower stops with the reason
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/2/release?force=true")
    assert r.status_code == 200
    run = await _run(w, aid, 0)
    assert run.status == "error" and "Missing required variable: tone" in run.error_message



# ── PL3: drafts by default, discarding, no keys in prompts ───


async def test_a_new_version_is_a_draft_by_default(w):
    pid = await _prompt(w, 0)
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={"content": "Draft {{topic}}",
                                                                               "variables": [{"name": "topic"}]})
    assert (r.status_code, r.json()["data"]["status"]) == (201, "draft")
    d = (await w.client.get(f"/api/v1/prompt-templates/{pid}")).json()["data"]
    assert d["current_version"] == 1


async def test_a_discarded_draft_disappears_and_its_number_is_not_reused(w):
    pid = await _prompt(w, 0)
    await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={"content": "d2"})
    r = await w.client.delete(f"/api/v1/prompt-templates/{pid}/versions/2")
    assert r.status_code == 204
    versions = (await w.client.get(f"/api/v1/prompt-templates/{pid}/versions")).json()["data"]
    assert [v["version"] for v in versions] == [1]
    assert (await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/2/release")).status_code == 404
    assert (await w.client.delete(f"/api/v1/prompt-templates/{pid}/versions/2")).status_code == 404
    # the same text again is a new draft, v3 — not a reuse of 2
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={"content": "d2"})
    assert (r.status_code, r.json()["data"]["version"]) == (201, 3)
    # a released version (or the live one) can't be discarded
    r = await w.client.delete(f"/api/v1/prompt-templates/{pid}/versions/1")
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "VERSION_RELEASED")
    assert (await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/3/release")).status_code == 200
    assert (await w.client.delete(f"/api/v1/prompt-templates/{pid}/versions/3")).status_code == 409
    # v1: released once, no longer live — kept too (agents may be pinned to it)
    r = await w.client.delete(f"/api/v1/prompt-templates/{pid}/versions/1")
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "VERSION_RELEASED")


async def test_only_who_manages_a_prompt_discards_its_drafts(w):
    org = await w.org(0, [1])
    pid = await _prompt(w, 0, share=True)
    await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={"content": "d2"})
    w.as_user(1)
    assert (await w.client.delete(f"/api/v1/prompt-templates/{pid}/versions/2")).status_code == 403
    assert org


@pytest.mark.parametrize("secret", [
    "sk-proj-AbCdEfGhIjKlMnOpQrStUvWxYz012345",
    "AKIAABCDEFGHIJKLMNOP",
    "ghp_" + "a1" * 18,
    "-----BEGIN RSA PRIVATE KEY-----",
])
async def test_a_key_pasted_into_a_prompt_is_refused(w, secret):
    w.as_user(0)
    r = await w.client.post("/api/v1/prompt-templates", json={"name": "k", "content": f"Use {secret} to call it"})
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "SECRET_IN_PROMPT")
    pid = await _prompt(w, 0)
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={
        "content": "Call it with {{key}}", "variables": [{"name": "key", "default": secret}]})
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "SECRET_IN_PROMPT")


# ── PL4b: test a version before releasing it ─────────────────


async def _suite(w: World, aid: str, owner: int, cases: int = 2) -> str:
    from app.models.eval import EvalSuite
    async with w.factory() as db:
        suite = EvalSuite(agent_id=aid, user_id=w.users[owner].id, name="s",
                          cases=[{"id": f"c{i}", "input": f"q{i}", "checks": [{"type": "contains", "value": "x"}]}
                                 for i in range(cases)])
        db.add(suite)
        await db.commit()
        return suite.id


@pytest.fixture()
def started(monkeypatch):
    """start_eval without Redis, plans or workers: records what it was asked."""
    from app.api.v1 import eval_harness
    from app.models.eval import EvalRun
    calls: list[dict] = []

    async def fake_start(db, suite, user, **kw):
        if suite.name == "refused":
            from fastapi import HTTPException
            raise HTTPException(402, {"code": "INSUFFICIENT_CREDITS", "message": "Not enough credits"})
        run = EvalRun(suite_id=suite.id, agent_id=suite.agent_id, user_id=user.id, status="running",
                      total_cases=len(suite.cases), draft=kw.get("draft"))
        db.add(run)
        await db.commit()
        calls.append({"agent_id": suite.agent_id, "draft": kw.get("draft")})
        return run
    monkeypatch.setattr(eval_harness, "start_eval", fake_start)
    return calls


async def test_testing_a_draft_runs_each_followers_tests_with_its_own_values(w, started):
    org = await w.org(0, [1])
    pid = await _prompt(w, 0, share=True)
    mine = await _agent(w, 0, org)
    pinned = await _agent(w, 0, org)
    no_tests = await _agent(w, 0, org)
    theirs = await _agent(w, 1)
    for who, aid, values, pin in ((0, mine, {"topic": "owls"}, None), (0, pinned, {"topic": "x"}, 1),
                                  (0, no_tests, {"topic": "y"}, None), (1, theirs, {"topic": "z"}, None)):
        assert (await _link(w, who, aid, pid, values=values, pinned=pin)).status_code == 200
    await _suite(w, mine, 0)
    await _suite(w, pinned, 0)
    await _suite(w, theirs, 1)
    w.as_user(0)
    await w.client.post(f"/api/v1/prompt-templates/{pid}/versions",
                        json={"content": "Be thorough about {{topic}}.", "variables": [{"name": "topic", "required": True}]})
    r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/2/test")
    assert r.status_code == 200, r.text
    by = {x["agent_id"]: x for x in r.json()["data"]}
    assert pinned not in by  # pinned: a release doesn't change it
    assert (by[mine]["status"], by[no_tests]["status"], by[theirs]["status"]) == ("started", "no_tests", "not_yours")
    assert started == [{"agent_id": mine, "draft": {"system_prompt": "Be thorough about owls.",
                                                    "prompt": {"template_id": pid, "version": 2}}}]
    d = (await w.client.get(f"/api/v1/prompt-templates/{pid}/versions/2/tests")).json()["data"]
    assert [(x["agent_id"], x["result"]["status"], x["result"]["total"]) for x in d] == [(mine, "running", 2)]
    assert (await w.client.get(f"/api/v1/prompt-templates/{pid}/versions/1/tests")).json()["data"] == []


async def test_a_version_a_follower_cant_render_is_reported_not_run(w, started):
    pid = await _prompt(w, 0)
    aid = await _agent(w, 0)
    assert (await _link(w, 0, aid, pid)).status_code == 200
    await _suite(w, aid, 0)
    await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={
        "content": "{{topic}} {{tone}}", "variables": [{"name": "topic"}, {"name": "tone", "required": True}]})
    d = (await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/2/test")).json()["data"]
    assert (d[0]["status"], "tone" in d[0]["message"]) == ("would_stop", True)
    assert started == []


async def test_a_refused_eval_is_reported_per_agent(w, started):
    from app.models.eval import EvalSuite
    pid = await _prompt(w, 0)
    aid = await _agent(w, 0)
    assert (await _link(w, 0, aid, pid)).status_code == 200
    sid = await _suite(w, aid, 0)
    async with w.factory() as db:
        await db.execute(update(EvalSuite).where(EvalSuite.id == sid).values(name="refused"))
        await db.commit()
    await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={"content": "v2 {{topic}}", "variables": [{"name": "topic"}]})
    d = (await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/2/test")).json()["data"]
    assert (d[0]["status"], d[0]["message"]) == ("error", "Not enough credits")


async def test_only_who_manages_the_prompt_tests_a_version(w, started):
    org = await w.org(0, [1])
    pid = await _prompt(w, 0, share=True)
    w.as_user(1)
    assert (await w.client.post(f"/api/v1/prompt-templates/{pid}/versions/1/test")).status_code == 403
    assert org


async def test_an_eval_of_a_draft_uses_it_instead_of_the_linked_prompt(w, llm):
    """The engine side: an eval case run carrying the version's text runs that text."""
    from app.models.eval import EvalCaseResult, EvalRun
    from app.models.run import Run
    from app.workers import tasks
    pid = await _prompt(w, 0)
    aid = await _agent(w, 0)
    assert (await _link(w, 0, aid, pid)).status_code == 200
    sid = await _suite(w, aid, 0, cases=1)
    async with w.factory() as db:
        er = EvalRun(suite_id=sid, agent_id=aid, user_id=w.users[0].id, status="running", total_cases=1,
                     draft={"system_prompt": "DRAFT TEXT about cats.", "prompt": {"template_id": pid, "version": 2}})
        db.add(er)
        await db.flush()
        run = Run(agent_id=aid, user_id=w.users[0].id, task="q0", origin="eval")
        db.add(run)
        await db.flush()
        db.add(EvalCaseResult(eval_run_id=er.id, case_index=0, run_id=run.id, input="q0", status="running"))
        await db.commit()
    await tasks.agent_run._execute_inner(run.id, object())
    assert "DRAFT TEXT about cats." in llm[-1] and "Be brief" not in llm[-1]
