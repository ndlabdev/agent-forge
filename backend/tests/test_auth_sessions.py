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

    async def eval(self, script, numkeys, *args):
        """The refresh compare-and-rotate script (redis_client._ROTATE_SCRIPT)."""
        key, index, presented, new, now, _ttl, sid, sealed = args
        h = self.h.setdefault(key, {})
        if h.get("cur") != presented:
            return 0
        h.update({"cur": new, "prev": presented, "rot": now, "next": sealed})
        self.sets.setdefault(index, set()).add(sid)
        return 1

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
    import app.models  # noqa: F401
    import app.api.v1  # noqa: F401 — loads models only routers import (oauth_accounts…)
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


# ── /auth/refresh rate limits: per session, generous per IP, tight for bad tokens ──


@pytest_asyncio.fixture
async def limited(world, monkeypatch):
    """world with a working in-memory limiter (the real one needs Redis Lua)."""
    from fastapi import HTTPException
    from app.core import rate_limit
    counts: dict[str, int] = {}

    async def fake_limit(key, limit, window_seconds):
        counts[key] = counts.get(key, 0) + 1
        if counts[key] > limit:
            raise HTTPException(429, headers={"Retry-After": "30"},
                                detail={"status": "error", "error": {"code": "RATE_LIMIT_EXCEEDED", "message": "x"}})
    monkeypatch.setattr(rate_limit, "check_rate_limit", fake_limit)
    world["counts"] = counts
    return world


@pytest.mark.asyncio
async def test_many_reloads_of_one_session_stay_signed_in(limited):
    async with limited["device"]() as a:
        await login(a, limited)
        for _ in range(30):  # the old limit (10 per IP) logged the user out here
            assert (await refresh(a)).status_code == 200


@pytest.mark.asyncio
async def test_session_limit_is_per_session_not_per_address(limited):
    from app.core.rate_limit import REFRESH_SESSION_LIMIT
    async with limited["device"]() as a, limited["device"]() as b:
        await login(a, limited)
        await login(b, limited)  # same address (testclient), another session
        for _ in range(REFRESH_SESSION_LIMIT):
            assert (await refresh(a)).status_code == 200
        r = await refresh(a)
        assert r.status_code == 429 and r.headers["Retry-After"] == "30"
        assert (await refresh(b)).status_code == 200


@pytest.mark.asyncio
async def test_invalid_tokens_get_a_tight_budget(limited):
    from app.core.rate_limit import REFRESH_BAD_TOKEN_LIMIT
    async with limited["device"]() as c:
        for _ in range(REFRESH_BAD_TOKEN_LIMIT):
            r = await c.post("/api/v1/auth/refresh", json={"refresh_token": "not.a.jwt"})
            assert r.status_code == 401
        r = await c.post("/api/v1/auth/refresh", json={"refresh_token": "not.a.jwt"})
        assert r.status_code == 429
        assert not any(k.startswith("rl:refresh:sid:") for k in limited["counts"])


@pytest.mark.asyncio
async def test_access_token_used_as_refresh_counts_as_bad(limited):
    async with limited["device"]() as a:
        access = await login(a, limited)
        r = await refresh(a, token=access, w=limited)
        assert r.status_code == 401
        assert sum(v for k, v in limited["counts"].items() if k.startswith("rl:refresh:bad:")) == 1


@pytest.mark.asyncio
async def test_no_cookie_is_401_and_not_counted_as_scanning(limited):
    async with limited["device"]() as c:
        for _ in range(40):  # logged-out visitors opening pages
            r = await c.post("/api/v1/auth/refresh", headers={"X-Requested-With": "XMLHttpRequest"})
            assert r.status_code == 401
        assert not any(k.startswith("rl:refresh:bad:") for k in limited["counts"])


@pytest.mark.asyncio
async def test_per_address_ceiling_still_applies(limited, monkeypatch):
    from app.core import rate_limit
    monkeypatch.setattr(rate_limit, "REFRESH_IP_LIMIT", 3)
    async with limited["device"]() as a:
        await login(a, limited)
        assert [(await refresh(a)).status_code for _ in range(4)] == [200, 200, 200, 429]


# ── trusted proxies (CIDR) and list settings ──


def _req(client_ip, xff=None):
    from types import SimpleNamespace
    return SimpleNamespace(client=SimpleNamespace(host=client_ip),
                           headers={"X-Forwarded-For": xff} if xff else {})


def test_trusted_proxies_accept_cidr(monkeypatch):
    from app.core import rate_limit
    monkeypatch.setattr(rate_limit.settings, "TRUSTED_PROXIES", ["127.0.0.1", "::1", "172.28.0.0/24"])
    rate_limit._trusted_networks.cache_clear()
    try:
        # Caddy at a random address of the app network → the real client counts.
        assert rate_limit._get_client_ip(_req("172.28.0.7", "203.0.113.9")) == "203.0.113.9"
        # A spoofed chain: only trusted hops are peeled off from the right.
        assert rate_limit._get_client_ip(_req("172.28.0.7", "1.1.1.1, 203.0.113.9")) == "203.0.113.9"
        # Not from the trusted range → XFF ignored.
        assert rate_limit._get_client_ip(_req("198.51.100.4", "203.0.113.9")) == "198.51.100.4"
        assert rate_limit._get_client_ip(_req("172.29.0.7", "203.0.113.9")) == "172.29.0.7"
    finally:
        rate_limit._trusted_networks.cache_clear()


def test_untrusted_private_proxy_is_warned_once(monkeypatch, caplog):
    import logging
    from app.core import rate_limit
    rate_limit._trusted_networks.cache_clear()
    rate_limit._warned_proxies.discard("172.31.5.5")
    with caplog.at_level(logging.WARNING, logger="app.core.rate_limit"):
        for _ in range(3):
            rate_limit._get_client_ip(_req("172.31.5.5", "203.0.113.9"))
        rate_limit._get_client_ip(_req("8.8.8.8", "203.0.113.9"))  # public: someone's own XFF, no warning
    assert sum("untrusted_proxy addr=172.31.5.5" in r.message for r in caplog.records) == 1
    assert not any("8.8.8.8" in r.message for r in caplog.records)


@pytest.mark.parametrize("raw, expected", [
    ("127.0.0.1,::1,172.28.0.0/24", ["127.0.0.1", "::1", "172.28.0.0/24"]),
    (" 10.0.0.1 , 10.0.0.2 ", ["10.0.0.1", "10.0.0.2"]),
    ('["127.0.0.1", "10.0.0.0/8"]', ["127.0.0.1", "10.0.0.0/8"]),
])
def test_list_settings_from_env(monkeypatch, raw, expected):
    from app.config import Settings
    monkeypatch.setenv("TRUSTED_PROXIES", raw)
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://a.example, https://b.example")
    s = Settings()
    assert s.TRUSTED_PROXIES == expected
    assert s.ALLOWED_ORIGINS == ["https://a.example", "https://b.example"]


@pytest.mark.asyncio
async def test_tabs_refreshing_at_once_keep_the_session(world):
    """Five tabs reload together with the same cookie: one rotates, the rest
    (holding the now-previous token) get access tokens without rotating
    again — nothing reads as reuse, nobody is logged out."""
    import asyncio
    async with world["device"]() as a:
        await login(a, world)
        token = cookie(a)
        results = await asyncio.gather(refresh(a), *[refresh(a, token=token, w=world) for _ in range(4)])
        assert [r.status_code for r in results] == [200] * 5
        issued = {r.cookies.get("refresh_token") for r in results}
        assert len(issued) == 1 and None not in issued  # all five got the same new token
        for _ in range(3):
            assert (await refresh(a)).status_code == 200  # the session lives on


@pytest.mark.asyncio
async def test_aborted_refresh_response_doesnt_end_the_session(world):
    """The browser presents the old token again because it never received the
    response with the new cookie (a reload aborted it): it gets that same new
    token, so the next refresh is a normal one."""
    async with world["device"]() as a:
        await login(a, world)
        old = cookie(a)
        lost = (await refresh(a, token=old, w=world)).cookies["refresh_token"]  # response "lost"
        again = await refresh(a, token=old, w=world)
        assert again.status_code == 200 and again.cookies["refresh_token"] == lost
        nxt = await refresh(a, token=lost, w=world)
        assert nxt.status_code == 200 and nxt.cookies["refresh_token"] != lost


@pytest.mark.asyncio
async def test_old_token_after_grace_is_still_reuse(world, monkeypatch):
    """Outside the grace window the previous token is a reuse: the session ends (theft protection kept)."""
    from app.core import redis_client
    async with world["device"]() as a:
        await login(a, world)
        old = cookie(a)
        new = (await refresh(a, token=old, w=world)).cookies["refresh_token"]
        monkeypatch.setattr(redis_client, "_RT_GRACE_SECONDS", -1)
        assert (await refresh(a, token=old, w=world)).status_code == 401
        assert (await refresh(a, token=new, w=world)).status_code == 401  # whole session revoked


def test_seal_is_bound_to_its_session():
    from app.utils.crypto import seal, unseal
    box = seal("token-123", "sid-a")
    assert unseal(box, "sid-a") == "token-123"
    assert unseal(box, "sid-b") is None
    assert unseal("garbage", "sid-a") is None


@pytest.mark.asyncio
async def test_lost_rotation_race_doesnt_rotate_twice(world, monkeypatch):
    """Two requests both read the token as current; only one may rotate."""
    from app.core import redis_client
    async with world["device"]() as a:
        await login(a, world)
        token = cookie(a)
        real_check = redis_client.check_refresh_token

        async def stale_check(*args):  # both see "current" before either writes
            return "current"
        monkeypatch.setattr("app.api.v1.auth.check_refresh_token", stale_check)
        r1 = await refresh(a, token=token, w=world)
        r2 = await refresh(a, token=token, w=world)
        monkeypatch.setattr("app.api.v1.auth.check_refresh_token", real_check)
        assert r1.status_code == r2.status_code == 200
        assert r1.cookies["refresh_token"] == r2.cookies["refresh_token"]  # one rotation, handed to both
        newest = r1.cookies["refresh_token"]
        assert (await refresh(a, token=newest, w=world)).status_code == 200


# ── Settings › Security: where you're signed in (docs/SETTINGS_PLAN.md S1) ──

def _auth(access):
    return {"Authorization": f"Bearer {access}"}


async def sessions(c, access):
    r = await c.get("/api/v1/users/me/sessions", headers=_auth(access))
    assert r.status_code == 200, r.text
    return r.json()["data"]


@pytest.mark.asyncio
async def test_sessions_list_each_device_this_one_first(world):
    async with world["device"]() as a, world["device"]() as b:
        a.headers["user-agent"] = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                                   "(KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36")
        access_a = await login(a, world)
        await login(b, world)
        listed = await sessions(a, access_a)
        assert len(listed) == 2
        assert listed[0]["current"] is True and listed[0]["device"] == "Chrome on macOS"
        assert listed[1]["current"] is False and listed[1]["device"].startswith("python-httpx")
        assert all(s["signed_in_at"] and s["last_active_at"] and s["ip"] for s in listed)
        # The sid itself never leaves the server.
        raw = set(world["redis"].sets[next(k for k in world["redis"].sets if k.startswith("rts:"))])
        assert not {s["id"] for s in listed} & raw


async def sign_out(c, access, ids):
    return await c.post("/api/v1/users/me/sessions/sign-out", headers=_auth(access), json={"ids": ids})


@pytest.mark.asyncio
async def test_signing_out_some_devices_ends_only_those(world):
    async with world["device"]() as a, world["device"]() as b, world["device"]() as c, world["device"]() as d:
        access_a = await login(a, world)
        access_b = await login(b, world)
        access_c = await login(c, world)
        access_d = await login(d, world)
        mine = next(s for s in await sessions(a, access_a) if s["current"])
        # Not this one: that is Log out.
        r = await sign_out(a, access_a, [mine["id"]])
        assert r.status_code == 400 and r.json()["detail"]["code"] == "CURRENT_SESSION"
        b_id = next(s for s in await sessions(b, access_b) if s["current"])["id"]
        c_id = next(s for s in await sessions(c, access_c) if s["current"])["id"]
        # B and C together (one browser signed in twice); this one in the list is skipped.
        r = await sign_out(a, access_a, [b_id, c_id, mine["id"]])
        assert r.status_code == 200 and r.json()["data"]["signed_out"] == 2, r.text
        for dev, acc in ((b, access_b), (c, access_c)):
            assert await me(dev, acc) == 401 and (await refresh(dev)).status_code == 401
        assert await me(a, access_a) == 200 and await me(d, access_d) == 200
        assert len(await sessions(a, access_a)) == 2
        # Gone already, or never yours: 404.
        assert (await sign_out(a, access_a, [b_id])).status_code == 404
        assert (await sign_out(a, access_a, ["not-a-session"])).status_code == 404
        assert (await sign_out(a, access_a, [])).status_code == 422


@pytest.mark.asyncio
async def test_sign_out_other_devices_keeps_this_one(world):
    async with world["device"]() as a, world["device"]() as b:
        access_a = await login(a, world)
        access_b = await login(b, world)
        r = await a.post("/api/v1/users/me/revoke-sessions?others_only=true", headers=_auth(access_a))
        assert r.status_code == 200, r.text
        assert await me(b, access_b) == 401 and (await refresh(b)).status_code == 401
        assert await me(a, access_a) == 200 and (await refresh(a)).status_code == 200
        assert [s["current"] for s in await sessions(a, access_a)] == [True]


@pytest.mark.asyncio
async def test_sessions_from_before_devices_were_kept_are_listed_without_one(world):
    async with world["device"]() as a:
        access_a = await login(a, world)
        for h in world["redis"].h.values():  # as stored before S1
            for f in ("ua", "ip", "at"):
                h.pop(f, None)
        listed = await sessions(a, access_a)
        assert listed[0]["device"] is None and listed[0]["signed_in_at"] is None and listed[0]["current"]


@pytest.mark.asyncio
async def test_sessions_of_someone_else_are_not_yours(world):
    from app.models.user import User
    from app.utils.security import hash_password
    other = f"{uuid.uuid4().hex[:8]}@example.com"
    async with Session() as db:
        db.add(User(email=other, name="O", tier="pro", credits=10, is_active=True, is_verified=True,
                    password_hash=hash_password(PASSWORD)))
        await db.commit()
    async with world["device"]() as a, world["device"]() as o:
        access_a = await login(a, world)
        r = await o.post("/api/v1/auth/login", json={"email": other, "password": PASSWORD})
        access_o = r.json()["data"]["access_token"]
        theirs = (await sessions(o, access_o))[0]["id"]
        assert len(await sessions(a, access_a)) == 1
        assert (await sign_out(a, access_a, [theirs])).status_code == 404
        assert await me(o, access_o) == 200
