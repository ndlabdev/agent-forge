"""Per-session refresh tokens: signing in on another device, logging out,
reusing an old token or two tabs refreshing at once affect only that login
session; password changes and "revoke all sessions" still end the others.
Endpoints are exercised for real (SQLite + an in-memory Redis)."""

from __future__ import annotations

import time
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import JSON
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.database import Base

# One shared in-memory database for every connection of the pool.
engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
Session = async_sessionmaker(engine, expire_on_commit=False)
PASSWORD = "Sessions-Test-2026!"


class FakeRedis:
    """The subset of redis-py's asyncio API the token helpers use."""

    def __init__(self):
        self.kv, self.h, self.sets = {}, {}, {}

    async def get(self, k): return self.kv.get(k)
    async def set(self, k, v, *a, **kw): self.kv[k] = str(v)
    async def setex(self, k, ttl, v): self.kv[k] = str(v)
    async def exists(self, k): return int(k in self.kv or k in self.h)
    async def expire(self, k, ttl): return True

    async def delete(self, *ks):
        for k in ks:
            self.kv.pop(k, None); self.h.pop(k, None); self.sets.pop(k, None)

    async def hget(self, k, f): return self.h.get(k, {}).get(f)
    async def hgetall(self, k): return dict(self.h.get(k, {}))
    async def hset(self, k, mapping): self.h.setdefault(k, {}).update({a: str(b) for a, b in mapping.items()})
    async def sadd(self, k, *v): self.sets.setdefault(k, set()).update(v)
    async def srem(self, k, *v): self.sets.get(k, set()).difference_update(v)
    async def smembers(self, k): return set(self.sets.get(k, set()))

    def pipeline(self):
        redis = self

        class Pipe:
            def __init__(self): self.ops = []
            def __getattr__(self, name): return lambda *a, **kw: self.ops.append((name, a, kw))

            async def execute(self):
                return [await getattr(redis, n)(*a, **kw) for n, a, kw in self.ops]
        return Pipe()


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _tables():
    from sqlalchemy.dialects.postgresql import JSONB
    import app.models  # noqa: F401
    import app.api.v1  # noqa: F401 — loads models only routers import (oauth_accounts…)
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                col.type = JSON()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all, tables=[
            t for n, t in Base.metadata.tables.items() if n not in ("agent_examples", "agent_memories", "kb_chunks")])
    yield


@pytest_asyncio.fixture
async def world(monkeypatch):
    from app.core import rate_limit, redis_client
    from app.models.user import User
    from app.utils.security import hash_password

    fake = FakeRedis()

    async def get_fake():
        return fake
    monkeypatch.setattr(redis_client, "get_redis", get_fake)

    async def no_limit(*a, **kw):
        return None
    monkeypatch.setattr(rate_limit, "check_rate_limit", no_limit)

    email = f"{uuid.uuid4().hex[:8]}@example.com"
    async with Session() as db:
        db.add(User(email=email, name="S", tier="pro", credits=10, is_active=True, is_verified=True,
                    password_hash=hash_password(PASSWORD)))
        await db.commit()

    from app import create_app
    from app.core.database import get_db
    app = create_app()

    async def _db():
        async with Session() as s:
            yield s
    app.dependency_overrides[get_db] = _db

    def device():
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    yield {"email": email, "device": device, "redis": fake}


async def login(c, w):
    r = await c.post("/api/v1/auth/login", json={"email": w["email"], "password": PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["data"]["access_token"]


async def refresh(c, token=None, w=None):
    """With *token*: present that token from a client with no cookies (another
    tab's stale copy, or an attacker) — the endpoint prefers the cookie."""
    if token is None:
        return await c.post("/api/v1/auth/refresh", headers={"X-Requested-With": "XMLHttpRequest"})
    async with w["device"]() as other:
        return await other.post("/api/v1/auth/refresh", json={"refresh_token": token})


def cookie(c):
    return c.cookies.get("refresh_token")


async def me(c, access):
    return (await c.get("/api/v1/users/me", headers={"Authorization": f"Bearer {access}"})).status_code


@pytest.mark.asyncio
async def test_signing_in_on_another_device_keeps_the_first(world):
    async with world["device"]() as a, world["device"]() as b:
        await login(a, world)
        await login(b, world)
        ra, rb = await refresh(a), await refresh(b)
        assert ra.status_code == 200 and rb.status_code == 200, (ra.text, rb.text)
        assert (await refresh(a)).status_code == 200  # and again, after rotating


@pytest.mark.asyncio
async def test_tabs_refreshing_at_once_share_the_cookie(world):
    async with world["device"]() as a:
        await login(a, world)
        t1 = cookie(a)
        assert (await refresh(a, t1, world)).status_code == 200   # tab 1 rotates t1 -> t2
        assert (await refresh(a, t1, world)).status_code == 200   # tab 2 still had t1: within the grace period


@pytest.mark.asyncio
async def test_reusing_an_old_token_revokes_only_that_session(world, monkeypatch):
    from app.core import redis_client
    monkeypatch.setattr(redis_client, "_RT_GRACE_SECONDS", -1)  # no grace: any older token is reuse
    async with world["device"]() as a, world["device"]() as b:
        access_a = await login(a, world)
        access_b = await login(b, world)
        t1 = cookie(a)
        assert (await refresh(a)).status_code == 200
        stolen = await refresh(a, t1, world)                       # t1 replayed after rotation
        assert stolen.status_code == 401
        assert (await refresh(a)).status_code == 401        # session A is ended…
        assert await me(a, access_a) == 401                 # …with its access tokens
        assert (await refresh(b)).status_code == 200        # B is untouched
        assert await me(b, access_b) == 200


@pytest.mark.asyncio
async def test_logout_ends_this_session_only(world):
    async with world["device"]() as a, world["device"]() as b:
        access_a = await login(a, world)
        access_b = await login(b, world)
        r = await a.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {access_a}"})
        assert r.status_code == 200
        assert await me(a, access_a) == 401
        assert (await refresh(a)).status_code == 401
        assert await me(b, access_b) == 200 and (await refresh(b)).status_code == 200


@pytest.mark.asyncio
async def test_password_change_signs_out_other_devices_only(world):
    async with world["device"]() as a, world["device"]() as b:
        access_a = await login(a, world)
        access_b = await login(b, world)
        r = await a.post("/api/v1/users/me/change-password", headers={"Authorization": f"Bearer {access_a}"},
                         json={"current_password": PASSWORD, "new_password": PASSWORD + "x"})
        assert r.status_code == 200, r.text
        assert await me(b, access_b) == 401 and (await refresh(b)).status_code == 401
        assert await me(a, access_a) == 200 and (await refresh(a)).status_code == 200


@pytest.mark.asyncio
async def test_revoke_all_sessions_ends_every_session(world):
    async with world["device"]() as a, world["device"]() as b:
        access_a = await login(a, world)
        access_b = await login(b, world)
        r = await a.post("/api/v1/users/me/revoke-sessions", headers={"Authorization": f"Bearer {access_a}"})
        assert r.status_code == 200
        assert (await refresh(a)).status_code == 401 and (await refresh(b)).status_code == 401
        assert await me(a, access_a) == 401 and await me(b, access_b) == 401


@pytest.mark.asyncio
async def test_token_from_before_sessions_still_refreshes_once(world):
    """Deploying this doesn't sign anyone out: a refresh token without sid,
    matching the old single key, moves to a session of its own."""
    from app.core.database import AsyncSessionFactory  # noqa: F401
    from app.utils.security import create_refresh_token, hash_token
    from sqlalchemy import select
    from app.models.user import User
    async with Session() as db:
        user = (await db.execute(select(User).where(User.email == world["email"]))).scalar_one()
    legacy = create_refresh_token(user.id)
    world["redis"].kv[f"rt:{user.id}"] = hash_token(legacy)
    async with world["device"]() as a:
        r = await a.post("/api/v1/auth/refresh", json={"refresh_token": legacy})  # a has no cookie yet
        assert r.status_code == 200, r.text
        assert f"rt:{user.id}" not in world["redis"].kv
        assert (await refresh(a)).status_code == 200            # the new session token works
        assert (await refresh(a, legacy, world)).status_code == 401   # the legacy one is spent
