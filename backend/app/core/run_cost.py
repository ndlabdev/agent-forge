"""What one run of an agent is expected to cost in credits, before it runs.

Used wherever many runs are started at once (a batch, an eval), so the
estimate shown and the credit check agree — for an agent with steps too,
whose run costs what its steps cost.
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import agent_bundle
from app.core.llm_router import get_credit_cost, get_provider, select_model
from app.models.agent import Agent
from app.models.user_api_key import UserApiKey


@dataclass(frozen=True)
class RunCost:
    credits: int  # per run; 0 when every model call uses the owner's own key
    model: str  # the model of a single-step agent; "steps" for an agent with steps
    byok: bool


async def _byok_providers(db: AsyncSession, user_id: str) -> set[str]:
    return set((await db.execute(
        select(UserApiKey.provider).where(UserApiKey.user_id == user_id, UserApiKey.is_active.is_(True))
    )).scalars().all())


def _price(model_preference: str, *, tier: str, sample_task: str, db_models: dict | None,
           byok_providers: set[str]) -> tuple[int, str]:
    model = select_model(tier, model_preference, sample_task, db_models=db_models)
    if get_provider(model, db_models) in byok_providers:
        return 0, model
    return get_credit_cost(model, db_models=db_models), model


async def steps_credits(
    db: AsyncSession, steps: list[dict], *, owner_id: str, org_id: str | None, user_id: str, tier: str,
    sample_task: str, db_models: dict | None,
) -> int:
    """Credits one pass through *steps* uses: one run per agent step and per
    agent of a parallel step, each at its own agent's price — a Deep Research
    step at that depth's multiple. (A step whose condition isn't met costs
    nothing, and a rejected approval repeats steps: it is an estimate.)"""
    ids = agent_bundle.step_agent_ids(steps)
    if not ids:
        return 0
    from app.core.agent_access import step_space
    preferences = dict((await db.execute(
        select(Agent.id, Agent.model_preference).where(
            Agent.id.in_(ids), step_space(owner_id, org_id),
            Agent.is_active.is_(True), Agent.pipeline.is_(None))
    )).all())
    byok = await _byok_providers(db, user_id)
    total = 0
    for step in steps:
        for ref in (step, *(step.get("branches") or [])):
            preference = preferences.get(ref.get("agent_id"))
            if preference is None:
                continue
            credits, _ = _price(preference, tier=tier, sample_task=sample_task, db_models=db_models, byok_providers=byok)
            research = ref.get("research") if ref is step else None
            if credits and research:
                from app.core import research as deep_research
                credits = deep_research.credit_cost(credits, research.get("depth"))
            total += credits
    return total


async def estimate(
    db: AsyncSession, agent: Agent, *, user_id: str, tier: str, sample_task: str, db_models: dict | None,
) -> RunCost:
    """What one run of *agent* is expected to cost: its model's price — or,
    for an agent with steps, what its steps cost."""
    if not agent.pipeline:
        credits, model = _price(agent.model_preference, tier=tier, sample_task=sample_task, db_models=db_models,
                                byok_providers=await _byok_providers(db, user_id))
        return RunCost(credits=credits, model=model, byok=credits == 0)
    total = await steps_credits(
        db, agent.pipeline, owner_id=agent.user_id, org_id=agent.org_id, user_id=user_id, tier=tier,
        sample_task=sample_task, db_models=db_models)
    return RunCost(credits=total, model="steps", byok=total == 0)


# A rough row: what an agent's model call usually adds to its own instructions.
_TASK_TOKENS, _TOOL_TOKENS, _OUTPUT_TOKENS, _TOOL_STEPS = 300, 250, 400, 3


def list_row_credits(agent: Agent, cost: RunCost, *, db_models: dict | None) -> float:
    """What one row of a list is expected to come to, in credits (a fraction):
    the row itself plus its model use, guessed from the agent's instructions and
    tools — trying a few rows tells better. An agent with steps: its steps' own
    credits, as ever (each is a run of its own)."""
    if cost.byok:
        return 0.0
    if agent.pipeline:
        return float(cost.credits)
    from app.core.llm_router import estimate_cost
    from app.core.run_billing import list_row_due
    tools = len(agent.tools or [])
    calls = _TOOL_STEPS if tools else 1
    tokens_in = len(agent.system_prompt or "") // 4 + _TASK_TOKENS + tools * _TOOL_TOKENS
    usd = estimate_cost(cost.model, tokens_in * calls, _OUTPUT_TOKENS * calls, db_models=db_models)
    return float(list_row_due(usd))
