"""Organization O3 (docs/ORG_PLAN.md): an organization's life — invitations
that reach people, … — on real Postgres. Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import select, text, update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def open_limits(w, monkeypatch):
    """The rate limiters need Redis; emails are kept, not sent."""
    from app.api.v1 import orgs
    from app.core import rate_limit
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None
    w.sent = []

    async def keep(to: str, subject: str, html: str) -> bool:
        w.sent.append({"to": to, "subject": subject, "html": html})
        return True
    monkeypatch.setattr(orgs, "send_email", keep)


async def _person(w: World, email: str, verified: bool = True) -> int:
    """Someone with an account at *email*; returns their index."""
    from app.models.user import User
    async with w.factory() as db:
        user = User(email=email, name=f"p{len(w.users)}", tier="pro", credits=100, is_active=True, is_verified=verified)
        db.add(user)
        await db.commit()
    w.users.append(user)
    return len(w.users) - 1


async def _invite(w: World, who: int, email: str, role: str = "member") -> Any:
    w.as_user(who)
    return await w.client.post("/api/v1/orgs/invitations", json={"email": email, "role": role})


def _token(link: str) -> str:
    return link.rsplit("/", 1)[1]


async def test_an_invitation_reaches_its_person_and_its_link_lets_them_join(w):
    from app.models.org_invitation import OrgInvitation
    from app.models.org_member import OrgMember
    org = await w.org(0, [])
    address = f"Lan.{uuid.uuid4().hex[:6]}@Example.com"
    r = await _invite(w, 0, address, "viewer")
    assert r.status_code == 201, r.text
    sent = r.json()["data"]
    assert sent["emailed"] is True and sent["email"] == address.lower() and sent["role"] == "viewer"
    token = _token(sent["link"])
    # Its link went by email; the database keeps only a hash of it.
    assert w.sent[-1]["to"] == address.lower() and sent["link"] in w.sent[-1]["html"]
    async with w.factory() as db:
        stored = (await db.execute(select(OrgInvitation.token).where(OrgInvitation.id == sent["id"]))).scalar_one()
    assert stored == hashlib.sha256(token.encode()).hexdigest() and token not in stored

    # They signed up with the address in other letters' case: it is theirs.
    lan = await _person(w, address.replace("Lan", "LAN"))
    w.as_user(lan)
    seen = (await w.client.get(f"/api/v1/orgs/invitations/by-link/{token}")).json()["data"]
    assert (seen["org_name"], seen["role"], seen["invited_by_name"], seen["for_you"]) == ("o", "viewer", "u0", True)
    assert (await w.client.post(f"/api/v1/orgs/invitations/{token}/accept")).status_code == 200
    async with w.factory() as db:
        role = (await db.execute(select(OrgMember.role).where(
            OrgMember.org_id == org, OrgMember.user_id == w.users[lan].id))).scalar_one()
    assert role == "viewer"
    # Once.
    assert (await w.client.post(f"/api/v1/orgs/invitations/{token}/accept")).status_code == 404


async def test_a_link_is_only_for_the_address_it_was_sent_to(w):
    await w.org(0, [])
    r = await _invite(w, 0, "someone@example.com")
    token = _token(r.json()["data"]["link"])
    w.as_user(1)  # another account, with the link
    seen = (await w.client.get(f"/api/v1/orgs/invitations/by-link/{token}")).json()["data"]
    assert seen["for_you"] is False and "someone@" not in str(seen)
    r = await w.client.post(f"/api/v1/orgs/invitations/{token}/accept")
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "EMAIL_MISMATCH")


async def test_sending_again_makes_a_new_link_and_the_old_one_stops(w):
    await w.org(0, [])
    first = (await _invite(w, 0, "again@example.com")).json()["data"]
    assert (await _invite(w, 0, "Again@example.com")).json()["detail"]["code"] == "INVITE_PENDING"
    w.as_user(0)
    r = await w.client.post(f"/api/v1/orgs/invitations/{first['id']}/resend")
    assert r.status_code == 200
    second = r.json()["data"]
    assert second["link"] != first["link"] and len(w.sent) == 2
    me = await _person(w, "again@example.com")
    w.as_user(me)
    assert (await w.client.get(f"/api/v1/orgs/invitations/by-link/{_token(first['link'])}")).status_code == 404
    assert (await w.client.post(f"/api/v1/orgs/invitations/{_token(second['link'])}/accept")).status_code == 200


async def test_taking_back_an_invitation_only_below_you(w):
    from app.models.org_member import OrgMember
    org = await w.org(0, [1])
    async with w.factory() as db:
        await db.execute(update(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[1].id)
                         .values(role="admin"))
        await db.commit()
    as_admin = (await _invite(w, 0, "boss@example.com", "admin")).json()["data"]
    as_member = (await _invite(w, 0, "dev@example.com", "member")).json()["data"]
    w.as_user(1)  # an admin
    assert (await w.client.delete(f"/api/v1/orgs/invitations/{as_admin['id']}")).status_code == 403
    assert (await w.client.post(f"/api/v1/orgs/invitations/{as_admin['id']}/resend")).status_code == 403
    assert (await w.client.delete(f"/api/v1/orgs/invitations/{as_member['id']}")).status_code == 204
    dev = await _person(w, "dev@example.com")
    w.as_user(dev)
    assert (await w.client.post(f"/api/v1/orgs/invitations/{_token(as_member['link'])}/accept")).status_code == 404
    w.as_user(0)
    listed = (await w.client.get("/api/v1/orgs/invitations")).json()["data"]
    assert [i["email"] for i in listed] == ["boss@example.com"] and listed[0]["invited_by_name"] == "u0"


async def test_invitations_for_you_once_your_address_is_verified(w):
    from app.models.notification import Notification
    await w.org(0, [])
    address = f"{uuid.uuid4().hex[:8]}@example.com"
    unverified = await _person(w, address, verified=False)
    invited = (await _invite(w, 0, address)).json()["data"]
    w.as_user(unverified)
    assert (await w.client.get("/api/v1/orgs/invitations/mine")).json()["data"] == []
    r = await w.client.post(f"/api/v1/orgs/invitations/mine/{invited['id']}/accept")
    assert r.status_code == 404  # anyone can sign up with an address: only its owner verifies it
    async with w.factory() as db:  # and they weren't told in the app
        assert not (await db.execute(select(Notification).where(
            Notification.user_id == w.users[unverified].id))).scalars().all()


async def test_a_verified_person_sees_accepts_or_declines_their_invitations(w):
    from app.models.notification import Notification
    from app.models.org_member import OrgMember
    first = await w.org(0, [])
    second = await w.org(1, [])
    address = f"{uuid.uuid4().hex[:8]}@example.com"
    me = await _person(w, address)
    a = (await _invite(w, 0, address, "member")).json()["data"]
    b = (await _invite(w, 1, address, "viewer")).json()["data"]
    w.as_user(me)
    mine = {i["id"]: i for i in (await w.client.get("/api/v1/orgs/invitations/mine")).json()["data"]}
    assert set(mine) == {a["id"], b["id"]} and mine[b["id"]]["role"] == "viewer"
    async with w.factory() as db:
        told = (await db.execute(select(Notification.title).where(Notification.user_id == w.users[me].id))).scalars().all()
    assert len(told) == 2 and all("invited you" in t for t in told)
    assert (await w.client.post(f"/api/v1/orgs/invitations/mine/{a['id']}/accept")).status_code == 200
    assert (await w.client.delete(f"/api/v1/orgs/invitations/mine/{b['id']}")).status_code == 204
    assert (await w.client.get("/api/v1/orgs/invitations/mine")).json()["data"] == []
    async with w.factory() as db:
        orgs = (await db.execute(select(OrgMember.org_id).where(OrgMember.user_id == w.users[me].id))).scalars().all()
    assert orgs == [first] and second
    # Someone else can't take or decline another's invitation by its id.
    c = (await _invite(w, 0, "third@example.com")).json()["data"]
    assert (await w.client.post(f"/api/v1/orgs/invitations/mine/{c['id']}/accept")).status_code == 404
    assert (await w.client.delete(f"/api/v1/orgs/invitations/mine/{c['id']}")).status_code == 404


async def test_an_expired_invitation_no_longer_opens(w):
    from app.models.org_invitation import OrgInvitation
    await w.org(0, [])
    address = f"{uuid.uuid4().hex[:8]}@example.com"
    sent = (await _invite(w, 0, address)).json()["data"]
    async with w.factory() as db:
        await db.execute(update(OrgInvitation).where(OrgInvitation.id == sent["id"])
                         .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        await db.commit()
    me = await _person(w, address)
    w.as_user(me)
    assert (await w.client.post(f"/api/v1/orgs/invitations/{_token(sent['link'])}/accept")).status_code == 404
    assert (await w.client.get("/api/v1/orgs/invitations/mine")).json()["data"] == []


async def test_the_email_says_who_invited_and_to_what_without_letting_them_write_html(w):
    from app.models.organization import Organization
    org = await w.org(0, [])
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(name="<b>Acme</b>"))
        await db.commit()
    await _invite(w, 0, "x@example.com", "viewer")
    mail = w.sent[-1]
    assert "&lt;b&gt;Acme&lt;/b&gt;" in mail["html"] and "<b>Acme</b>" not in mail["html"]
    assert "u0" in mail["html"] and "viewer" in mail["html"]


async def test_whether_it_was_emailed_is_said(w, monkeypatch):
    from app.api.v1 import orgs

    async def not_configured(*_a: Any, **_kw: Any) -> bool:
        return False
    monkeypatch.setattr(orgs, "send_email", not_configured)
    await w.org(0, [])
    sent = (await _invite(w, 0, "y@example.com")).json()["data"]
    assert sent["emailed"] is False and sent["link"].startswith("http")


async def test_the_activity_log_doesnt_show_who_was_invited(w):
    """Everyone in the organization reads it; email addresses are for its owner and admins."""
    await w.org(0, [1])
    await _invite(w, 0, "private.person@example.com")
    w.as_user(1)
    assert "private.person" not in (await w.client.get("/api/v1/org-activities")).text.lower()


async def test_the_migration_hashes_as_the_app_does(w):
    async with w.factory() as db:
        got = (await db.execute(text("SELECT encode(sha256(convert_to('abc-DEF_1', 'UTF8')), 'hex')"))).scalar_one()
    assert got == hashlib.sha256(b"abc-DEF_1").hexdigest()


async def test_two_accepting_at_once_only_one_joins(w):
    """Two accounts whose addresses differ only in case both match an
    invitation: if both accept at the same moment, only the first joins."""
    from fastapi import HTTPException
    from app.api.v1 import orgs
    from app.models.org_invitation import OrgInvitation
    await w.org(0, [])
    local = uuid.uuid4().hex[:8]
    sent = (await _invite(w, 0, f"{local}@example.com")).json()["data"]
    first, second = await _person(w, f"{local}@example.com"), await _person(w, f"{local.upper()}@example.com")
    async with w.factory() as db:
        seen_by_second = await db.get(OrgInvitation, sent["id"])  # read before the first accepts
    w.as_user(first)
    assert (await w.client.post(f"/api/v1/orgs/invitations/{_token(sent['link'])}/accept")).status_code == 200
    async with w.factory() as db:
        with pytest.raises(HTTPException) as caught:
            await orgs._join(db, seen_by_second, await db.merge(w.users[second]))
    assert caught.value.status_code == 404


async def test_someone_already_in_is_not_invited_again_whatever_the_case(w):
    from app.models.org_member import OrgMember
    org = await w.org(0, [])
    local = uuid.uuid4().hex[:8]
    member = await _person(w, f"{local}@example.com")
    async with w.factory() as db:
        db.add(OrgMember(org_id=org, user_id=w.users[member].id, role="member"))
        await db.commit()
    r = await _invite(w, 0, f"{local.upper()}@Example.com")
    assert (r.status_code, r.json()["error"]["code"] if "error" in r.json() else r.json()["detail"]["code"]) == (
        409, "ALREADY_MEMBER")
