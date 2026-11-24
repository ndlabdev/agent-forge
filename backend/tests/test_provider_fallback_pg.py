"""A provider whose platform quota is used up (docs/CORE_CAPABILITIES_ANALYSIS.md
C3): the run that hits it marks it out, and the next "auto" runs go to another
provider — through the real worker path, on Postgres. Not for someone's own key,
and not for an agent pinned to a model. Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

from typing import Any

import pytest

from app.core import llm_router
from app.core.engine import AgentEngine
from tests.test_pipeline_exec_pg import PG_URL, migrated, p  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


class Engine:
    """Stands in for AgentEngine.run: records the model it was given; fails like a used-up quota when told to."""

    def __init__(self) -> None:
        self.models: list[str] = []
        self.fail_with: str | None = None

    async def run(self, _engine: Any, **kw: Any) -> Any:
        self.models.append(kw["model"])
        if self.fail_with:
            raise RuntimeError(self.fail_with)
        raise RuntimeError("stop here")  # the model is all this test needs


@pytest.fixture
def engine(monkeypatch):
    e = Engine()

    async def run(self, **kw):
        return await e.run(self, **kw)
    monkeypatch.setattr(AgentEngine, "run", run)
    return e


async def _run(p, agent_id: str) -> str:
    from app.models.run import Run
    async with p.factory() as db:
        run = Run(agent_id=agent_id, user_id=p.user.id, task="hi")
        db.add(run)
        await db.commit()
    await p.execute(run.id)
    return run.id


async def test_a_used_up_quota_sends_the_next_runs_elsewhere(p, engine):
    agent_id = await p.agent("auto agent", model_preference="auto")
    await _run(p, agent_id)
    first = engine.models[-1]
    provider = llm_router.get_provider(first)

    # Its quota runs out: the run fails, and the provider is marked out.
    engine.fail_with = "Error code: 400 - Your credit balance is too low to access the API"
    run_id = await _run(p, agent_id)
    assert (await p.get(run_id)).error_message.startswith("AI provider quota is used up")
    assert f"llm:provider_out:{provider}" in p.redis.keys

    # The next run goes to another provider.
    engine.fail_with = None
    await _run(p, agent_id)
    assert llm_router.get_provider(engine.models[-1]) != provider


async def test_a_pinned_model_and_an_own_key_are_left_alone(p, engine):
    from app.models.user_api_key import UserApiKey
    from app.utils.crypto import encrypt_api_key
    auto_id = await p.agent("auto agent", model_preference="auto")
    await _run(p, auto_id)
    provider = llm_router.get_provider(engine.models[-1])
    p.redis.keys.add(f"llm:provider_out:{provider}")

    # An agent pinned to that provider's model keeps it.
    pinned_model = engine.models[-1]
    pinned_id = await p.agent("pinned agent", model_preference=pinned_model)
    await _run(p, pinned_id)
    assert engine.models[-1] == pinned_model

    # Someone with their own key for it isn't routed away — their quota is theirs —
    # and a failure on their key marks nothing.
    async with p.factory() as db:
        db.add(UserApiKey(user_id=p.user.id, provider=provider, encrypted_key=encrypt_api_key("sk-own"),
                          is_active=True))
        await db.commit()
    await _run(p, auto_id)
    assert llm_router.get_provider(engine.models[-1]) == provider
    p.redis.keys.discard(f"llm:provider_out:{provider}")
    engine.fail_with = "Error code: 400 - Your credit balance is too low to access the API"
    await _run(p, auto_id)
    assert f"llm:provider_out:{provider}" not in p.redis.keys


GOOGLE_MODEL_QUOTA = (
    "429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check your "
    "plan and billing details.\\n* Quota exceeded for metric: generativelanguage.googleapis.com/"
    "generate_content_free_tier_requests, limit: 0, model: {model}, description: Generate content requests per day "
    "limit exceeded on Free Tier.\\nPlease retry in 50m26.185990579s.', 'status': 'RESOURCE_EXHAUSTED'}}"
)


async def test_a_quota_of_one_model_takes_out_that_model_not_its_provider(p, engine):
    # Seen live (2026-11-24): a free-tier Google key has "limit: 0" for Gemini 4
    # Carbon — its other models still run, so Google mustn't be marked out.
    agent_id = await p.agent("auto agent", model_preference="auto")
    await _run(p, agent_id)
    first = engine.models[-1]
    provider = llm_router.get_provider(first)

    engine.fail_with = GOOGLE_MODEL_QUOTA.replace("{model}", first)
    run_id = await _run(p, agent_id)
    assert (await p.get(run_id)).error_message.startswith("AI provider quota is used up")
    assert f"llm:model_out:{first}" in p.redis.keys
    assert f"llm:provider_out:{provider}" not in p.redis.keys

    engine.fail_with = None
    await _run(p, agent_id)
    assert engine.models[-1] != first
