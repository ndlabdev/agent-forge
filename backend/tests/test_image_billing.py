"""Image billing: BYOK vs platform credits, plan daily caps, high-quality
gating, refunds — on in-memory SQLite with a fake Redis counter."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from sqlalchemy import JSON, event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core import image_billing
from app.core.database import Base
from app.core.image_billing import ImageQuotaError
from app.models.agent import Agent
from app.models.credit_transaction import CreditTransaction
from app.models.organization import Organization
from app.models.run import Run
from app.models.user import User
from app.models.user_api_key import UserApiKey

engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
Session = async_sessionmaker(engine, expire_on_commit=False)


@event.listens_for(engine.sync_engine, "connect")
def _fk_on(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _tables():
    from sqlalchemy.dialects.postgresql import JSONB
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                col.type = JSON()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


class FakeRedis:
    store: dict[str, int] = {}

    async def incrby(self, key, n):
        self.store[key] = self.store.get(key, 0) + n
        return self.store[key]

    async def decrby(self, key, n):
        self.store[key] = self.store.get(key, 0) - n
        return self.store[key]

    async def expire(self, *_a):
        return True

    async def aclose(self):
        pass


@pytest.fixture(autouse=True)
def _wiring(monkeypatch):
    import app.core.database as database
    from app.config import get_settings
    s = get_settings()
    monkeypatch.setattr(database, "AsyncSessionFactory", Session)
    FakeRedis.store = {}

    async def fake_redis():
        return FakeRedis()
    monkeypatch.setattr(image_billing, "_redis", fake_redis)
    for name, value in {
        "IMAGE_GEN_CREDITS_LOW": 2, "IMAGE_GEN_CREDITS_STANDARD": 3, "IMAGE_GEN_CREDITS_HIGH": 6,
        "IMAGE_GEN_DAILY_LIMIT_FREE": 0, "IMAGE_GEN_DAILY_LIMIT_PRO": 30, "IMAGE_GEN_DAILY_LIMIT_BUSINESS": 200,
        "IMAGE_GEN_HIGH_QUALITY_TIERS": "business",
    }.items():
        monkeypatch.setattr(s, name, value)
    return s


@pytest_asyncio.fixture()
async def db() -> AsyncGenerator[AsyncSession, None]:
    async with Session() as session:
        yield session


async def _setup(db: AsyncSession, *, tier="pro", credits=100, org_tier: str | None = None,
                 org_credits=500, byok: tuple[str, ...] = ()) -> SimpleNamespace:
    from app.utils.crypto import encrypt_api_key
    user = User(email=f"{uuid.uuid4().hex[:8]}@t.test", name="u", tier=tier, credits=credits)
    db.add(user)
    await db.flush()
    org = None
    if org_tier:
        org = Organization(name="o", slug=uuid.uuid4().hex[:10], owner_id=user.id, tier=org_tier, credits=org_credits)
        db.add(org)
        await db.flush()
    agent = Agent(user_id=user.id, name="a", system_prompt="s", org_id=org.id if org else None)
    db.add(agent)
    await db.flush()
    run = Run(agent_id=agent.id, user_id=user.id, task="draw")
    db.add(run)
    for provider in byok:
        db.add(UserApiKey(user_id=user.id, provider=provider, encrypted_key=encrypt_api_key(f"{provider}-key"),
                          key_hint="xx"))
    await db.commit()
    return SimpleNamespace(user=user, org=org, run=run)


async def _balance(model, obj_id) -> int:
    async with Session() as s:
        return (await s.execute(select(model.credits).where(model.id == obj_id))).scalar_one()


async def _txns(run_id) -> list[tuple[str, int]]:
    async with Session() as s:
        rows = (await s.execute(
            select(CreditTransaction.type, CreditTransaction.amount)
            .where(CreditTransaction.run_id == run_id).order_by(CreditTransaction.created_at)
        )).all()
    return [tuple(r) for r in rows]


@pytest.mark.asyncio
class TestAuthorize:
    async def test_byok_user_pays_provider_no_credits(self, db):
        ctx = await _setup(db, tier="free", credits=0, byok=("openai",))
        auth = await image_billing.authorize(ctx.run.id, ctx.user.id, 2, "high")
        assert auth.byok and auth.byok_keys == {"openai": "openai-key"}
        assert (auth.n, auth.quality, auth.credits_charged) == (2, "high", 0)  # no plan gating
        assert await image_billing.settle(auth, 2, "openai") == 0
        assert await _txns(ctx.run.id) == [] and FakeRedis.store == {}

    async def test_free_plan_without_byok_refused(self, db):
        ctx = await _setup(db, tier="free", credits=150)
        with pytest.raises(ImageQuotaError, match="isn't included in the Free plan"):
            await image_billing.authorize(ctx.run.id, ctx.user.id, 1, "auto")
        assert await _balance(User, ctx.user.id) == 150

    async def test_credits_charged_per_image_by_quality(self, db):
        ctx = await _setup(db, tier="pro", credits=100)
        auth = await image_billing.authorize(ctx.run.id, ctx.user.id, 2, "low")
        assert auth.credits_charged == 4 and await _balance(User, ctx.user.id) == 96
        assert await _txns(ctx.run.id) == [("deduction", -4)]

    async def test_high_quality_downgraded_below_business(self, db):
        ctx = await _setup(db, tier="pro")
        auth = await image_billing.authorize(ctx.run.id, ctx.user.id, 1, "high")
        assert auth.quality == "medium" and "Pro plan" in auth.note and auth.credits_charged == 3

        biz = await _setup(db, tier="business")
        auth = await image_billing.authorize(biz.run.id, biz.user.id, 1, "high")
        assert auth.quality == "high" and auth.credits_charged == 6

    async def test_daily_cap_trims_then_refuses(self, db, _wiring):
        _wiring.IMAGE_GEN_DAILY_LIMIT_PRO = 3
        ctx = await _setup(db, tier="pro")
        first = await image_billing.authorize(ctx.run.id, ctx.user.id, 2, "auto")
        second = await image_billing.authorize(ctx.run.id, ctx.user.id, 2, "auto")
        assert (first.n, second.n) == (2, 1)  # trimmed to what's left today
        with pytest.raises(ImageQuotaError, match="Daily image limit reached \\(3 per day"):
            await image_billing.authorize(ctx.run.id, ctx.user.id, 1, "auto")
        assert list(FakeRedis.store.values()) == [3]

    async def test_insufficient_credits_releases_quota(self, db):
        ctx = await _setup(db, tier="pro", credits=5)
        with pytest.raises(ImageQuotaError, match="need 6 credits"):
            await image_billing.authorize(ctx.run.id, ctx.user.id, 2, "auto")
        assert await _balance(User, ctx.user.id) == 5
        assert list(FakeRedis.store.values()) == [0]

    async def test_org_agent_uses_org_pool_and_tier(self, db):
        ctx = await _setup(db, tier="free", credits=0, org_tier="business", org_credits=50)
        auth = await image_billing.authorize(ctx.run.id, ctx.user.id, 1, "high")
        assert auth.tier == "business" and auth.quality == "high"
        assert await _balance(Organization, ctx.org.id) == 44
        assert await _balance(User, ctx.user.id) == 0


@pytest.mark.asyncio
class TestSettle:
    async def test_refunds_images_not_produced(self, db):
        ctx = await _setup(db, tier="pro", credits=100)
        auth = await image_billing.authorize(ctx.run.id, ctx.user.id, 3, "auto")
        assert await image_billing.settle(auth, 1, "openai") == 3
        assert await _balance(User, ctx.user.id) == 97
        assert await _txns(ctx.run.id) == [("deduction", -9), ("refund", 6)]
        assert list(FakeRedis.store.values()) == [1]  # quota back for the 2 not made

    async def test_gemini_billed_as_standard(self, db):
        ctx = await _setup(db, tier="business", credits=100)
        auth = await image_billing.authorize(ctx.run.id, ctx.user.id, 1, "high")
        assert await image_billing.settle(auth, 1, "google") == 3  # charged 6, refunded 3
        assert await _balance(User, ctx.user.id) == 97

    async def test_failed_generation_refunds_everything(self, db):
        ctx = await _setup(db, tier="pro", credits=100)
        auth = await image_billing.authorize(ctx.run.id, ctx.user.id, 2, "auto")
        assert await image_billing.settle(auth, 0, None) == 0
        assert await _balance(User, ctx.user.id) == 100
        assert list(FakeRedis.store.values()) == [0]


@pytest.mark.asyncio
class TestToolIntegration:
    async def test_tool_passes_byok_keys_and_reports_credits(self, db, monkeypatch, tmp_path):
        from app.config import get_settings
        from app.core import image_gen
        import app.utils.storage as storage
        monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
        monkeypatch.setattr(get_settings(), "STORAGE_BACKEND", "local")
        monkeypatch.setattr(storage, "_backend", None)
        ctx = await _setup(db, tier="pro", credits=100)
        seen = {}

        async def fake_generate(prompt, **kw):
            seen.update(kw)
            return image_gen.ImageResult(
                images=[image_gen.GeneratedImage(b"\x89PNG....", "image/png")] * kw["n"],
                provider="openai", model="gpt-image-2", size="1024x1024", cost=0.04 * kw["n"],
            )
        monkeypatch.setattr(image_gen, "generate", fake_generate)

        from app.tools.image_generate import ImageGenerateTool
        tool = ImageGenerateTool()
        tool.set_run_context(ctx.run.id, ctx.user.id)
        result = await tool.execute(prompt="cat", quality="high", n=2)
        assert not result.is_error, result.content
        usage = result.metadata["image_generation"]
        assert (usage["billing"], usage["credits"], usage["quality"]) == ("credits", 6, "medium")
        assert seen["keys"] is None and seen["quality"] == "medium"
        assert "high quality isn't available on the Pro plan" in result.content

    async def test_tool_refusal_does_not_call_provider(self, db, monkeypatch):
        from app.core import image_gen
        ctx = await _setup(db, tier="free")

        async def boom(*_a, **_k):
            raise AssertionError("provider must not be called")
        monkeypatch.setattr(image_gen, "generate", boom)
        from app.tools.image_generate import ImageGenerateTool
        tool = ImageGenerateTool()
        tool.set_run_context(ctx.run.id, ctx.user.id)
        result = await tool.execute(prompt="cat")
        assert result.is_error and "Free plan" in result.content and "don't retry" in result.content


def test_run_credits_include_image_credits():
    from app.workers.tasks import _tool_credits
    steps = [
        {"tool_calls": [{"name": "image_generate", "image_generation": {"credits": 6}}, {"name": "calculator"}]},
        {"tool_calls": [{"name": "image_generate", "image_generation": {"credits": 3, "billing": "credits"}}]},
        {"tool_calls": []},
    ]
    assert _tool_credits(steps) == 9 and _tool_credits(None) == 0
