"""One account per email address, whatever its letters' case (docs/ORG_PLAN.md
§9.3 L3): signing up, signing in and asking for a password reset go by the
address in lower case; the database refuses one that isn't."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from tests.test_auth_sessions import PASSWORD, Session, _tables, world  # noqa: F401 — fixtures

pytestmark = pytest.mark.asyncio


async def test_an_address_is_one_account_whatever_its_case(world):
    from app.models.user import User
    local = uuid.uuid4().hex[:8]
    async with world["device"]() as c:
        r = await c.post("/api/v1/auth/register", json={"email": f"Lan.{local}@Example.com", "password": PASSWORD})
        assert r.status_code == 201, r.text
        again = await c.post("/api/v1/auth/register", json={"email": f"lan.{local}@example.com", "password": PASSWORD})
        assert again.status_code in (400, 409), again.text  # the same address: already registered
        r = await c.post("/api/v1/auth/login", json={"email": f"LAN.{local}@EXAMPLE.COM", "password": PASSWORD})
        assert r.status_code == 200, r.text
    async with Session() as db:
        stored = (await db.execute(select(User.email).where(User.email.like(f"%{local}%")))).scalars().all()
    assert stored == [f"lan.{local}@example.com"]


async def test_signing_in_with_the_case_typed_differently(world):
    async with world["device"]() as c:
        r = await c.post("/api/v1/auth/login", json={"email": world["email"].upper(), "password": PASSWORD})
    assert r.status_code == 200, r.text


async def test_the_database_refuses_an_address_not_in_lower_case(world):
    from app.models.user import User
    async with Session() as db:
        db.add(User(email=f"Upper{uuid.uuid4().hex[:6]}@example.com", name="x", tier="free", credits=0,
                    is_active=True, is_verified=True))
        with pytest.raises(IntegrityError):
            await db.commit()


async def test_oauth_sign_in_matches_the_address_whatever_its_case(world, monkeypatch):
    from app.api.v1 import auth
    from app.models.user import User
    async with Session() as db:
        user = await auth._oauth_upsert_user(db, provider="google", provider_id=uuid.uuid4().hex,
                                             email=world["email"].upper(), name="G", avatar_url=None)
        same = (await db.execute(select(User.id).where(User.email == world["email"]))).scalar_one()
    assert user.id == same  # linked to the existing account, not a second one
