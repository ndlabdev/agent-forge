"""Prompt Library PL1 (docs/PROMPT_LIBRARY_PLAN.md §7.4, §8.2, §8.7): the list
says whose a prompt is, how many agents use it and its recent runs; a prompt's
usage names only the agents you may use; categories and icons come from fixed
lists. On real Postgres; skipped unless TEST_PG_URL is set."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import update

from tests.test_prompt_release_pg import _agent, _link, _prompt, _role, llm, quiet  # noqa: F401 — fixtures
from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def no_redis_limits(monkeypatch):
    """Rate limits called inside endpoints need Redis."""
    from app.api.v1 import agents

    async def nothing(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(agents, "check_rate_limit", nothing)


async def _runs(w: World, aid: str, owner: int, pid: str, version: int, n: int, status: str = "success") -> None:
    from app.models.run import Run
    async with w.factory() as db:
        for _ in range(n):
            db.add(Run(agent_id=aid, user_id=w.users[owner].id, task="t", status=status,
                       prompt_template_id=pid, prompt_version=version))
        await db.commit()


async def _list(w: World, who: int, **query: Any) -> dict[str, dict]:
    w.as_user(who)
    r = await w.client.get("/api/v1/prompt-templates", params=query)
    assert r.status_code == 200, r.text
    return {p["id"]: p for p in r.json()["data"]}


async def test_the_list_says_whose_how_used_and_what_it_takes(w):
    org = await w.org(0, [1])
    from app.models.organization import Organization
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(name="Acme Inc"))
        await db.commit()
    mine = await _prompt(w, 0, name="Mine")
    shared = await _prompt(w, 0, share=True, name="Shared")
    a1, a2 = await _agent(w, 0), await _agent(w, 1)
    assert (await _link(w, 0, a1, mine)).status_code == 200
    assert (await _link(w, 1, a2, shared)).status_code == 200
    await _runs(w, a2, 1, shared, 1, 3)
    w.as_user(0)
    await w.client.post(f"/api/v1/prompt-templates/{mine}/versions",
                        json={"content": "draft {{topic}}", "variables": [{"name": "topic"}], "release": False})
    listed = await _list(w, 0)
    assert (listed[mine]["org_name"], listed[mine]["drafts"], listed[mine]["used_by"],
            listed[mine]["runs_30d"], listed[mine]["live_variables"]) == (None, 1, 1, 0, ["topic"])
    assert (listed[shared]["org_name"], listed[shared]["used_by"], listed[shared]["runs_30d"]) == ("Acme Inc", 1, 3)
    assert set(await _list(w, 0, scope="mine")) == {mine}
    assert set(await _list(w, 0, scope="org")) == {shared}
    assert list(await _list(w, 0, sort="used"))[0] == shared
    assert list(await _list(w, 0, sort="name")) == [mine, shared]


async def test_usage_names_only_the_agents_you_may_use(w):
    org = await w.org(0, [1, 2])
    pid = await _prompt(w, 0, share=True)
    a0 = await _agent(w, 0, org)
    a1 = await _agent(w, 1)  # member 1's personal agent
    a2 = await _agent(w, 2)  # member 2's
    for who, aid in ((0, a0), (1, a1), (2, a2)):
        assert (await _link(w, who, aid, pid)).status_code == 200
    w.as_user(0)
    await w.client.post(f"/api/v1/prompt-templates/{pid}/versions",
                        json={"content": "v2 {{topic}}", "variables": [{"name": "topic"}]})
    await _runs(w, a1, 1, pid, 1, 2)
    await _runs(w, a1, 1, pid, 2, 1, status="error")
    await _runs(w, a2, 2, pid, 2, 4)
    w.as_user(1)
    d = (await w.client.get(f"/api/v1/prompt-templates/{pid}/usage")).json()["data"]
    names = {a["id"]: a for a in d["agents"]}
    assert a1 in names and a2 not in names  # someone else's personal agent: only counted
    assert d["others"] == len({a0, a1, a2}) - len(names)
    assert (names[a1]["runs_30d"], names[a1]["errors_30d"], names[a1]["can_manage"]) == (3, 1, True)
    assert {(v["version"], v["runs"], v["errors"]) for v in d["by_version"]} == {(1, 2, 0), (2, 5, 1)}
    assert sum(x["runs"] for x in d["daily"]) == 7
    # a prompt you don't see
    mine = await _prompt(w, 2)
    w.as_user(1)
    assert (await w.client.get(f"/api/v1/prompt-templates/{mine}/usage")).status_code == 404
    assert org


@pytest.mark.parametrize("field, value", [
    ("category", "general"), ("category", "Marketing"),
    ("icon", "mdi-account"), ("icon", "i-lucide-<b>"), ("icon", "https://evil.example/x.svg"),
])
async def test_category_and_icon_come_from_fixed_lists(w, field, value):
    w.as_user(0)
    r = await w.client.post("/api/v1/prompt-templates", json={"name": "x", "content": "Hi", field: value})
    assert r.status_code == 422
    pid = await _prompt(w, 0)
    assert (await w.client.patch(f"/api/v1/prompt-templates/{pid}", json={field: value})).status_code == 422


async def test_a_new_prompt_is_other_with_a_document_icon_unless_chosen(w):
    w.as_user(0)
    d = (await w.client.post("/api/v1/prompt-templates", json={"name": "y", "content": "Hi"})).json()["data"]
    assert (d["category"], d["icon"]) == ("other", "i-lucide-file-text")
    d = (await w.client.post("/api/v1/prompt-templates", json={
        "name": "z", "content": "Hi", "category": "support", "icon": "i-lucide-life-buoy"})).json()["data"]
    assert (d["category"], d["icon"]) == ("support", "i-lucide-life-buoy")


async def test_a_new_draft_moves_the_prompt_up_the_list(w):
    a = await _prompt(w, 0, name="A")
    b = await _prompt(w, 0, name="B")
    assert list(await _list(w, 0))[0] == b
    await w.client.post(f"/api/v1/prompt-templates/{a}/versions", json={"content": "draft", "release": False})
    assert list(await _list(w, 0))[0] == a
    assert _role  # imported for other tests' fixtures


async def test_a_deleted_agent_no_longer_counts_as_using_it(w):
    from app.models.agent import Agent
    pid = await _prompt(w, 0)
    aid = await _agent(w, 0)
    assert (await _link(w, 0, aid, pid)).status_code == 200
    assert (await _list(w, 0))[pid]["used_by"] == 1
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(is_active=False))
        await db.commit()
    assert (await _list(w, 0))[pid]["used_by"] == 0
    w.as_user(0)
    d = (await w.client.get(f"/api/v1/prompt-templates/{pid}/usage")).json()["data"]
    assert (d["agents"], d["others"]) == ([], 0)


# ── PL2: one place for an agent's instructions ───────────────


async def test_detach_gives_the_agent_the_rendered_text_and_keeps_history(w):
    from app.models.agent import Agent
    from app.models.agent_version import AgentVersion
    from sqlalchemy import select
    aid = await _agent(w, 0)
    pid = await _prompt(w, 0)
    assert (await _link(w, 0, aid, pid, values={"topic": "owls"})).status_code == 200
    r = await w.client.post(f"/api/v1/agents/{aid}/prompt/detach")
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert (d["system_prompt"], d["prompt_template_id"], d["prompt_template_values"]) == ("Be brief about owls.", None, None)
    async with w.factory() as db:
        last = (await db.execute(select(AgentVersion).where(AgentVersion.agent_id == aid)
                                 .order_by(AgentVersion.version.desc()).limit(1))).scalar_one()
        assert last.settings["prompt_template_id"] == pid  # what it was is in its History
        assert (await db.get(Agent, aid)).prompt_template_id is None
    r = await w.client.post(f"/api/v1/agents/{aid}/prompt/detach")
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "NO_PROMPT_LINKED")


async def test_only_who_manages_the_agent_detaches_it(w):
    org = await w.org(0, [1])
    aid = await _agent(w, 0, org)
    pid = await _prompt(w, 0, share=True)
    assert (await _link(w, 0, aid, pid)).status_code == 200
    from app.models.agent_assignment import AgentAssignment
    async with w.factory() as db:
        db.add(AgentAssignment(org_id=org, agent_id=aid, user_id=w.users[1].id, level="use"))
        await db.commit()
    w.as_user(1)
    assert (await w.client.post(f"/api/v1/agents/{aid}/prompt/detach")).status_code == 403
    w.as_user(2)  # not in it at all
    assert (await w.client.post(f"/api/v1/agents/{aid}/prompt/detach")).status_code == 404


async def test_save_to_library_makes_a_prompt_from_the_agent_and_links_it(w, llm):
    from tests.test_prompt_release_pg import _run
    aid = await _agent(w, 0)
    w.as_user(0)
    r = await w.client.post(f"/api/v1/agents/{aid}/prompt/save-to-library", json={"name": "Pirate voice"})
    assert r.status_code == 201, r.text
    pid = r.json()["data"]["prompt_template_id"]
    listed = await _list(w, 0)
    assert (listed[pid]["name"], listed[pid]["org_id"], listed[pid]["used_by"]) == ("Pirate voice", None, 1)
    from app.models.agent_version import AgentVersion
    from sqlalchemy import select
    async with w.factory() as db:  # what it was — its own instructions — is in its History
        kept = (await db.execute(select(AgentVersion).where(AgentVersion.agent_id == aid)
                                 .order_by(AgentVersion.version.desc()).limit(1))).scalar_one()
    assert (kept.system_prompt, kept.settings["prompt_template_id"]) == ("OLD INLINE PROMPT", None)
    run = await _run(w, aid, 0)
    assert run.status == "success" and (run.prompt_template_id, run.prompt_version) == (pid, 1)
    assert "OLD INLINE PROMPT" in llm[-1]  # the same text, now from the Library
    r = await w.client.post(f"/api/v1/agents/{aid}/prompt/save-to-library", json={"name": "Again"})
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "PROMPT_ALREADY_LINKED")
    other = await _agent(w, 0)
    r = await w.client.post(f"/api/v1/agents/{other}/prompt/save-to-library", json={"name": "Pirate voice"})
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "PROMPT_NAME_EXISTS")


async def test_an_organizations_agent_saves_to_the_organizations_library_by_its_owner_or_admin(w):
    org = await w.org(0, [1])
    aid = await _agent(w, 1, org)  # made by a member, who manages it
    w.as_user(1)
    r = await w.client.post(f"/api/v1/agents/{aid}/prompt/save-to-library", json={"name": "Team voice"})
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "ORG_ADMIN_REQUIRED")
    w.as_user(0)
    r = await w.client.post(f"/api/v1/agents/{aid}/prompt/save-to-library", json={"name": "Team voice"})
    assert r.status_code == 201
    pid = r.json()["data"]["prompt_template_id"]
    assert (await _list(w, 0))[pid]["org_id"] == org


async def test_a_shared_personal_agent_is_saved_to_the_library_by_its_owner_only(w):
    from app.models.agent_assignment import AgentAssignment
    org = await w.org(0, [1])
    aid = await _agent(w, 0)
    async with w.factory() as db:
        db.add(AgentAssignment(org_id=org, agent_id=aid, user_id=w.users[1].id, level="manage"))
        await db.commit()
    w.as_user(1)
    # A personal agent can't be shared (sharing is an organization's): nobody
    # else reaches it. (The owner check in the endpoint is a second guard.)
    r = await w.client.post(f"/api/v1/agents/{aid}/prompt/save-to-library", json={"name": "Not mine"})
    assert r.status_code == 404


# ── PL4a: typed variables ────────────────────────────────────


@pytest.mark.parametrize("variable", [
    {"name": "tone", "type": "choice", "options": ["a"]},
    {"name": "tone", "type": "choice", "options": ["a", "a"]},
    {"name": "tone", "type": "choice", "options": ["a", "b"], "default": "c"},
])
async def test_a_choice_needs_two_different_options_and_a_default_among_them(w, variable):
    w.as_user(0)
    r = await w.client.post("/api/v1/prompt-templates", json={"name": "c", "content": "{{tone}}", "variables": [variable]})
    assert r.status_code == 422


async def test_an_agent_can_only_pick_one_of_a_choices_options(w):
    aid = await _agent(w, 0)
    w.as_user(0)
    r = await w.client.post("/api/v1/prompt-templates", json={
        "name": "Toned", "content": "Write in a {{tone}} tone. {{brief}}",
        "variables": [{"name": "tone", "type": "choice", "options": ["friendly", "formal"], "default": "friendly"},
                      {"name": "brief", "type": "long_text", "example": "Two paragraphs about us"}]})
    assert r.status_code == 201, r.text
    pid = r.json()["data"]["id"]
    v = r.json()["data"]["current"]["variables"]
    assert (v[0]["type"], v[0]["options"], v[1]["type"], v[1]["example"]) == ("choice", ["friendly", "formal"], "long_text", "Two paragraphs about us")
    r = await _link(w, 0, aid, pid, values={"tone": "rude"})
    assert (r.status_code, r.json()["detail"]["code"], r.json()["detail"]["variable"]) == (422, "PROMPT_VARIABLES_INVALID", "tone")
    assert (await _link(w, 0, aid, pid, values={"tone": "formal"})).status_code == 200


async def test_options_are_dropped_from_a_variable_that_isnt_a_choice(w):
    w.as_user(0)
    r = await w.client.post("/api/v1/prompt-templates", json={
        "name": "o", "content": "{{x}}", "variables": [{"name": "x", "type": "text", "options": ["a", "b"]}]})
    assert r.json()["data"]["current"]["variables"][0]["options"] is None


async def test_the_list_no_longer_has_the_old_marketplace_fields(w):
    pid = await _prompt(w, 0)
    item = (await _list(w, 0))[pid]
    assert not {"slug", "is_public", "clone_count", "use_count", "published_at"} & set(item)
