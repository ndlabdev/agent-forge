"""What the diagram views stand on (docs/features/multi-agent.md §5), on real
Postgres: the Agents page's team map, the Runs list's sub-agent counts, and
the run tree's task / answer / clock. Skipped unless TEST_PG_URL."""

from __future__ import annotations

import pytest

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


async def _agent(w: World, name: str, owner: int = 0, **fields) -> str:  # noqa: F811
    from app.models.agent import Agent
    async with w.factory() as db:
        a = Agent(user_id=w.users[owner].id, name=name, system_prompt="s", **fields)
        db.add(a)
        await db.commit()
        return a.id


async def test_the_team_map_shows_who_may_call_whom_and_groups_agents_with_the_same_steps(w):  # noqa: F811
    vn, th = await _agent(w, "Vietnam analyst"), await _agent(w, "Thailand analyst")
    other_users = await _agent(w, "Someone else's", owner=1)
    await _agent(w, "SEA coordinator", collaboration_config={
        "enabled": True, "allowed_agent_ids": [vn, th, other_users]})
    r, wr, ed = await _agent(w, "Researcher"), await _agent(w, "Writer"), await _agent(w, "Editor")
    steps = [{"step_number": 1, "step_type": "agent", "agent_id": r, "task_template": "{{input}}"},
             {"step_number": 2, "step_type": "parallel", "branches": [{"agent_id": wr}, {"agent_id": ed}]}]
    for name in ("Research A", "Research B"):
        await _agent(w, name, pipeline=steps)
    await _agent(w, "Disabled coordinator", collaboration_config={"enabled": False, "allowed_agent_ids": [vn]})

    w.as_user(0)
    res = await w.client.get("/api/v1/agents/team-map")
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["counts"] == {"total": 9, "delegates": 1, "multi_step": 2, "single": 6}  # not the other person's
    (coordinator,) = data["delegates"]
    # Another person's agent isn't in view, so it isn't drawn.
    assert [c["name"] for c in coordinator["collaborators"]] == ["Vietnam analyst", "Thailand analyst"]
    (chain,) = data["multi_step"]
    assert sorted(a["name"] for a in chain["agents"]) == ["Research A", "Research B"]
    assert [(s["type"], [a["name"] for a in s["agents"]]) for s in chain["steps"]] == [
        ("agent", ["Researcher"]), ("parallel", ["Writer", "Editor"])]


async def test_runs_list_counts_sub_agent_runs_and_the_tree_carries_tasks_answers_and_the_clock(w):  # noqa: F811
    from app.models.run import Run
    coord, helper = await _agent(w, "Coordinator"), await _agent(w, "Helper")
    async with w.factory() as db:
        root = Run(agent_id=coord, user_id=w.users[0].id, task="Compare three markets", status="success",
                   result="Enter Vietnam first.")
        db.add(root)
        await db.flush()
        for i in range(2):
            db.add(Run(agent_id=helper, user_id=w.users[0].id, task=f"part {i}", status="success",
                       parent_run_id=root.id, root_run_id=root.id, depth=1))
        db.add(Run(agent_id=helper, user_id=w.users[0].id, task="a step", status="success",
                   parent_run_id=root.id, root_run_id=root.id, depth=1, pipeline_step=1))
        alone = Run(agent_id=helper, user_id=w.users[0].id, task="alone", status="success")
        db.add(alone)
        await db.commit()

    w.as_user(0)
    listed = {r["id"]: r for r in (await w.client.get("/api/v1/runs")).json()["data"]}
    assert listed[root.id]["sub_agent_runs"] == 2  # the multi-step agent's step isn't a sub-agent
    assert listed[alone.id]["sub_agent_runs"] == 0
    tree = (await w.client.get(f"/api/v1/runs/{root.id}/tree")).json()["data"]
    assert (tree["deadline_seconds"], tree["fan_in_reserve_seconds"]) == (570, 60)
    by_task = {n["task"]: n for n in tree["nodes"]}
    assert by_task["Compare three markets"]["result"] == "Enter Vietnam first."
    assert {"part 0", "part 1", "a step"} <= set(by_task)

    # A tree of a multi-step agent's steps only keeps its own budget: no tree clock.
    async with w.factory() as db:
        multi = Run(agent_id=coord, user_id=w.users[0].id, task="steps", status="success")
        db.add(multi)
        await db.flush()
        db.add(Run(agent_id=helper, user_id=w.users[0].id, task="s1", status="success",
                   parent_run_id=multi.id, root_run_id=multi.id, depth=1, pipeline_step=1))
        await db.commit()
    tree = (await w.client.get(f"/api/v1/runs/{multi.id}/tree")).json()["data"]
    assert tree["deadline_seconds"] is None and tree["fan_in_reserve_seconds"] is None
