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


async def estimate(
    db: AsyncSession, agent: Agent, *, user_id: str, tier: str, sample_task: str, db_models: dict | None,
) -> RunCost:
    """An agent with steps: one run per agent step and per branch of a
    parallel step, each at its own agent's price. (A condition can skip steps
    and a rejected approval can repeat them — it is an estimate.)"""
    byok_providers = set((await db.execute(
        select(UserApiKey.provider).where(UserApiKey.user_id == user_id, UserApiKey.is_active.is_(True))
    )).scalars().all())

    def price(model_preference: str) -> tuple[int, str]:
        model = select_model(tier, model_preference, sample_task, db_models=db_models)
        if get_provider(model, db_models) in byok_providers:
            return 0, model
        return get_credit_cost(model, db_models=db_models), model

    if not agent.pipeline:
        credits, model = price(agent.model_preference)
        return RunCost(credits=credits, model=model, byok=credits == 0)

    step_agents = {a.id: a for a in await agent_bundle.load_step_agents(db, agent) or []}
    total = 0
    for step in agent.pipeline:
        for ref in (step, *(step.get("branches") or [])):
            step_agent = step_agents.get(ref.get("agent_id"))
            if step_agent is not None:
                total += price(step_agent.model_preference)[0]
    return RunCost(credits=total, model="steps", byok=total == 0)
