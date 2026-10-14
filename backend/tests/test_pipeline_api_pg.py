"""Agents with steps through the API, on real Postgres: creating and editing
the steps, what a step may name, and what the agent and its run report.
Skipped unless TEST_PG_URL is set (see test_kb_hybrid_pg)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from fastapi import Request
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PG_URL = os.environ.get("TEST_PG_URL")
pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(scope="module")
def migrated():
    backend = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend,
                   env={**os.environ, "DATABASE_URL": PG_URL}, check=True, capture_output=True)
    yield


def _step(number: int, agent_id: str, template: str = "{{input}}") -> dict:
    return {"step_number": number, "step_type": "agent", "agent_id": agent_id, "task_template": template}


class Api:
    def __init__(self, client: AsyncClient, factory: async_sessionmaker, users: list[Any], current: dict) -> None:
        self.client, self.factory, self.users, self.current = client, factory, users, current

    def as_user(self, index: int) -> None:
        self.current["user"] = self.users[index]

    async def agent(self, name: str, **body: Any) -> dict:
        r = await self.client.post("/api/v1/agents", json={"name": name, "system_prompt": "s", **body})
        assert r.status_code == 201, r.text
        return r.json()["data"]

    async def multi(self, name: str, steps: list[dict]) -> Any:
        return await self.client.post("/api/v1/agents", json={"name": name, "pipeline": steps})


@pytest.fixture(autouse=True)
def _no_restore_limit(monkeypatch):
    from app.api.v1 import agent_versions

    async def no_limit(*args, **kwargs):  # the limiter needs Redis
        return None
    monkeypatch.setattr(agent_versions, "check_rate_limit", no_limit)


@pytest_asyncio.fixture()
async def api(migrated):
    from app import create_app
    from app.api.deps import get_current_user, get_current_user_or_api_key
    from app.core.database import get_db, get_read_db
    from app.models.user import User

    engine = create_async_engine(PG_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        users = [User(email=f"{uuid.uuid4().hex[:10]}@papi.test", name=f"u{i}", tier="pro", credits=100,
                      is_active=True, is_verified=True) for i in range(2)]
        db.add_all(users)
        await db.commit()
    current = {"user": users[0]}

    async def _get_db():
        async with factory() as db:
            yield db

    app = create_app()
    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_read_db] = _get_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]
    app.dependency_overrides[get_current_user_or_api_key] = lambda: current["user"]
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield Api(client, factory, users, current)
    finally:
        async with factory() as db:
            await db.execute(delete(User).where(User.id.in_([u.id for u in users])))
            await db.commit()
        await engine.dispose()


async def test_create_an_agent_with_steps(api):
    writer = await api.agent("Writer")
    reviewer = await api.agent("Reviewer")
    r = await api.multi("Launch note", [
        _step(1, writer["id"], "write {{input}}"),
        {"step_number": 2, "step_type": "parallel",
         "branches": [{"agent_id": reviewer["id"], "task_template": "tone"},
                      {"agent_id": reviewer["id"], "task_template": "clarity"}]},
        {"step_number": 3, "step_type": "approval", "approval": {"message_template": "ok?", "on_reject_step": 1}},
        _step(4, writer["id"], "final {{step_2.result}}"),
    ])
    assert r.status_code == 201, r.text
    agent = r.json()["data"]
    assert [s["step_type"] for s in agent["pipeline"]] == ["agent", "parallel", "approval", "agent"]
    # Steps come back with the names of their agents, here and in the list.
    assert agent["pipeline"][0]["agent_name"] == "Writer"
    assert [b["agent_name"] for b in agent["pipeline"][1]["branches"]] == ["Reviewer", "Reviewer"]
    listed = (await api.client.get("/api/v1/agents")).json()["data"]
    by_name = {a["name"]: a for a in listed}
    assert by_name["Launch note"]["pipeline"][3]["agent_name"] == "Writer"
    assert by_name["Writer"]["pipeline"] is None
    assert (await api.client.get(f"/api/v1/agents/{agent['id']}")).json()["data"]["pipeline"][0]["agent_name"] == "Writer"


async def test_steps_are_saved_with_ids_and_what_could_not_run_is_refused(api):
    writer = await api.agent("Writer")
    r = await api.multi("Flow", [_step(1, writer["id"]), _step(2, writer["id"], "more on {{step_1.result}} / {{previous}}")])
    assert r.status_code == 201, r.text
    first, second = r.json()["data"]["pipeline"]
    assert (first["step_number"], second["step_number"]) == (1, 2) and first["id"] != second["id"]
    assert second["task_template"] == "more on {{step:" + first["id"] + ".result}} / {{previous}}"

    # Saved again in the other order, with the ids it was given: the reference would now point down.
    r = await api.client.put(f"/api/v1/agents/{r.json()['data']['id']}", json={"pipeline": [second, first]})
    assert r.status_code == 422 and "runs later" in r.text

    step = _step(1, writer["id"])
    for steps, says in (
        ([{**step, "id": "aaaa1111"}, {**_step(2, writer["id"]), "id": "aaaa1111"}], "own id"),
        ([{**step, "task_template": "{{previous}}"}], "first step"),
        ([step, {**_step(2, writer["id"]), "task_template": "{{step_7.result}}"}], "step 7, which doesn't exist"),
        ([step, {**_step(2, writer["id"]), "task_template": "{{step:zzzz9999.result}}"}], "no longer exists"),
        ([{"step_type": "approval"}, step], "nothing to approve"),
        ([step, {"step_type": "approval", "approval": {"on_reject_step": 2}}], "step above it"),
        ([step, {**_step(2, writer["id"]), "when": {"source": "step_1.result", "operator": "is"}}], "something to compare"),
        ([step, {**_step(2, writer["id"]), "when": {"source": "input", "operator": "is", "value": "x"}}], "must look at a step above"),
        ([step, {**_step(2, writer["id"]), "task_template": "{{step_1.2.result}}"}], "no such agent"),
        ([step, {"step_type": "condition", "condition": {}}], "condition steps were replaced"),
    ):
        r = await api.multi("Bad", steps)
        assert r.status_code == 422 and says in r.text, (says, r.text[:300])


async def test_names_of_someone_elses_agents_are_not_shown(api):
    """Steps saved before a step could only name its owner's agents (converted
    workflows) may name another account's agent."""
    from app.models.agent import Agent
    from app.models.run import Run
    mine = await api.agent("Mine")
    api.as_user(1)
    theirs = await api.agent("Their secret project")
    api.as_user(0)
    multi = (await api.multi("Flow", [_step(1, mine["id"]), _step(2, mine["id"])])).json()["data"]
    steps = [_step(1, mine["id"]), _step(2, theirs["id"])]
    async with api.factory() as db:
        await db.execute(update(Agent).where(Agent.id == multi["id"]).values(pipeline=steps))
        run = Run(agent_id=multi["id"], user_id=api.users[0].id, task="x", status="error", mode="pipeline",
                  pipeline={"steps": steps, "current_step": 1, "total_steps": 2, "credits": 0, "cost": 0.0})
        db.add(run)
        await db.commit()
    shown = (await api.client.get(f"/api/v1/agents/{multi['id']}")).json()["data"]["pipeline"]
    assert [s["agent_name"] for s in shown] == ["Mine", "Unknown agent"]
    listed = next(a for a in (await api.client.get("/api/v1/agents")).json()["data"] if a["id"] == multi["id"])
    assert [s["agent_name"] for s in listed["pipeline"]] == ["Mine", "Unknown agent"]
    view = (await api.client.get(f"/api/v1/runs/{run.id}")).json()["data"]["pipeline_view"]
    assert [s["agent_name"] for s in view["steps"]] == ["Mine", "Unknown agent"]


async def test_an_agent_needs_a_prompt_or_steps(api):
    r = await api.client.post("/api/v1/agents", json={"name": "Nothing"})
    assert r.status_code == 422


@pytest.mark.parametrize("case", ["someone else's", "deleted", "multi-step", "unknown"])
async def test_a_step_may_only_name_your_own_single_step_agent(api, case):
    mine = await api.agent("Mine")
    if case == "someone else's":
        api.as_user(1)
        target = (await api.agent("Theirs"))["id"]
        api.as_user(0)
    elif case == "deleted":
        target = (await api.agent("Gone"))["id"]
        assert (await api.client.delete(f"/api/v1/agents/{target}")).status_code == 204
    elif case == "multi-step":
        target = (await api.multi("Inner", [_step(1, mine["id"])])).json()["data"]["id"]
    else:
        target = str(uuid.uuid4())
    r = await api.multi("Outer", [_step(1, mine["id"]), _step(2, target)])
    assert r.status_code == 400 and r.json()["detail"]["code"] == "INVALID_STEP_AGENT"
    r = await api.multi("Outer", [{"step_number": 1, "step_type": "parallel", "branches": [
        {"agent_id": mine["id"], "task_template": "a"}, {"agent_id": target, "task_template": "b"}]}])
    assert r.status_code == 400


async def test_steps_can_be_replaced_but_the_kind_of_agent_is_fixed(api):
    writer = await api.agent("Writer")
    reviewer = await api.agent("Reviewer")
    multi = (await api.multi("Flow", [_step(1, writer["id"])])).json()["data"]

    r = await api.client.put(f"/api/v1/agents/{multi['id']}",
                             json={"pipeline": [_step(1, writer["id"]), _step(2, reviewer["id"], "{{step_1.result}}")]})
    assert r.status_code == 200, r.text
    assert [s["agent_name"] for s in r.json()["data"]["pipeline"]] == ["Writer", "Reviewer"]
    # Other fields still update without touching the steps.
    r = await api.client.put(f"/api/v1/agents/{multi['id']}", json={"name": "Flow 2"})
    assert r.status_code == 200 and len(r.json()["data"]["pipeline"]) == 2

    r = await api.client.put(f"/api/v1/agents/{writer['id']}", json={"pipeline": [_step(1, reviewer["id"])]})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "AGENT_KIND_FIXED"
    r = await api.client.put(f"/api/v1/agents/{multi['id']}", json={"pipeline": None})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "AGENT_KIND_FIXED"
    # A step can't name the agent itself.
    r = await api.client.put(f"/api/v1/agents/{multi['id']}", json={"pipeline": [_step(1, multi["id"])]})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "INVALID_STEP_AGENT"


async def test_export_and_import_carry_the_step_agents(api, monkeypatch):
    from fastapi import HTTPException
    from app.api.v1 import agents as agents_api
    from app.models.agent import Agent

    async def known_tools_only(tools: list[str], user_id: str | None = None) -> None:  # the real one needs Redis
        if "no_such_tool" in tools:
            raise HTTPException(status_code=422, detail={"code": "INVALID_TOOLS", "message": "Unknown tool"})

    monkeypatch.setattr(agents_api, "_validate_tools", known_tools_only)

    async def no_limit(*_a: Any, **_kw: Any) -> None:  # needs Redis
        return None

    monkeypatch.setattr(agents_api, "check_rate_limit", no_limit)
    writer = await api.agent("Writer", system_prompt="write well", description="drafts")
    reviewer = await api.agent("Reviewer", system_prompt="review hard")
    multi = (await api.multi("Flow", [_step(1, writer["id"]), {"step_number": 2, "step_type": "parallel", "branches": [
        {"agent_id": reviewer["id"], "task_template": "a"}, {"agent_id": writer["id"], "task_template": "b"}]}])).json()["data"]

    exported = (await api.client.get(f"/api/v1/agents/{multi['id']}/export")).json()["data"]
    assert {a["name"]: a["system_prompt"] for a in exported["step_agents"].values()} == {
        "Writer": "write well", "Reviewer": "review hard"}
    # Nothing in the file names an agent of the account it came from.
    text = json.dumps(exported)
    assert writer["id"] not in text and reviewer["id"] not in text and multi["id"] not in text
    assert exported["pipeline"][0]["agent_id"] in exported["step_agents"]

    # Someone else imports it: their own copies, and steps that name those copies.
    api.as_user(1)
    r = await api.client.post("/api/v1/agents/import", json=exported)
    assert r.status_code == 201, r.text
    imported = r.json()["data"]
    refs = [imported["pipeline"][0]["agent_id"], *(b["agent_id"] for b in imported["pipeline"][1]["branches"])]
    assert refs[0] == refs[2] and len(set(refs)) == 2 and not {writer["id"], reviewer["id"]} & set(refs)
    assert imported["pipeline"][0]["agent_name"] == "Writer" and imported["is_public"] is False
    async with api.factory() as db:
        owners = (await db.execute(select(Agent.user_id).where(Agent.id.in_([imported["id"], *refs])))).scalars().all()
    assert set(owners) == {api.users[1].id}

    # A file whose steps name an agent it doesn't carry is refused, and nothing is created.
    async with api.factory() as db:
        before = (await db.execute(select(func.count()).select_from(Agent).where(Agent.user_id == api.users[1].id))).scalar()
    for broken in ({**exported, "step_agents": {}}, {**exported, "pipeline": [_step(1, writer["id"])]},
                   {**exported, "step_agents": {k: {**v, "tools": ["no_such_tool"]} for k, v in exported["step_agents"].items()}}):
        r = await api.client.post("/api/v1/agents/import", json=broken)
        assert r.status_code in (400, 422), r.text
    async with api.factory() as db:
        after = (await db.execute(select(func.count()).select_from(Agent).where(Agent.user_id == api.users[1].id))).scalar()
    assert after == before

    # An export is refused while a step names an agent that is gone.
    api.as_user(0)
    async with api.factory() as db:
        await db.execute(update(Agent).where(Agent.id == reviewer["id"]).values(is_active=False))
        await db.commit()
    r = await api.client.get(f"/api/v1/agents/{multi['id']}/export")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "STEP_AGENT_UNAVAILABLE"
    assert (await api.client.get(f"/api/v1/agents/{writer['id']}/export")).status_code == 200


async def test_run_detail_shows_the_steps_and_the_runs_they_made(api):
    from app.models.run import Run
    writer = await api.agent("Writer")
    multi = (await api.multi("Flow", [_step(1, writer["id"], "write {{input}}"), _step(2, writer["id"])])).json()["data"]
    steps = [{k: v for k, v in s.items() if k != "agent_name"} for s in multi["pipeline"]]
    async with api.factory() as db:
        run = Run(agent_id=multi["id"], user_id=api.users[0].id, task="x", status="running", mode="pipeline",
                  pipeline={"steps": steps, "current_step": 2, "total_steps": 2, "credits": 1, "cost": 0.01})
        db.add(run)
        await db.flush()
        db.add(Run(agent_id=writer["id"], user_id=api.users[0].id, task="write x", status="success", result="draft",
                   credits_used=1, total_cost=0.01, parent_run_id=run.id, root_run_id=run.id, depth=1,
                   pipeline_step=1, steps=[{"step": 1, "output": "a long model transcript"}]))
        # A run that was a workflow run: its steps' runs never recorded their step.
        old = Run(agent_id=multi["id"], user_id=api.users[0].id, task="x", status="success", mode="pipeline",
                  pipeline={"steps": steps, "current_step": 2, "total_steps": 2, "credits": 1, "cost": 0.01})
        db.add(old)
        await db.flush()
        db.add(Run(agent_id=writer["id"], user_id=api.users[0].id, task="write x", status="success", result="old draft",
                   parent_run_id=old.id, root_run_id=old.id, depth=1))
        plain = Run(agent_id=writer["id"], user_id=api.users[0].id, task="hi", status="success", result="hello")
        db.add(plain)
        await db.commit()

    detail = (await api.client.get(f"/api/v1/runs/{run.id}")).json()["data"]
    view = detail["pipeline_view"]
    assert (view["current_step"], view["total_steps"], view["credits"]) == (2, 2, 1)
    assert [s["agent_name"] for s in view["steps"]] == ["Writer", "Writer"]
    [child] = detail["child_runs"]
    assert (child["step"], child["status"], child["result"], child["agent_name"]) == (1, "success", "draft", "Writer")
    assert "steps" not in child  # the step run's own transcript stays on its page
    assert detail["is_tree_node"] is True  # the step run's page links back through the run tree
    [old_child] = (await api.client.get(f"/api/v1/runs/{old.id}")).json()["data"]["child_runs"]
    assert (old_child["step"], old_child["result"]) == (None, "old draft")
    # An ordinary run reports none of this — and neither does the list.
    plain_detail = (await api.client.get(f"/api/v1/runs/{plain.id}")).json()["data"]
    assert plain_detail["pipeline_view"] is None and plain_detail["child_runs"] is None
    # Someone else can't read it.
    api.as_user(1)
    assert (await api.client.get(f"/api/v1/runs/{run.id}")).status_code == 404


async def test_public_agent_with_steps_is_cloned_with_its_step_agents(api, monkeypatch):
    from app.api.v1 import marketplace
    from app.models.agent import Agent

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None

    monkeypatch.setattr(marketplace, "check_rate_limit", no_limit)  # needs Redis
    writer = await api.agent("Writer", system_prompt="write well")
    multi = (await api.multi("Flow", [_step(1, writer["id"]), _step(2, writer["id"], "again {{step_1.result}}")])).json()["data"]
    api.as_user(1)
    assert (await api.client.post(f"/api/v1/marketplace/{multi['id']}/clone")).status_code == 404  # private
    api.as_user(0)
    assert (await api.client.put(f"/api/v1/agents/{multi['id']}", json={"is_public": True})).status_code == 200

    api.as_user(1)
    listed = (await api.client.get(f"/api/v1/marketplace/{multi['id']}")).json()["data"]
    assert listed["step_count"] == 2 and "pipeline" not in listed and "system_prompt" not in listed
    r = await api.client.post(f"/api/v1/marketplace/{multi['id']}/clone")
    assert r.status_code == 201, r.text
    clone = r.json()["data"]
    refs = {s["agent_id"] for s in clone["pipeline"]}
    assert clone["name"] == "Flow (Clone)" and clone["is_public"] is False and len(refs) == 1 and writer["id"] not in refs
    async with api.factory() as db:
        copy = (await db.execute(select(Agent).where(Agent.id.in_(refs)))).scalar_one()
        source = (await db.execute(select(Agent).where(Agent.id == multi["id"]))).scalar_one()
    assert (copy.user_id, copy.system_prompt, copy.is_public, copy.pipeline) == (api.users[1].id, "write well", False, None)
    assert source.clone_count == 1
    # The clone is the cloner's own: its steps pass the same checks as any they save.
    r = await api.client.put(f"/api/v1/agents/{clone['id']}", json={"pipeline": clone["pipeline"][:1]})
    assert r.status_code == 200, r.text

    # While a step of the original needs fixing, it can't be cloned (and nothing half-made is left).
    async with api.factory() as db:
        await db.execute(update(Agent).where(Agent.id == writer["id"]).values(is_active=False))
        await db.commit()
        before = (await db.execute(select(func.count()).select_from(Agent).where(Agent.user_id == api.users[1].id))).scalar()
    r = await api.client.post(f"/api/v1/marketplace/{multi['id']}/clone")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "CLONE_UNAVAILABLE"
    async with api.factory() as db:
        assert (await db.execute(select(func.count()).select_from(Agent).where(Agent.user_id == api.users[1].id))).scalar() == before


async def test_run_detail_gives_a_preview_of_long_step_results(api):
    from app.models.run import Run
    writer = await api.agent("Writer")
    multi = (await api.multi("Flow", [_step(1, writer["id"])])).json()["data"]
    steps = [{k: v for k, v in s.items() if k != "agent_name"} for s in multi["pipeline"]]
    async with api.factory() as db:
        run = Run(agent_id=multi["id"], user_id=api.users[0].id, task="x", status="success", mode="pipeline",
                  pipeline={"steps": steps, "current_step": 1, "total_steps": 1, "credits": 1, "cost": 0.01})
        db.add(run)
        await db.flush()
        db.add(Run(agent_id=writer["id"], user_id=api.users[0].id, task="t", status="success", result="x" * 5000,
                   parent_run_id=run.id, root_run_id=run.id, depth=1, pipeline_step=1))
        await db.commit()
    [child] = (await api.client.get(f"/api/v1/runs/{run.id}")).json()["data"]["child_runs"]
    assert len(child["result"]) == 600


# ── What doesn't apply to an agent with steps ────────────────


@pytest.mark.parametrize("method, path, body", [
    ("get", "/examples", None),
    ("get", "/memories", None),
    ("get", "/knowledge-bases", None),
    ("put", "/knowledge-bases", {"kb_ids": []}),
    ("get", "/optimizations", None),
])
async def test_single_agent_features_refuse_an_agent_with_steps(api, method, path, body):
    writer = await api.agent("Writer")
    multi = (await api.multi("Flow", [_step(1, writer["id"])])).json()["data"]
    call = getattr(api.client, method)
    r = await (call(f"/api/v1/agents/{multi['id']}{path}", json=body) if body is not None
               else call(f"/api/v1/agents/{multi['id']}{path}"))
    assert r.status_code == 400 and r.json()["detail"]["code"] == "NOT_FOR_MULTI_STEP_AGENT", (path, r.status_code, r.text[:200])
    # …and still work for an ordinary agent (anything but that refusal).
    r = await (call(f"/api/v1/agents/{writer['id']}{path}", json=body) if body is not None
               else call(f"/api/v1/agents/{writer['id']}{path}"))
    assert "NOT_FOR_MULTI_STEP_AGENT" not in r.text, (path, r.text[:200])


async def test_versions_keep_and_restore_the_steps(api):
    from app.models.agent_version import AgentVersion
    writer = await api.agent("Writer")
    reviewer = await api.agent("Reviewer")
    multi = (await api.multi("Flow", [_step(1, writer["id"], "v1 {{input}}")])).json()["data"]
    base = f"/api/v1/agents/{multi['id']}"
    r = await api.client.put(base, json={"pipeline": [_step(1, writer["id"], "v2 {{input}}"), _step(2, reviewer["id"])]})
    assert r.status_code == 200 and r.json()["data"]["version"] == 2

    assert [v["version"] for v in (await api.client.get(f"{base}/versions")).json()["data"]] == [1]
    v1 = (await api.client.get(f"{base}/versions/1")).json()["data"]
    assert [s["task_template"] for s in v1["pipeline"]] == ["v1 {{input}}"]
    diff = (await api.client.get(f"{base}/versions/1/diff")).json()["data"]
    assert [d["field"] for d in diff] == ["pipeline"]

    restored = (await api.client.post(f"{base}/versions/1/restore")).json()["data"]
    assert restored["version"] == 3 and [s["task_template"] for s in restored["pipeline"]] == ["v1 {{input}}"]
    v2 = (await api.client.get(f"{base}/versions/2")).json()["data"]
    assert len(v2["pipeline"]) == 2  # what was there before the restore is kept too

    # A version whose steps name an agent that is gone can't come back…
    assert (await api.client.delete(f"/api/v1/agents/{reviewer['id']}")).status_code == 204
    r = await api.client.post(f"{base}/versions/2/restore")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "INVALID_STEP_AGENT"
    assert len((await api.client.get(base)).json()["data"]["pipeline"]) == 1

    # …and one from before steps were kept restores the rest, leaving the steps.
    async with api.factory() as db:
        db.add(AgentVersion(agent_id=multi["id"], version=90, name="Old name", description=None, system_prompt="x",
                            model_preference="auto", tools=[], max_steps=10, max_budget=0.5, is_public=False))
        await db.commit()
    assert (await api.client.get(f"{base}/versions/90/diff")).json()["data"][0]["field"] == "name"
    old = (await api.client.post(f"{base}/versions/90/restore")).json()["data"]
    assert old["name"] == "Old name" and [s["task_template"] for s in old["pipeline"]] == ["v1 {{input}}"]

    # A single-step agent's versions never give it steps.
    await api.client.put(f"/api/v1/agents/{writer['id']}", json={"system_prompt": "s2"})
    back = (await api.client.post(f"/api/v1/agents/{writer['id']}/versions/1/restore")).json()["data"]
    assert back["system_prompt"] == "s" and back["pipeline"] is None
    api.as_user(1)
    assert (await api.client.get(f"{base}/versions")).status_code == 404


async def test_eval_suites_of_an_agent_with_steps(api, monkeypatch):
    from app.api.v1 import eval_harness

    async def no_limit(*a, **k):  # the limiter needs Redis
        return None
    monkeypatch.setattr(eval_harness, "check_rate_limit", no_limit)
    writer = await api.agent("Writer")
    multi = (await api.multi("Flow", [_step(1, writer["id"])])).json()["data"]
    base = f"/api/v1/agents/{multi['id']}/eval-suites"
    case = {"input": "x", "assertions": [{"type": "contains", "value": "y"}]}

    r = await api.client.post(base, json={"name": "s", "cases": [case]})
    assert r.status_code == 201, r.text
    suite = r.json()["data"]
    assert [s["id"] for s in (await api.client.get(base)).json()["data"]] == [suite["id"]]

    # It is judged on its final answer: what reads one agent's own run doesn't apply.
    for bad in ({"input": "x", "assertions": [{"type": "cites_source", "value": "doc"}]},
                {"input": "x", "research": {"depth": "quick"}, "assertions": [{"type": "contains", "value": "y"}]}):
        for r in (await api.client.post(base, json={"name": "s2", "cases": [bad]}),
                  await api.client.patch(f"{base}/{suite['id']}", json={"cases": [bad]})):
            assert r.status_code == 400 and r.json()["detail"]["code"] == "EVAL_CASE_NOT_FOR_MULTI_STEP", r.text
    assert (await api.client.post(f"/api/v1/agents/{writer['id']}/eval-suites", json={
        "name": "s", "cases": [{"input": "x", "assertions": [{"type": "cites_source", "value": "doc"}]}]})).status_code == 201

    # An eval runs unattended: not while a step waits for approval.
    started: list[str] = []
    monkeypatch.setattr(eval_harness, "asyncio", type("A", (), {"to_thread": staticmethod(
        lambda fn, *a: _record(started, a))}))
    r = await api.client.post(f"{base}/{suite['id']}/run", json={})
    assert r.status_code == 201 and started == [r.json()["data"]["id"]], r.text
    gated = (await api.multi("Gated", [_step(1, writer["id"]), {
        "step_number": 2, "step_type": "approval", "approval": {"message_template": "ok?"}}, _step(3, writer["id"])])).json()["data"]
    gated_suite = (await api.client.post(f"/api/v1/agents/{gated['id']}/eval-suites", json={"name": "g", "cases": [case]})).json()["data"]
    r = await api.client.post(f"/api/v1/agents/{gated['id']}/eval-suites/{gated_suite['id']}/run", json={})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "EVAL_HAS_APPROVAL_STEP"
    assert len(started) == 1


async def _record(started: list[str], args: tuple) -> None:
    started.append(args[0])


async def test_agent_with_steps_has_no_prompt_model_or_tools_to_set(api):
    writer = await api.agent("Writer")
    multi = (await api.multi("Flow", [_step(1, writer["id"])])).json()["data"]
    for body in ({"system_prompt": "be nice"}, {"model_preference": "auto"}, {"tools": []},
                 {"approval_config": {"enabled": True, "tools": [], "timeout_seconds": 300}},
                 {"output_schema": {"type": "object", "properties": {}}}):
        r = await api.client.put(f"/api/v1/agents/{multi['id']}", json=body)
        assert r.status_code == 400 and r.json()["detail"]["code"] == "NOT_FOR_MULTI_STEP_AGENT", body
    assert (await api.client.put(f"/api/v1/agents/{multi['id']}", json={"description": "d"})).status_code == 200


async def test_agent_that_is_a_step_cannot_be_deleted(api):
    writer = await api.agent("Writer")
    reviewer = await api.agent("Reviewer")
    spare = await api.agent("Spare")
    multi = (await api.multi("Flow", [_step(1, writer["id"]), {"step_number": 2, "step_type": "parallel", "branches": [
        {"agent_id": reviewer["id"], "task_template": "a"}, {"agent_id": reviewer["id"], "task_template": "b"}]}])).json()["data"]
    for agent in (writer, reviewer):
        r = await api.client.delete(f"/api/v1/agents/{agent['id']}")
        assert r.status_code == 409 and r.json()["detail"]["code"] == "AGENT_IS_A_STEP" and "Flow" in r.json()["detail"]["message"]
    assert (await api.client.delete(f"/api/v1/agents/{spare['id']}")).status_code == 204
    # Once the agent with steps is gone, its steps' agents are free again.
    assert (await api.client.delete(f"/api/v1/agents/{multi['id']}")).status_code == 204
    assert (await api.client.delete(f"/api/v1/agents/{writer['id']}")).status_code == 204


async def test_agent_with_an_approval_step_cannot_be_a_collaborator(api):
    writer = await api.agent("Writer")
    lead = await api.agent("Lead")
    gated = (await api.multi("Gated", [_step(1, writer["id"]), {"step_number": 2, "step_type": "approval",
                                                               "approval": {"message_template": "ok?"}},
                                        _step(3, writer["id"])])).json()["data"]
    free = (await api.multi("Free", [_step(1, writer["id"])])).json()["data"]
    config = lambda ids: {"collaboration_config": {"enabled": True, "allowed_agent_ids": ids, "pattern": "sequential"}}  # noqa: E731
    r = await api.client.put(f"/api/v1/agents/{lead['id']}", json=config([gated["id"]]))
    assert r.status_code == 422 and r.json()["detail"]["code"] == "COLLAB_APPROVAL_UNSUPPORTED", r.text
    r = await api.client.put(f"/api/v1/agents/{lead['id']}", json=config([free["id"]]))
    assert r.status_code == 200, r.text


async def test_run_of_an_agent_with_steps_takes_text_only_and_needs_credits_for_its_steps(api, monkeypatch):
    from sqlalchemy import update
    from app.api.v1 import runs as runs_api
    from app.core.rate_limit import run_rate_limit
    from app.models.user import User
    from app.workers import tasks
    started: list[str] = []
    monkeypatch.setattr(tasks.run_agent_task, "delay", started.append)

    async def no_prewarm(*_a: Any, **_kw: Any) -> None:
        return None

    async def no_limit() -> None:
        return None

    monkeypatch.setattr(runs_api, "_prewarm_query_embedding", no_prewarm)
    api.client._transport.app.dependency_overrides[run_rate_limit] = no_limit
    writer = await api.agent("Writer")
    multi = (await api.multi("Flow", [_step(1, writer["id"]), {"step_number": 2, "step_type": "parallel", "branches": [
        {"agent_id": writer["id"], "task_template": "a"}, {"agent_id": writer["id"], "task_template": "b"}]}])).json()["data"]

    r = await api.client.post(f"/api/v1/agents/{multi['id']}/run", json={"task": "x", "mode": "research"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "NOT_FOR_MULTI_STEP_AGENT", r.text
    async with api.factory() as db:  # three agent runs ahead, two credits left
        await db.execute(update(User).where(User.id == api.users[0].id).values(credits=2))
        await db.commit()
    api.users[0].credits = 2
    r = await api.client.post(f"/api/v1/agents/{multi['id']}/run", json={"task": "x"})
    assert r.status_code == 402, r.text
    async with api.factory() as db:
        await db.execute(update(User).where(User.id == api.users[0].id).values(credits=3))
        await db.commit()
    api.users[0].credits = 3
    r = await api.client.post(f"/api/v1/agents/{multi['id']}/run", json={"task": "x"})
    assert r.status_code == 201 and started == [r.json()["data"]["id"]], r.text


# ── Steps that are easy to get right ─────────────────────────


async def test_an_agent_that_asks_before_using_its_tools_cannot_be_a_step(api):
    from app.models.agent import Agent
    writer = await api.agent("Writer")
    gated = await api.agent("Gated")
    async with api.factory() as db:
        await db.execute(update(Agent).where(Agent.id == gated["id"]).values(
            approval_config={"enabled": True, "tools": ["email_send"], "timeout_seconds": 300}))
        await db.commit()
    r = await api.multi("Flow", [_step(1, writer["id"]), _step(2, gated["id"])])
    assert r.status_code == 400 and r.json()["detail"]["code"] == "STEP_AGENT_NEEDS_APPROVAL"
    assert "Gated" in r.json()["detail"]["message"]

    # …and an agent that is a step can't start asking.
    assert (await api.multi("Flow", [_step(1, writer["id"])])).status_code == 201
    r = await api.client.put(f"/api/v1/agents/{writer['id']}", json={
        "approval_config": {"enabled": True, "tools": ["calculator"], "timeout_seconds": 300}})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "AGENT_IS_A_STEP" and "Flow" in r.json()["detail"]["message"]


async def test_asking_before_tools_is_on_only_while_there_is_a_tool_to_ask_about(api):
    from app.models.agent import Agent
    agent = await api.agent("Helper")
    put = lambda body: api.client.put(f"/api/v1/agents/{agent['id']}", json=body)  # noqa: E731

    # On, with no tool chosen: saved as off — it would ask about nothing.
    r = await put({"approval_config": {"enabled": True, "tools": [], "timeout_seconds": 600}})
    assert r.status_code == 200 and r.json()["data"]["approval_config"] == {"enabled": False, "tools": [], "timeout_seconds": 600}

    # A tool the agent doesn't have is not kept. (Tools are set in the database:
    # checking their names through the API needs Redis.)
    async def give(tools: list[str]) -> None:
        async with api.factory() as db:
            await db.execute(update(Agent).where(Agent.id == agent["id"]).values(tools=tools))
            await db.commit()

    await give(["calculator"])
    r = await put({"approval_config": {"enabled": True, "tools": ["calculator", "web_search"], "timeout_seconds": 600}})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["approval_config"] == {"enabled": True, "tools": ["calculator"], "timeout_seconds": 600}
    assert (await api.multi("Flow", [_step(1, agent["id"])])).json()["detail"]["code"] == "STEP_AGENT_NEEDS_APPROVAL"

    # With the tool gone from the agent, saving the setting again turns the asking off —
    # and the agent can be a step.
    await give([])
    r = await put({"approval_config": {"enabled": True, "tools": ["calculator"], "timeout_seconds": 600}})
    assert r.json()["data"]["approval_config"] == {"enabled": False, "tools": [], "timeout_seconds": 600}
    assert (await api.multi("Flow", [_step(1, agent["id"])])).status_code == 201


async def test_steps_carry_what_the_editor_needs_about_their_agents(api):
    sorter = await api.agent("Sorter", output_schema={"type": "object", "properties": {
        "category": {"type": "string"}, "urgent": {"type": "boolean"}}})
    writer = await api.agent("Writer")
    multi = (await api.multi("Flow", [_step(1, sorter["id"]), {
        **_step(2, writer["id"], "about {{step_1.output.category}}"),
        "name": "  Reply  ", "when": {"source": "{{step_1.output.urgent}}", "operator": "is", "value": "true"}}])).json()["data"]
    first, second = multi["pipeline"]
    assert (first["agent_name"], first["output_fields"]) == ("Sorter", ["category", "urgent"])
    assert (second["name"], second["output_fields"]) == ("Reply", [])
    assert second["when"] == {"source": f"step:{first['id']}.output.urgent", "operator": "is", "value": "true"}


async def test_the_estimate_of_steps_being_edited(api, monkeypatch):
    from app.core import run_cost
    from app.core import llm_router

    async def no_models(_db: Any) -> dict:
        return {}

    monkeypatch.setattr(llm_router, "get_models", no_models)
    monkeypatch.setattr(run_cost, "select_model", lambda tier, preference, task, db_models=None: preference)
    monkeypatch.setattr(run_cost, "get_provider", lambda model, db_models=None: "anthropic")
    monkeypatch.setattr(run_cost, "get_credit_cost", lambda model, db_models=None: 5 if model == "opus" else 2)
    plain = await api.agent("Plain")
    big = await api.agent("Big", model_preference="opus")
    steps = [
        _step(1, plain["id"]),
        {"step_type": "parallel", "branches": [{"agent_id": big["id"], "task_template": "a"},
                                               {"agent_id": plain["id"], "task_template": "b"}]},
        {"step_type": "approval"},
        {**_step(4, plain["id"]), "research": {"depth": "standard"}},
    ]
    r = await api.client.post("/api/v1/agents/steps/estimate", json={"pipeline": steps})
    assert r.status_code == 200, r.text
    from app.core import research as deep_research
    # 2 + (5 + 2) + nothing for the approval + a Deep Research step at its multiple.
    assert r.json()["data"]["credits"] == 2 + 7 + deep_research.credit_cost(2, "standard")
    assert deep_research.credit_cost(2, "standard") > 2

    # Someone else's agent can't be priced (or named) through it.
    api.as_user(1)
    r = await api.client.post("/api/v1/agents/steps/estimate", json={"pipeline": [_step(1, plain["id"])]})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "INVALID_STEP_AGENT"


async def test_a_rejection_can_say_what_should_change(api, monkeypatch):
    from app.api.v1 import approvals as approvals_api
    from app.models.approval_request import ApprovalRequest
    from app.models.run import Run
    monkeypatch.setattr(approvals_api.asyncio, "to_thread", _noop_thread)
    writer = await api.agent("Writer")
    multi = (await api.multi("Flow", [_step(1, writer["id"]), {"step_type": "approval"}])).json()["data"]
    ids = []
    async with api.factory() as db:
        run = Run(agent_id=multi["id"], user_id=api.users[0].id, task="x", status="waiting_approval", mode="pipeline")
        db.add(run)
        await db.flush()
        for _ in range(3):
            request = ApprovalRequest(run_id=run.id, user_id=api.users[0].id, agent_id=multi["id"], step=2,
                                      tool_name="pipeline_approval", tool_input={"message": "draft"}, timeout_seconds=3600)
            db.add(request)
            await db.flush()
            ids.append(request.id)
        await db.commit()

    async def decided(request_id: str) -> tuple[str, str | None]:
        async with api.factory() as db:
            row = (await db.execute(select(ApprovalRequest).where(ApprovalRequest.id == request_id))).scalar_one()
            return row.status, row.comment

    r = await api.client.post(f"/api/v1/approvals/{ids[0]}/decide", json={"action": "reject", "comment": "  Shorter, please.  "})
    assert r.status_code == 200, r.text
    assert await decided(ids[0]) == ("rejected", "Shorter, please.")
    # A note belongs to a rejection: approving with one keeps none.
    await api.client.post(f"/api/v1/approvals/{ids[1]}/decide", json={"action": "approve", "comment": "nice"})
    assert await decided(ids[1]) == ("approved", None)
    r = await api.client.post(f"/api/v1/approvals/{ids[2]}/decide", json={"action": "reject", "comment": "x" * 1001})
    assert r.status_code == 422 and (await decided(ids[2]))[0] == "pending"
    api.as_user(1)
    assert (await api.client.post(f"/api/v1/approvals/{ids[2]}/decide", json={"action": "reject"})).status_code == 404


async def _noop_thread(_fn: Any, *_args: Any) -> None:
    return None


# ── Version history ──────────────────────────────────────────


async def test_a_version_is_kept_only_when_something_changes(api):
    agent = await api.agent("Helper", description="d", max_budget=0.1)
    put = lambda body: api.client.put(f"/api/v1/agents/{agent['id']}", json=body)  # noqa: E731
    versions = lambda: api.client.get(f"/api/v1/agents/{agent['id']}/versions")  # noqa: E731

    # The form saved as it is: nothing to keep.
    r = await put({"name": "Helper", "description": "d", "system_prompt": "s", "max_budget": 0.1, "is_public": False})
    assert r.status_code == 200 and r.json()["data"]["version"] == 1
    assert (await versions()).json()["meta"]["total"] == 0

    r = await put({"system_prompt": "better"})
    assert r.json()["data"]["version"] == 2 and (await versions()).json()["meta"]["total"] == 1

    # Restoring what the agent already is makes no version either.
    await put({"system_prompt": "s"})
    r = await api.client.post(f"/api/v1/agents/{agent['id']}/versions/1/restore")
    assert r.status_code == 200 and r.json()["data"]["version"] == 3
    assert (await versions()).json()["meta"]["total"] == 2


async def test_restoring_a_version_never_publishes_the_agent(api):
    agent = await api.agent("Helper")
    put = lambda body: api.client.put(f"/api/v1/agents/{agent['id']}", json=body)  # noqa: E731
    await put({"is_public": True})                                  # v1 kept: private
    await put({"is_public": False, "system_prompt": "now private"})   # v2 kept: public
    r = await api.client.post(f"/api/v1/agents/{agent['id']}/versions/2/restore")
    data = r.json()["data"]
    assert r.status_code == 200 and data["system_prompt"] == "s" and data["is_public"] is False

    # …and never takes it out of the marketplace behind the owner's back.
    await put({"is_public": True})
    r = await api.client.post(f"/api/v1/agents/{agent['id']}/versions/1/restore")
    assert r.json()["data"]["is_public"] is True


async def test_restoring_the_steps_answers_with_their_agents_named(api):
    writer = await api.agent("Writer")
    multi = (await api.multi("Flow", [_step(1, writer["id"], "one {{input}}")])).json()["data"]
    step = {**multi["pipeline"][0], "task_template": "two {{input}}"}
    assert (await api.client.put(f"/api/v1/agents/{multi['id']}", json={"pipeline": [step]})).status_code == 200
    r = await api.client.post(f"/api/v1/agents/{multi['id']}/versions/1/restore")
    restored = r.json()["data"]["pipeline"][0]
    assert r.status_code == 200 and (restored["task_template"], restored["agent_name"]) == ("one {{input}}", "Writer")


async def test_a_version_keeps_the_answer_format_and_restores_it(api):
    from app.models.agent_version import AgentVersion
    schema = {"type": "object", "properties": {"category": {"type": "string"}}}
    agent = await api.agent("Sorter", output_schema=schema)
    put = lambda body: api.client.put(f"/api/v1/agents/{agent['id']}", json=body)  # noqa: E731
    restore = lambda n: api.client.post(f"/api/v1/agents/{agent['id']}/versions/{n}/restore")  # noqa: E731

    # Changing only the answer format is a change worth keeping.
    r = await put({"output_schema": None})
    assert r.json()["data"]["version"] == 2 and r.json()["data"]["output_schema"] is None
    listed = (await api.client.get(f"/api/v1/agents/{agent['id']}/versions")).json()
    assert listed["data"][0]["changed"] is None and listed["meta"]["current_changed"] == ["output_schema"]
    diff = (await api.client.get(f"/api/v1/agents/{agent['id']}/versions/1/diff")).json()["data"]
    assert diff == [{"field": "output_schema", "old": schema, "new": None}]

    r = await restore(1)
    assert r.status_code == 200 and r.json()["data"]["output_schema"] == schema and r.json()["left_out"] == []

    # A version from before these were kept says nothing about them: they stay as they are.
    async with api.factory() as db:
        await db.execute(update(AgentVersion).where(AgentVersion.agent_id == agent["id"], AgentVersion.version == 2)
                         .values(settings=None, system_prompt="older"))
        await db.commit()
    r = await restore(2)
    assert r.json()["data"]["system_prompt"] == "older" and r.json()["data"]["output_schema"] == schema


async def test_the_list_says_what_each_version_changed(api):
    agent = await api.agent("Helper")
    put = lambda body: api.client.put(f"/api/v1/agents/{agent['id']}", json=body)  # noqa: E731
    await put({"system_prompt": "two"})
    await put({"description": "d", "max_steps": 7})
    await put({"name": "Helper 2"})
    listed = (await api.client.get(f"/api/v1/agents/{agent['id']}/versions")).json()
    assert [(v["version"], v["changed"]) for v in listed["data"]] == [
        (3, ["description", "max_steps"]), (2, ["system_prompt"]), (1, None)]
    assert listed["meta"]["current_changed"] == ["name"]
    # The second page's first row is still compared with the one before it.
    page = (await api.client.get(f"/api/v1/agents/{agent['id']}/versions?limit=1")).json()
    assert page["data"][0]["changed"] == ["description", "max_steps"]
    page = (await api.client.get(f"/api/v1/agents/{agent['id']}/versions?limit=1&cursor={page['meta']['next_cursor']}")).json()
    assert (page["data"][0]["version"], page["data"][0]["changed"]) == (2, ["system_prompt"])
    assert page["meta"]["current_changed"] is None


async def test_only_the_newest_versions_of_an_agent_are_kept(api, monkeypatch):
    from app.core import agent_history
    monkeypatch.setattr(agent_history, "KEEP_VERSIONS", 3)
    agent = await api.agent("Helper")
    for n in range(6):
        assert (await api.client.put(f"/api/v1/agents/{agent['id']}", json={"system_prompt": f"p{n}"})).status_code == 200
    listed = (await api.client.get(f"/api/v1/agents/{agent['id']}/versions")).json()
    assert [v["version"] for v in listed["data"]] == [6, 5, 4] and listed["meta"]["total"] == 3
    assert (await api.client.post(f"/api/v1/agents/{agent['id']}/versions/1/restore")).status_code == 404


async def test_a_restore_leaves_out_what_no_longer_exists_and_says_so(api, monkeypatch):
    from app.api.v1 import agent_versions
    from app.models.agent import Agent

    async def tools_now(user_id=None):
        return {"calculator"}
    monkeypatch.setattr(agent_versions, "get_active_tool_names", tools_now)

    helper = await api.agent("Helper")
    other = await api.agent("Other")
    lead = await api.agent("Lead")
    put = lambda body: api.client.put(f"/api/v1/agents/{lead['id']}", json=body)  # noqa: E731
    r = await put({"collaboration_config": {"enabled": True, "allowed_agent_ids": [helper["id"], other["id"]]}})
    assert r.status_code == 200, r.text
    async with api.factory() as db:  # (tool names are checked through Redis when set by the API)
        await db.execute(update(Agent).where(Agent.id == lead["id"]).values(tools=["calculator", "old_tool"]))
        await db.commit()
    await put({"system_prompt": "later", "collaboration_config": {"enabled": False, "allowed_agent_ids": []}})  # keeps v2
    async with api.factory() as db:
        await db.execute(update(Agent).where(Agent.id == lead["id"]).values(tools=[]))
        await db.execute(update(Agent).where(Agent.id == other["id"]).values(is_active=False))
        await db.commit()

    r = await api.client.post(f"/api/v1/agents/{lead['id']}/versions/2/restore")
    data = r.json()["data"]
    assert r.status_code == 200, r.text
    assert data["tools"] == ["calculator"]
    assert data["collaboration_config"]["allowed_agent_ids"] == [helper["id"]] and data["collaboration_config"]["enabled"] is True
    assert r.json()["left_out"] == ["A tool no longer available: old_tool.",
                                    "1 agent it handed work to can no longer be used for that."]


async def test_starting_an_eval_is_limited_and_must_be_payable(api, monkeypatch):
    from app.api.v1 import eval_harness
    from app.models.eval import EvalRun
    from app.models.user import User
    calls: list[str] = []

    async def counting_limit(key, **kw):
        calls.append(key)
    monkeypatch.setattr(eval_harness, "check_rate_limit", counting_limit)
    started: list[str] = []
    monkeypatch.setattr(eval_harness, "asyncio", type("A", (), {"to_thread": staticmethod(
        lambda fn, *a: _record(started, a))}))
    agent = await api.agent("Helper", model_preference="gemini-3.5-flash-lite")
    base = f"/api/v1/agents/{agent['id']}/eval-suites"
    case = {"input": "x", "assertions": [{"type": "contains", "value": "y"}]}
    suites = [(await api.client.post(base, json={"name": f"s{i}", "cases": [case] * 3})).json()["data"] for i in range(3)]

    # Pro: two at once.
    for s in suites[:2]:
        assert (await api.client.post(f"{base}/{s['id']}/run", json={})).status_code == 201
    r = await api.client.post(f"{base}/{suites[2]['id']}/run", json={})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "EVAL_CONCURRENT_LIMIT"
    assert calls and all(k == f"rl:eval_start:{api.users[0].id}" for k in calls)

    # Not enough credits for the estimate: refused before anything is created.
    async with api.factory() as db:
        await db.execute(update(EvalRun).where(EvalRun.user_id == api.users[0].id).values(status="completed"))
        await db.execute(update(User).where(User.id == api.users[0].id).values(credits=1))
        await db.commit()
    api.users[0].credits = 1
    r = await api.client.post(f"{base}/{suites[2]['id']}/run", json={})
    assert r.status_code == 402 and r.json()["detail"]["code"] == "INSUFFICIENT_CREDITS", r.text
    assert len(started) == 2


async def test_a_regex_that_cannot_be_used_is_refused_when_the_suite_is_saved(api):
    agent = await api.agent("Helper")
    base = f"/api/v1/agents/{agent['id']}/eval-suites"
    bad = {"input": "x", "assertions": [{"type": "regex", "value": "(unclosed"}]}
    assert (await api.client.post(base, json={"name": "s", "cases": [bad]})).status_code == 422


async def test_a_regex_that_backtracks_without_end_fails_in_time():
    import time
    from app.core.eval_scoring import REGEX_TIMEOUT_SECONDS, evaluate_deterministic
    started = time.monotonic()
    passed, detail = evaluate_deterministic("regex", r"(x+x+)+y", "x" * 5000)
    assert not passed and "longer than" in detail
    assert time.monotonic() - started < REGEX_TIMEOUT_SECONDS + 1
    assert evaluate_deterministic("regex", r"order #\d+", "your order #123 shipped") == (True, "")


async def test_a_case_has_at_most_five_model_judged_checks_and_the_estimate_counts_them(api):
    agent = await api.agent("Helper", model_preference="gemini-3.5-flash-lite")
    base = f"/api/v1/agents/{agent['id']}/eval-suites"
    judged = {"type": "judge", "criteria": "ok?"}
    too_many = {"input": "x", "assertions": [judged] * 6}
    assert (await api.client.post(base, json={"name": "s", "cases": [too_many]})).status_code == 422
    fine = {"input": "x", "assertions": [judged] * 5 + [{"type": "contains_text", "value": "x"}]}
    suite = (await api.client.post(base, json={"name": "s", "cases": [fine] * 3})).json()["data"]
    est = (await api.client.get(f"{base}/{suite['id']}/estimate")).json()["data"]
    assert est["judge_credits"] == 2  # 15 judged checks → 2 credits at most
    assert est["estimated_credits"] == est["credit_per_case"] * 3 + 2


async def test_cases_keep_their_ids_and_editing_them_moves_the_revision(api):
    agent = await api.agent("Helper")
    base = f"/api/v1/agents/{agent['id']}/eval-suites"
    a = {"input": "a", "assertions": [{"type": "contains", "value": "a"}]}
    suite = (await api.client.post(base, json={"name": "s", "cases": [a, {**a, "input": "b"}]})).json()["data"]
    ids = [c["id"] for c in suite["cases"]]
    assert all(ids) and len(set(ids)) == 2 and suite["revision"] == 1
    # Renaming changes nothing about the cases; inserting one in front keeps the others' ids.
    assert (await api.client.patch(f"{base}/{suite['id']}", json={"name": "renamed"})).json()["data"]["revision"] == 1
    cases = [{**a, "input": "new"}, *suite["cases"]]
    edited = (await api.client.patch(f"{base}/{suite['id']}", json={"cases": cases})).json()["data"]
    assert edited["revision"] == 2 and [c["id"] for c in edited["cases"]][1:] == ids
    dup = [{**a, "id": "same0001"}, {**a, "id": "same0001"}]
    assert (await api.client.patch(f"{base}/{suite['id']}", json={"cases": dup})).status_code == 422


async def test_regressions_match_cases_by_id_and_the_baseline_is_another_version(api, monkeypatch):
    from app.api.v1 import eval_harness
    from app.models.eval import EvalCaseResult, EvalRun

    async def no_limit(*a, **k):
        return None
    monkeypatch.setattr(eval_harness, "check_rate_limit", no_limit)
    started: list[str] = []
    monkeypatch.setattr(eval_harness, "asyncio", type("A", (), {"to_thread": staticmethod(
        lambda fn, *a: _record(started, a))}))
    agent = await api.agent("Helper", model_preference="gemini-3.5-flash-lite")
    base = f"/api/v1/agents/{agent['id']}/eval-suites"
    case = lambda i, x: {"id": i, "input": x, "assertions": [{"type": "contains", "value": "x"}]}  # noqa: E731
    suite = (await api.client.post(base, json={"name": "s", "cases": [case("aaaa0001", "a"), case("bbbb0001", "b")]})).json()["data"]

    async def finished(version: int, outcome: dict[str, bool]) -> str:
        async with api.factory() as db:
            run = EvalRun(suite_id=suite["id"], agent_id=agent["id"], user_id=api.users[0].id, status="completed",
                          total_cases=len(outcome), agent_version=version, completed_at=func.now())
            db.add(run)
            await db.flush()
            for i, (cid, ok) in enumerate(outcome.items()):
                db.add(EvalCaseResult(eval_run_id=run.id, case_index=i, input=cid, status="success", passed=ok,
                                      case_def={"id": cid}))
            await db.commit()
            return run.id
    on_v1 = await finished(1, {"aaaa0001": True, "bbbb0001": False})
    await finished(2, {"aaaa0001": False, "bbbb0001": False})       # same version as the agent now
    await api.client.put(f"/api/v1/agents/{agent['id']}", json={"system_prompt": "v2"})  # agent → version 2

    # A case is put in front: positions shift, ids don't.
    await api.client.patch(f"{base}/{suite['id']}", json={"cases": [case("cccc0001", "c"), *suite["cases"]]})
    r = await api.client.post(f"{base}/{suite['id']}/run", json={})
    assert r.status_code == 201, r.text
    new = r.json()["data"]
    assert (new["agent_version"], new["suite_revision"], new["baseline_run_id"]) == (2, 2, on_v1)

    async with api.factory() as db:  # this eval's results: a passes now, b still fails, c is new
        await db.execute(update(EvalRun).where(EvalRun.id == new["id"]).values(status="completed"))
        rows = (await db.execute(select(EvalCaseResult).where(EvalCaseResult.eval_run_id == new["id"])
                                 .order_by(EvalCaseResult.case_index))).scalars().all()
        for row, ok in zip(rows, (True, True, False)):
            row.status, row.passed = "success", ok
        await db.commit()
    detail = (await api.client.get(f"/api/v1/agents/{agent['id']}/eval-runs/{new['id']}")).json()["data"]
    assert detail["regressions"] == {"1": "same", "2": "same"} or detail["regressions"] == {1: "same", 2: "same"}
    assert detail["baseline"]["agent_version"] == 1
    assert [c["case_id"] for c in detail["case_results"]] == ["cccc0001", "aaaa0001", "bbbb0001"]



async def test_a_run_becomes_a_test_case_only_if_it_is_the_users_own_real_answer(api, monkeypatch):
    from app.api.v1 import eval_harness
    from app.models.run import Run

    async def no_limit(*a, **k):
        return None
    monkeypatch.setattr(eval_harness, "check_rate_limit", no_limit)
    agent = await api.agent("Helper")
    other = await api.agent("Other")

    async def a_run(**fields) -> str:
        async with api.factory() as db:
            run = Run(agent_id=fields.pop("agent_id", agent["id"]), user_id=fields.pop("user_id", api.users[0].id),
                      task=fields.pop("task", "What are your opening hours?"), status=fields.pop("status", "success"),
                      result=fields.pop("result", "9 to 6, Monday to Friday."), **fields)
            db.add(run)
            await db.commit()
            return run.id
    url = f"/api/v1/agents/{agent['id']}/eval-suites/from-run"
    good = await a_run()

    r = await api.client.post(url, json={"run_id": good, "suite_name": "From runs"})
    assert r.status_code == 201, r.text
    suite = r.json()["data"]
    [case] = suite["cases"]
    assert case["input"] == "What are your opening hours?" and case["id"]
    assert case["assertions"][0]["type"] == "judge" and "9 to 6, Monday to Friday." in case["assertions"][0]["criteria"]

    r = await api.client.post(url, json={"run_id": await a_run(task="And on Sunday?"), "suite_id": suite["id"]})
    assert r.status_code == 201 and len(r.json()["data"]["cases"]) == 2 and r.json()["data"]["revision"] == 2

    refused = {
        "someone else's run": await a_run(user_id=api.users[1].id),
        "another agent's run": await a_run(agent_id=other["id"]),
        "a failed run": await a_run(status="error", result=None),
        "an eval's own run": await a_run(origin="eval"),
    }
    codes = {k: (await api.client.post(url, json={"run_id": v, "suite_id": suite["id"]})).status_code for k, v in refused.items()}
    assert codes == {"someone else's run": 404, "another agent's run": 404, "a failed run": 400, "an eval's own run": 400}
    assert (await api.client.post(url, json={"run_id": good})).status_code == 422  # where to?
    # Someone else's suite: not found.
    api.as_user(1)
    try:
        theirs = await api.agent("Theirs")
        r = await api.client.post(f"/api/v1/agents/{theirs['id']}/eval-suites/from-run",
                                  json={"run_id": good, "suite_id": suite["id"]})
        assert r.status_code in (403, 404)
    finally:
        api.as_user(0)

    monkeypatch.setattr(eval_harness, "MAX_EVAL_CASES", 2)
    r = await api.client.post(url, json={"run_id": good, "suite_id": suite["id"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "SUITE_FULL"


# ── Evals: running by themselves, from CI, out of the way (E5) ─


def _quiet_evals(monkeypatch, started: list | None = None):
    from app.api.v1 import eval_harness

    async def no_limit(*a, **k):
        return None
    monkeypatch.setattr(eval_harness, "check_rate_limit", no_limit)
    bucket = started if started is not None else []
    monkeypatch.setattr(eval_harness, "asyncio", type("A", (), {"to_thread": staticmethod(
        lambda fn, *a: _record(bucket, a))}))
    return bucket


async def test_a_change_to_the_agent_schedules_its_auto_run_suites(api, monkeypatch):
    from app.workers import tasks
    scheduled: list = []
    monkeypatch.setattr(tasks.auto_eval_task, "apply_async", lambda args, countdown: scheduled.append((args, countdown)))
    agent = await api.agent("Helper")
    base = f"/api/v1/agents/{agent['id']}/eval-suites"
    case = {"input": "x", "assertions": [{"type": "contains", "value": "x"}]}
    await api.client.post(base, json={"name": "manual", "cases": [case]})
    await api.client.put(f"/api/v1/agents/{agent['id']}", json={"system_prompt": "two"})
    assert scheduled == []                                  # no suite runs by itself yet
    await api.client.post(base, json={"name": "auto", "cases": [case], "auto_run": True})
    r = await api.client.put(f"/api/v1/agents/{agent['id']}", json={"system_prompt": "three"})
    assert scheduled == [([agent["id"], r.json()["data"]["version"]], 60)]
    await api.client.put(f"/api/v1/agents/{agent['id']}", json={"name": "Helper"})  # nothing kept changed
    assert len(scheduled) == 1


async def test_an_auto_run_starts_only_for_the_latest_version_and_says_why_not(api, monkeypatch):
    from app.models.eval import EvalRun
    from app.models.notification import Notification
    from app.models.user import User
    from app.workers import eval_runner
    started = _quiet_evals(monkeypatch)
    monkeypatch.setattr(eval_runner, "_session", api.factory)
    agent = await api.agent("Helper", model_preference="gemini-3.5-flash-lite")
    base = f"/api/v1/agents/{agent['id']}/eval-suites"
    case = {"input": "x", "assertions": [{"type": "contains", "value": "x"}]}
    suite = (await api.client.post(base, json={"name": "auto", "cases": [case], "auto_run": True})).json()["data"]

    assert await eval_runner.auto_run(agent["id"], agent["version"] + 5) == 0      # a newer save took over
    assert await eval_runner.auto_run(agent["id"], agent["version"]) == 1
    async with api.factory() as db:
        run = (await db.execute(select(EvalRun).where(EvalRun.suite_id == suite["id"]))).scalar_one()
        assert run.agent_version == agent["version"] and len(started) == 1
        await db.execute(update(EvalRun).where(EvalRun.id == run.id).values(status="completed"))
        await db.execute(update(User).where(User.id == api.users[0].id).values(credits=0))
        await db.commit()
    assert await eval_runner.auto_run(agent["id"], agent["version"]) == 0          # can't be paid for
    async with api.factory() as db:
        note = (await db.execute(select(Notification.title, Notification.body).where(
            Notification.user_id == api.users[0].id, Notification.event == "eval_failed")
            .order_by(Notification.created_at.desc()).limit(1))).one()
    assert "didn't run after the change" in note.title and "credits" in note.body


async def test_api_keys_need_the_eval_scopes(api, monkeypatch):
    from app.api import deps
    _quiet_evals(monkeypatch)
    agent = await api.agent("Helper", model_preference="gemini-3.5-flash-lite")
    base = f"/api/v1/agents/{agent['id']}/eval-suites"
    case = {"input": "x", "assertions": [{"type": "contains", "value": "x"}]}
    suite = (await api.client.post(base, json={"name": "s", "cases": [case]})).json()["data"]
    app = api.client._transport.app  # type: ignore[attr-defined]

    def key_with(*scopes):
        async def by_key(request: Request):
            request.state.api_key_scopes = list(scopes)
            return api.current["user"]
        return by_key
    try:
        app.dependency_overrides[deps.get_current_user_or_api_key] = key_with("agents:read")
        assert (await api.client.get(base)).status_code == 403
        app.dependency_overrides[deps.get_current_user_or_api_key] = key_with("evals:read")
        assert (await api.client.get(base)).status_code == 200
        assert (await api.client.post(f"{base}/{suite['id']}/run", json={})).status_code == 403
        app.dependency_overrides[deps.get_current_user_or_api_key] = key_with("evals:read", "evals:run")
        assert (await api.client.post(f"{base}/{suite['id']}/run", json={})).status_code == 201
    finally:
        app.dependency_overrides[deps.get_current_user_or_api_key] = lambda: api.current["user"]


async def test_an_evals_runs_stay_out_of_the_runs_list(api):
    from app.models.run import Run
    agent = await api.agent("Helper")
    async with api.factory() as db:
        db.add_all([Run(agent_id=agent["id"], user_id=api.users[0].id, task="mine", status="success"),
                    Run(agent_id=agent["id"], user_id=api.users[0].id, task="an eval's", status="success", origin="eval")])
        await db.commit()
    listed = (await api.client.get(f"/api/v1/runs?agent_id={agent['id']}")).json()["data"]
    assert [r["task"] for r in listed] == ["mine"]
    listed = (await api.client.get(f"/api/v1/runs?agent_id={agent['id']}&include_evals=true")).json()["data"]
    assert sorted(r["task"] for r in listed) == ["an eval's", "mine"]


# ── Evals of unsaved settings ────────────────────────────────


def _known_tools(monkeypatch) -> None:
    from fastapi import HTTPException
    from app.api.v1 import agents as agents_api

    async def known_tools_only(tools: list[str], user_id: str | None = None) -> None:  # the real one needs Redis
        if "no_such_tool" in tools:
            raise HTTPException(status_code=422, detail={"code": "INVALID_TOOLS", "message": "Unknown tool"})
    monkeypatch.setattr(agents_api, "_validate_tools", known_tools_only)


async def _draft_suite(api, **agent_fields):
    agent = await api.agent("Helper", **{"model_preference": "gemini-3.5-flash-lite", "tools": ["web_search"],
                                         **agent_fields})
    base = f"/api/v1/agents/{agent['id']}/eval-suites"
    case = {"input": "x", "assertions": [{"type": "contains", "value": "x"}]}
    suite = (await api.client.post(base, json={"name": "s", "cases": [case, case]})).json()["data"]
    return agent, base, suite


async def test_unsaved_settings_are_checked_like_a_save_and_only_differences_kept(api, monkeypatch):
    from app.models.agent import Agent
    from app.models.eval import EvalRun
    _quiet_evals(monkeypatch)
    _known_tools(monkeypatch)
    agent, base, suite = await _draft_suite(api)
    run = f"{base}/{suite['id']}/run"

    async def refused(draft: dict) -> tuple[int, str]:
        r = await api.client.post(run, json={"draft": draft})
        detail = r.json().get("detail")
        return r.status_code, detail.get("code") if isinstance(detail, dict) else "validation"

    assert await refused({"system_prompt": "s", "tools": ["web_search"]}) == (400, "DRAFT_UNCHANGED")
    assert await refused({"model_preference": "no-such-model"}) == (422, "MODEL_NOT_AVAILABLE")
    assert await refused({"tools": ["no_such_tool"]}) == (422, "INVALID_TOOLS")
    assert (await refused({"is_public": True}))[0] == 422  # only the settings that change answers
    assert (await refused({"system_prompt": ""}))[0] == 422
    assert (await refused({"max_steps": 99}))[0] == 422
    assert (await refused({"tools": [f"t{i}" for i in range(21)]}))[0] == 422

    r = await api.client.post(run, json={"draft": {"system_prompt": "NEW", "model_preference": "gemini-3.5-flash-lite",
                                                   "tools": ["web_search", "web_search"], "max_steps": 4}})
    assert r.status_code == 201, r.text
    started = r.json()["data"]
    assert started["draft_fields"] == ["system_prompt", "max_steps"] and "draft" not in started
    async with api.factory() as db:
        stored = await db.get(EvalRun, started["id"])
        saved = await db.get(Agent, agent["id"])
    assert stored.draft == {"system_prompt": "NEW", "max_steps": 4}
    assert (saved.system_prompt, saved.max_steps, saved.version) == ("s", agent["max_steps"], agent["version"])
    listed = (await api.client.get(f"{base}/{suite['id']}/eval-runs")).json()["data"]
    assert listed[0]["draft_fields"] == ["system_prompt", "max_steps"] and "draft" not in listed[0]
    detail = (await api.client.get(f"/api/v1/agents/{agent['id']}/eval-runs/{started['id']}")).json()["data"]
    assert detail["draft"] == {"system_prompt": "NEW", "max_steps": 4}


async def test_unsaved_settings_are_only_for_who_may_edit_the_agent(api, monkeypatch):
    from app.api import deps
    _quiet_evals(monkeypatch)
    _known_tools(monkeypatch)
    agent, base, suite = await _draft_suite(api)
    run = f"{base}/{suite['id']}/run"
    body = {"draft": {"system_prompt": "NEW"}}
    app = api.client._transport.app  # type: ignore[attr-defined]

    def key_with(*scopes):
        async def by_key(request: Request):
            request.state.api_key_scopes = list(scopes)
            return api.current["user"]
        return by_key
    try:
        app.dependency_overrides[deps.get_current_user_or_api_key] = key_with("evals:read", "evals:run")
        r = await api.client.post(run, json=body)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "INSUFFICIENT_SCOPE"
        assert (await api.client.post(f"{base}/{suite['id']}/estimate", json=body["draft"])).status_code == 403
        assert (await api.client.post(run, json={})).status_code == 201  # as saved: evals:run is enough
        from app.models.eval import EvalRun
        async with api.factory() as db:
            await db.execute(update(EvalRun).where(EvalRun.suite_id == suite["id"]).values(status="completed"))
            await db.commit()
        app.dependency_overrides[deps.get_current_user_or_api_key] = key_with("evals:read", "evals:run", "agents:write")
        assert (await api.client.post(run, json=body)).status_code == 201
    finally:
        app.dependency_overrides[deps.get_current_user_or_api_key] = lambda: api.current["user"]
    # Someone else: not their suite.
    api.as_user(1)
    assert (await api.client.post(run, json=body)).status_code == 404
    assert (await api.client.post(f"{base}/{suite['id']}/estimate", json=body["draft"])).status_code == 404


async def test_an_agent_with_steps_has_no_settings_to_test_unsaved(api, monkeypatch):
    _quiet_evals(monkeypatch)
    writer = await api.agent("Writer", model_preference="gemini-3.5-flash-lite")
    multi = (await api.multi("Multi", [_step(1, writer["id"], "{{input}}")])).json()["data"]
    base = f"/api/v1/agents/{multi['id']}/eval-suites"
    case = {"input": "x", "assertions": [{"type": "contains", "value": "x"}]}
    suite = (await api.client.post(base, json={"name": "s", "cases": [case]})).json()["data"]
    r = await api.client.post(f"{base}/{suite['id']}/run", json={"draft": {"system_prompt": "NEW"}})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "NOT_FOR_MULTI_STEP_AGENT"


async def test_unsaved_settings_are_compared_with_the_saved_agent_never_with_each_other(api, monkeypatch):
    from app.models.eval import EvalRun
    _quiet_evals(monkeypatch)
    _known_tools(monkeypatch)
    agent, base, suite = await _draft_suite(api)
    run = f"{base}/{suite['id']}/run"

    async def finish(eval_id: str, **values) -> None:
        async with api.factory() as db:
            await db.execute(update(EvalRun).where(EvalRun.id == eval_id).values(status="completed", **values))
            await db.commit()

    # An eval of the agent as it was before (v0), one of it as it is now, and a test of unsaved settings.
    old = (await api.client.post(run, json={})).json()["data"]["id"]
    await finish(old, agent_version=agent["version"] - 1)
    saved = (await api.client.post(run, json={})).json()["data"]["id"]
    await finish(saved)
    tried = (await api.client.post(run, json={"draft": {"system_prompt": "A"}})).json()["data"]
    await finish(tried["id"])
    # Unsaved settings: compared with the saved agent as it is now.
    assert tried["baseline_run_id"] == saved
    again = (await api.client.post(run, json={"draft": {"system_prompt": "B"}})).json()["data"]
    await finish(again["id"])
    assert again["baseline_run_id"] == saved  # not the other test of unsaved settings
    # An eval as saved: compared with another version — never with a test of unsaved settings.
    plain = (await api.client.post(run, json={})).json()["data"]
    assert plain["baseline_run_id"] == old


async def test_the_estimate_of_unsaved_settings_goes_by_their_model(api, monkeypatch):
    from app.api.v1 import eval_harness
    from app.core.llm_router import get_models
    _known_tools(monkeypatch)
    limited: list[tuple[str, int]] = []

    async def counting_limit(key, limit, window_seconds):
        limited.append((key, limit))
    monkeypatch.setattr(eval_harness, "check_rate_limit", counting_limit)
    async with api.factory() as db:
        catalog = await get_models(db)
    by_cost = sorted(catalog.values(), key=lambda m: (m.credit_cost, m.model_id))
    cheap, dear = by_cost[0], by_cost[-1]
    if cheap.credit_cost == dear.credit_cost:
        pytest.skip("the model catalog has one price")
    agent, base, suite = await _draft_suite(api, model_preference=cheap.model_id)
    url = f"{base}/{suite['id']}/estimate"
    as_saved = (await api.client.get(url)).json()["data"]
    unsaved = await api.client.post(url, json={"model_preference": dear.model_id})
    assert unsaved.status_code == 200, unsaved.text
    unsaved = unsaved.json()["data"]
    assert (as_saved["model"], unsaved["model"]) == (cheap.model_id, dear.model_id)
    assert unsaved["credit_per_case"] == dear.credit_cost and unsaved["estimated_credits"] == dear.credit_cost * 2
    assert unsaved["draft_fields"] == ["model_preference"]
    r = await api.client.post(url, json={"model_preference": cheap.model_id})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "DRAFT_UNCHANGED"
    # Asked again and again as the form changes: limited per user.
    assert limited and set(limited) == {(f"rl:eval_draft_estimate:{api.users[0].id}", 60)}
