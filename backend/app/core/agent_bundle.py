"""A multi-step agent together with the agents its steps run.

Its steps name agents of its owner, so it can't be moved alone: export,
import and cloning carry the step agents with it and point the steps at the
copies."""

import copy

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent

# What a copy of a step agent takes from the original.
STEP_AGENT_FIELDS = (
    "name", "description", "system_prompt", "model_preference",
    "tools", "max_steps", "max_budget", "output_schema", "guardrails",
)


def step_agent_ids(steps: list[dict]) -> list[str]:
    """The agents the steps name, each once, in the order they first appear."""
    seen: dict[str, None] = {}
    for step in steps:
        for ref in (step, *(step.get("branches") or [])):
            if ref.get("agent_id"):
                seen.setdefault(ref["agent_id"])
    return list(seen)


def rewire(steps: list[dict], mapping: dict[str, str]) -> list[dict]:
    """A copy of *steps* naming mapping[agent_id] wherever they named agent_id."""
    steps = copy.deepcopy(steps)
    for step in steps:
        for ref in (step, *(step.get("branches") or [])):
            if ref.get("agent_id"):
                ref["agent_id"] = mapping[ref["agent_id"]]
    return steps


async def load_step_agents(db: AsyncSession, agent: Agent) -> list[Agent] | None:
    """The agents *agent*'s steps run, in order of first use — or None when one
    of them can't be used any more (deleted, moved, or given steps of its own).
    Only agents that belong with *agent* are ever returned."""
    ids = step_agent_ids(agent.pipeline or [])
    if not ids:
        return []
    org_matches = Agent.org_id.is_(None) if agent.org_id is None else Agent.org_id == agent.org_id
    rows = (await db.execute(
        select(Agent).where(
            Agent.id.in_(ids), Agent.user_id == agent.user_id, org_matches,
            Agent.is_active.is_(True), Agent.pipeline.is_(None),
        )
    )).scalars().all()
    by_id = {row.id: row for row in rows}
    if len(by_id) != len(ids):
        return None
    return [by_id[i] for i in ids]
