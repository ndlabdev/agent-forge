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

    # Invited in other letters' case than their account's (kept in lower case): it is theirs.
    lan = await _person(w, address.lower())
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
    """The same person accepts twice at the same moment (a double click, two
    tabs): the second, which had read the invitation as pending and found them
    not yet a member, doesn't add them a second time."""
    from fastapi import HTTPException
    from sqlalchemy import delete
    from app.api.v1 import orgs
    from app.models.org_invitation import OrgInvitation
    from app.models.org_member import OrgMember
    org = await w.org(0, [])
    address = f"{uuid.uuid4().hex[:8]}@example.com"
    sent = (await _invite(w, 0, address)).json()["data"]
    me = await _person(w, address)
    async with w.factory() as db:
        seen_by_second = await db.get(OrgInvitation, sent["id"])  # read before the first accepts
    w.as_user(me)
    assert (await w.client.post(f"/api/v1/orgs/invitations/{_token(sent['link'])}/accept")).status_code == 200
    async with w.factory() as db:  # as the second saw it: not yet a member
        await db.execute(delete(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[me].id))
        await db.commit()
    async with w.factory() as db:
        with pytest.raises(HTTPException) as caught:
            await orgs._join(db, seen_by_second, await db.merge(w.users[me]))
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


# ── Handing an organization over (F21) ───────────────────────


async def _make(w: World, org: str, who: int, role: str) -> None:
    from app.models.org_member import OrgMember
    async with w.factory() as db:
        await db.execute(update(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[who].id)
                         .values(role=role))
        await db.commit()


async def _transfer(w: World, who: int, to: int, confirmation: str = "o", password: str | None = None) -> Any:
    w.as_user(who)
    return await w.client.post("/api/v1/orgs/transfer", json={
        "user_id": w.users[to].id, "confirmation": confirmation, "password": password})


async def test_the_owner_hands_the_organization_over_to_an_admin_and_stays_as_one(w):
    from app.models.notification import Notification
    from app.models.org_member import OrgMember
    from app.models.organization import Organization
    org = await w.org(0, [1, 2])
    await _make(w, org, 1, "admin")
    r = await _transfer(w, 0, 1)
    assert r.status_code == 200, r.text
    async with w.factory() as db:
        assert (await db.get(Organization, org)).owner_id == w.users[1].id
        roles = dict((await db.execute(select(OrgMember.user_id, OrgMember.role).where(OrgMember.org_id == org))).all())
        told = (await db.execute(select(Notification.title).where(Notification.user_id == w.users[1].id))).scalars().all()
    assert (roles[w.users[0].id], roles[w.users[1].id], roles[w.users[2].id]) == ("admin", "owner", "member")
    assert told == ["You now own o"]
    # The new owner does what only an owner does; the one before can't any more.
    assert (await _transfer(w, 0, 1)).status_code == 403
    w.as_user(1)
    assert (await w.client.get("/api/v1/orgs/current")).json()["data"]["role"] == "owner"
    # And the one before may now leave.
    w.as_user(0)
    assert (await w.client.post("/api/v1/orgs/leave")).status_code == 200


async def test_only_to_an_admin_of_it(w):
    org = await w.org(0, [1])
    r = await _transfer(w, 0, 1)  # a member
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "ADMIN_REQUIRED")
    r = await _transfer(w, 0, 2)  # not in it
    assert (r.status_code, r.json()["detail"]["code"]) == (404, "MEMBER_NOT_FOUND")
    await _make(w, org, 1, "admin")
    assert (await _transfer(w, 1, 1)).status_code == 403  # an admin can't take it


async def test_confirmed_by_its_name_and_the_password(w):
    from app.models.user import User
    from app.utils.security import hash_password
    org = await w.org(0, [1])
    await _make(w, org, 1, "admin")
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(password_hash=hash_password("right-pass-1")))
        await db.commit()
    w.users[0].password_hash = hash_password("right-pass-1")
    r = await _transfer(w, 0, 1, confirmation="O", password="right-pass-1")
    assert r.json()["detail"]["code"] == "CONFIRMATION_MISMATCH"
    r = await _transfer(w, 0, 1, password="wrong")
    assert r.json()["detail"]["code"] == "INVALID_PASSWORD"
    r = await _transfer(w, 0, 1)
    assert r.json()["detail"]["code"] == "INVALID_PASSWORD"
    assert (await _transfer(w, 0, 1, password="right-pass-1")).status_code == 200


async def test_its_invoices_go_to_the_new_owner(w, monkeypatch):
    import stripe
    from app.api.v1 import orgs
    from app.models.organization import Organization
    org = await w.org(0, [1])
    await _make(w, org, 1, "admin")
    customer = f"cus_{uuid.uuid4().hex[:12]}"
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(stripe_customer_id=customer))
        await db.commit()
    calls = []
    monkeypatch.setattr(stripe.Customer, "modify", lambda cid, **kw: calls.append((cid, kw["email"])))
    settings = orgs.get_settings()
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_x")
    assert (await _transfer(w, 0, 1)).status_code == 200
    assert calls == [(customer, w.users[1].email)]


async def test_the_roles_table_says_the_owner_hands_it_over(w):
    w.as_user(0)
    roles = {r["name"]: r["capabilities"] for r in (await w.client.get("/api/v1/orgs/roles")).json()["data"]["roles"]}
    assert "Hand the organization over to an admin" in roles["owner"]


async def test_two_hand_overs_at_once_make_one_owner(w):
    """The owner sends two at the same moment: the second finds it no longer theirs."""
    from fastapi import HTTPException
    from app.api.v1 import orgs
    from app.models.org_member import OrgMember
    from app.models.organization import Organization
    from app.schemas.org import TransferOwnershipRequest
    org = await w.org(0, [1, 2])
    await _make(w, org, 1, "admin")
    await _make(w, org, 2, "admin")
    async with w.factory() as db:  # what the second one saw: still the owner
        owner = await db.merge(w.users[0])
        seen = (owner, (await db.execute(select(OrgMember).where(
            OrgMember.org_id == org, OrgMember.user_id == owner.id))).scalar_one(), await db.get(Organization, org))
    assert (await _transfer(w, 0, 1)).status_code == 200
    async with w.factory() as db:
        with pytest.raises(HTTPException) as caught:
            await orgs.transfer_ownership(TransferOwnershipRequest(user_id=w.users[2].id, confirmation="o"),
                                          seen, db, None)
    assert caught.value.status_code == 403
    async with w.factory() as db:
        owners = (await db.execute(select(OrgMember.user_id).where(
            OrgMember.org_id == org, OrgMember.role == "owner"))).scalars().all()
    assert owners == [w.users[1].id]


# ── Deleting an organization (F22) ───────────────────────────


async def _delete(w: World, who: int, confirmation: str = "o", password: str | None = None) -> Any:
    w.as_user(who)
    return await w.client.request("DELETE", "/api/v1/orgs", json={"confirmation": confirmation, "password": password})


async def _subscribed(w: World, org: str, status: str = "active") -> str:
    from app.models.organization import Organization
    sub = f"sub_{uuid.uuid4().hex[:12]}"
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(
            stripe_subscription_id=sub, subscription_status=status, tier="business", credits=1234))
        await db.commit()
    return sub


def _stripe(monkeypatch, cancel=None, retrieve=None) -> list:
    import stripe
    from app.api.v1 import orgs
    calls: list = []

    def do_cancel(sub_id, **_kw):
        calls.append(sub_id)
        if cancel:
            raise cancel
    monkeypatch.setattr(stripe.Subscription, "cancel", do_cancel)
    if retrieve is not None:
        monkeypatch.setattr(stripe.Subscription, "retrieve", lambda *_a, **_kw: retrieve)
    monkeypatch.setattr(orgs.get_settings(), "STRIPE_SECRET_KEY", "sk_test_x")
    return calls


async def test_the_owner_reads_what_deleting_ends_first(w):
    from app.models.agent_schedule import AgentSchedule
    org = await w.org(0, [1])
    await _subscribed(w, org)
    agent = await w.agent(owner=0, org_id=org)
    async with w.factory() as db:
        db.add(AgentSchedule(agent_id=agent, user_id=w.users[1].id, name="s", cron_expression="0 9 * * *",
                             task_description="t", is_active=True))
        await db.commit()
    await _invite(w, 0, "later@example.com")
    w.as_user(0)
    d = (await w.client.get("/api/v1/orgs/delete-preview")).json()["data"]
    assert (d["credits"], d["subscription_active"], d["members"], d["agents"], d["unattended"], d["pending_invitations"]) \
        == (1234, True, 2, 1, 1, 1)
    w.as_user(1)
    assert (await w.client.get("/api/v1/orgs/delete-preview")).status_code == 403  # the owner's to read


async def test_deleting_cancels_its_subscription_and_stops_what_ran_by_itself(w, monkeypatch):
    from app.models.agent import Agent
    from app.models.agent_schedule import AgentSchedule
    from app.models.notification import Notification
    from app.models.org_invitation import OrgInvitation
    from app.models.org_member import OrgMember
    from app.models.organization import Organization
    org = await w.org(0, [1])
    sub = await _subscribed(w, org)
    agent = await w.agent(owner=1, org_id=org)
    async with w.factory() as db:
        db.add(AgentSchedule(agent_id=agent, user_id=w.users[1].id, name="s", cron_expression="0 9 * * *",
                             task_description="t", is_active=True))
        await db.commit()
    await _invite(w, 0, "later@example.com")
    calls = _stripe(monkeypatch)
    assert (await _delete(w, 0, confirmation="wrong")).json()["detail"]["code"] == "CONFIRMATION_MISMATCH"
    assert calls == []
    r = await _delete(w, 0)
    assert r.status_code == 204, r.text
    assert calls == [sub]
    async with w.factory() as db:
        o = await db.get(Organization, org)
        assert (o.is_active, o.subscription_status) == (False, "canceled")
        assert (await db.get(Agent, agent)).is_active is False
        schedule = (await db.execute(select(AgentSchedule).where(AgentSchedule.agent_id == agent))).scalar_one()
        assert schedule.is_active is False and schedule.paused_reason
        assert not (await db.execute(select(OrgMember).where(OrgMember.org_id == org))).scalars().all()
        assert not (await db.execute(select(OrgInvitation).where(OrgInvitation.org_id == org))).scalars().all()
        told = (await db.execute(select(Notification.title).where(Notification.user_id == w.users[1].id))).scalars().all()
    assert told == ["o was deleted"]


async def test_nothing_is_deleted_while_it_would_still_be_billed(w, monkeypatch):
    import stripe
    from app.models.organization import Organization
    org = await w.org(0, [])
    await _subscribed(w, org)
    _stripe(monkeypatch, cancel=stripe.APIConnectionError("down"))
    r = await _delete(w, 0)
    assert (r.status_code, r.json()["detail"]["code"]) == (502, "BILLING_CANCEL_FAILED")
    async with w.factory() as db:
        assert (await db.get(Organization, org)).is_active is True
    # Nor without a way to reach Stripe.
    from app.api.v1 import orgs
    monkeypatch.setattr(orgs.get_settings(), "STRIPE_SECRET_KEY", "")
    assert (await _delete(w, 0)).json()["detail"]["code"] == "BILLING_UNAVAILABLE"


async def test_a_subscription_already_cancelled_doesnt_hold_it_back(w, monkeypatch):
    import stripe
    from types import SimpleNamespace
    from app.models.organization import Organization
    org = await w.org(0, [])
    await _subscribed(w, org)
    _stripe(monkeypatch, cancel=stripe.InvalidRequestError("already canceled", "id"),
            retrieve=SimpleNamespace(status="canceled"))
    assert (await _delete(w, 0)).status_code == 204
    async with w.factory() as db:
        assert (await db.get(Organization, org)).is_active is False


async def test_an_unpaid_organization_is_deleted_without_stripe(w):
    from app.models.organization import Organization
    org = await w.org(0, [])
    assert (await _delete(w, 0)).status_code == 204
    async with w.factory() as db:
        assert (await db.get(Organization, org)).is_active is False


async def test_only_its_owner_deletes_it(w):
    from app.models.organization import Organization
    org = await w.org(0, [1])
    await _make(w, org, 1, "admin")
    assert (await _delete(w, 1)).status_code == 403
    async with w.factory() as db:
        assert (await db.get(Organization, org)).is_active is True


# ── Whose runs someone sees (F23) ────────────────────────────


async def _run_of(w: World, agent: str, who: int, with_artifact: bool = False) -> str:
    from app.models.artifact import Artifact
    from app.models.run import Run
    async with w.factory() as db:
        run = Run(agent_id=agent, user_id=w.users[who].id, task=f"task of {who}", status="success", result="r")
        db.add(run)
        await db.flush()
        if with_artifact:
            db.add(Artifact(root_id=str(uuid.uuid4()), run_id=run.id, user_id=w.users[who].id, agent_id=agent,
                            type="chart", title="t", spec={}))
        await db.commit()
        return run.id


async def _sees(w: World, who: int, run_id: str) -> bool:
    w.as_user(who)
    return (await w.client.get(f"/api/v1/runs/{run_id}")).status_code == 200


async def test_who_left_no_longer_sees_what_they_ran_on_its_agents_its_admins_do(w):
    org = await w.org(0, [1])
    agent = await w.agent(owner=0, org_id=org)
    await w.assign(org, agent, 1)
    mine = await w.agent(owner=1)  # their personal agent
    on_org, on_mine = await _run_of(w, agent, 1, with_artifact=True), await _run_of(w, mine, 1)
    assert await _sees(w, 1, on_org) and await _sees(w, 1, on_mine)
    w.as_user(1)
    assert (await w.client.post("/api/v1/orgs/leave")).status_code == 200
    assert not await _sees(w, 1, on_org)  # the organization's
    assert await _sees(w, 1, on_mine)  # theirs
    listed = {r["id"] for r in (await w.client.get("/api/v1/runs")).json()["data"]}
    assert on_mine in listed and on_org not in listed
    assert (await w.client.get("/api/v1/artifacts", params={"run_id": on_org})).json()["data"] == []
    # Its owner still sees it, and whose it was.
    w.as_user(0)
    d = (await w.client.get(f"/api/v1/runs/{on_org}")).json()["data"]
    assert d["run_by"] == "u1"
    assert len((await w.client.get("/api/v1/artifacts", params={"run_id": on_org})).json()["data"]) == 1


async def test_whoever_manages_an_agent_sees_everyones_runs_on_it_others_only_their_own(w):
    from app.models.agent_assignment import AgentAssignment
    org = await w.org(0, [1, 2])
    agent = await w.agent(owner=0, org_id=org)
    async with w.factory() as db:
        db.add_all([AgentAssignment(org_id=org, agent_id=agent, user_id=w.users[1].id, level="manage"),
                    AgentAssignment(org_id=org, agent_id=agent, user_id=w.users[2].id, level="use")])
        await db.commit()
    theirs = await _run_of(w, agent, 2)
    owners = await _run_of(w, agent, 0)
    assert await _sees(w, 1, theirs) and await _sees(w, 1, owners)  # manages it
    assert not await _sees(w, 2, owners) and await _sees(w, 2, theirs)  # uses it
    w.as_user(1)
    everyone = (await w.client.get("/api/v1/runs", params={"agent_id": agent, "everyone": True})).json()["data"]
    assert {r["id"] for r in everyone} == {theirs, owners}
    assert {r["run_by"] for r in everyone} == {"u2", "u0"}
    assert (await w.client.get("/api/v1/runs", params={"agent_id": agent})).json()["data"] == []  # their own: none
    w.as_user(2)
    r = await w.client.get("/api/v1/runs", params={"agent_id": agent, "everyone": True})
    assert r.status_code == 403
    # Seeing isn't changing: one who manages it doesn't rate or rerun another's run.
    w.as_user(1)
    assert (await w.client.patch(f"/api/v1/runs/{theirs}/rating", json={"rating": 1})).status_code == 404
    assert (await w.client.post(f"/api/v1/runs/{theirs}/rerun")).status_code == 404


async def test_a_share_taken_back_hides_what_they_ran_on_it(w):
    org = await w.org(0, [1])
    agent = await w.agent(owner=0, org_id=org)
    await w.assign(org, agent, 1)
    run = await _run_of(w, agent, 1)
    assert await _sees(w, 1, run)
    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/orgs/agents/{agent}/assign/{w.users[1].id}")).status_code == 204
    assert not await _sees(w, 1, run)


async def test_who_left_no_longer_reads_their_chats_on_its_agents(w):
    from app.models.chat import ChatSession
    org = await w.org(0, [1])
    agent = await w.agent(owner=0, org_id=org)
    await w.assign(org, agent, 1)
    async with w.factory() as db:
        session = ChatSession(agent_id=agent, user_id=w.users[1].id, title="c")
        db.add(session)
        await db.commit()
        session_id = session.id
    w.as_user(1)
    assert (await w.client.get(f"/api/v1/chat/sessions/{session_id}")).status_code == 200
    assert (await w.client.post("/api/v1/orgs/leave")).status_code == 200
    assert (await w.client.get(f"/api/v1/chat/sessions/{session_id}")).status_code == 404


async def test_the_organizations_owner_forgets_someone_on_request_without_reading_it(w, monkeypatch):
    from app.api.v1 import memories
    from app.core import memory
    from app.models.agent_memory import AgentMemory
    from app.models.notification import Notification

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(memories, "check_rate_limit", no_limit)
    org = await w.org(0, [1, 2])
    await _make(w, org, 1, "admin")
    agent = await w.agent(owner=0, org_id=org)
    member_key = memory.subject_of_signed_in(agent, w.users[2].id)
    async with w.factory() as db:
        db.add(AgentMemory(agent_id=agent, content="Member's salary is 5000", kind="person", subject_key=member_key,
                           subject_label="u2", source="run", memory_type="person"))
        await db.commit()
    w.as_user(0)
    people = (await w.client.get(f"/api/v1/agents/{agent}/memories/people")).json()["data"]
    assert [(p["subject_key"], p["facts"], p["can_read"]) for p in people] == [(member_key, 1, False)]
    r = await w.client.get(f"/api/v1/agents/{agent}/memories", params={"kind": "person", "subject": member_key})
    assert r.status_code == 404 and "salary" not in r.text  # never read
    w.as_user(1)  # an admin: neither sees nor forgets others
    assert (await w.client.get(f"/api/v1/agents/{agent}/memories/people")).json()["data"] == []
    assert (await w.client.delete(f"/api/v1/agents/{agent}/memories/people/{member_key}")).status_code == 404
    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/agents/{agent}/memories/people/{member_key}")).status_code == 204
    async with w.factory() as db:
        assert not (await db.execute(select(AgentMemory).where(AgentMemory.agent_id == agent))).scalars().all()
        told = (await db.execute(select(Notification.title).where(Notification.user_id == w.users[2].id))).scalars().all()
    assert len(told) == 1 and "forgot what it knew about you" in told[0]


# ── API keys of one space (O3e) ──────────────────────────────


@pytest.fixture()
def real_keys(w, monkeypatch):
    """Requests with X-API-Key go through the real key check (not the test sign-in)."""
    from app.api import deps
    from app.core import key_scope
    app = w.client._transport.app
    app.dependency_overrides.pop(deps.get_current_user_or_api_key, None)
    monkeypatch.setattr(deps, "AsyncSessionFactory", w.factory)
    yield
    key_scope.bind(None)


async def _key(w: World, who: int, org_id: str | None = None, agent_ids: list[str] | None = None) -> Any:
    w.as_user(who)
    return await w.client.post("/api/v1/platform-keys", json={
        "name": "k", "scopes": ["agents:read", "runs:read"], "org_id": org_id, "agent_ids": agent_ids})


async def _with(w: World, key: str, method: str, url: str, **kw: Any) -> Any:
    from app.core import key_scope
    try:
        return await w.client.request(method, url, headers={"X-API-Key": key}, **kw)
    finally:
        key_scope.bind(None)  # what a web request does when it signs in


async def test_a_key_reaches_only_its_space_whatever_is_selected_in_the_app(w, real_keys):
    from app.models.user import User
    org = await w.org(0, [])
    org_agent, mine = await w.agent(owner=0, org_id=org), await w.agent(owner=0)
    personal = (await _key(w, 0)).json()["data"]
    of_org = (await _key(w, 0, org_id=org)).json()["data"]
    assert (personal["org_id"], of_org["org_id"], of_org["org_name"]) == (None, org, "o")
    for selected in (org, None):  # what is selected in the app plays no part
        async with w.factory() as db:
            await db.execute(update(User).where(User.id == w.users[0].id).values(active_org_id=selected))
            await db.commit()
        listed = {a["id"] for a in (await _with(w, personal["plain_key"], "GET", "/api/v1/agents")).json()["data"]}
        assert mine in listed and org_agent not in listed
        listed = {a["id"] for a in (await _with(w, of_org["plain_key"], "GET", "/api/v1/agents")).json()["data"]}
        assert org_agent in listed and mine not in listed
    assert (await _with(w, personal["plain_key"], "GET", f"/api/v1/agents/{org_agent}")).status_code == 404
    assert (await _with(w, of_org["plain_key"], "GET", f"/api/v1/agents/{mine}")).status_code == 404
    assert (await _with(w, of_org["plain_key"], "GET", f"/api/v1/agents/{org_agent}")).status_code == 200


async def test_a_key_limited_to_agents_reaches_only_those_over_the_api_too(w, real_keys):
    a, b = await w.agent(owner=0), await w.agent(owner=0)
    key = (await _key(w, 0, agent_ids=[a])).json()["data"]["plain_key"]
    assert (await _with(w, key, "GET", f"/api/v1/agents/{a}")).status_code == 200
    assert (await _with(w, key, "GET", f"/api/v1/agents/{b}")).status_code == 404
    listed = {x["id"] for x in (await _with(w, key, "GET", "/api/v1/agents")).json()["data"]}
    assert listed == {a}


async def test_a_key_of_an_organization_stops_when_you_leave_it(w, real_keys):
    org = await w.org(0, [1])
    key = (await _key(w, 1, org_id=org)).json()["data"]["plain_key"]
    assert (await _with(w, key, "GET", "/api/v1/agents")).status_code == 200
    w.as_user(1)
    assert (await w.client.post("/api/v1/orgs/leave")).status_code == 200
    r = await _with(w, key, "GET", "/api/v1/agents")
    assert (r.status_code, r.json()["error"]["code"] if "error" in r.json() else r.json()["detail"]["code"]) == (
        401, "KEY_ORG_LEFT")


async def test_making_a_key_of_an_organization(w, real_keys):
    from app.models.organization import Organization
    org = await w.org(0, [])
    other = await w.org(1, [])
    mine = await w.agent(owner=0)
    assert (await _key(w, 0, org_id=other)).status_code == 404  # not one of yours
    assert (await _key(w, 0, org_id=org, agent_ids=[mine])).status_code == 404  # not of its space
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(tier="free"))
        await db.commit()
    assert (await _key(w, 0, org_id=org)).status_code == 403  # goes by the organization's plan
    w.as_user(0)
    keys = (await w.client.get("/api/v1/platform-keys")).json()["data"]
    assert keys == []


async def test_whoever_manages_an_agent_reads_everyones_chats_on_it_writing_stays_theirs(w):
    from app.models.agent_assignment import AgentAssignment
    from app.models.chat import ChatMessage, ChatSession
    org = await w.org(0, [1, 2])
    agent = await w.agent(owner=0, org_id=org)
    async with w.factory() as db:
        db.add_all([AgentAssignment(org_id=org, agent_id=agent, user_id=w.users[1].id, level="manage"),
                    AgentAssignment(org_id=org, agent_id=agent, user_id=w.users[2].id, level="use")])
        session = ChatSession(agent_id=agent, user_id=w.users[2].id, title="theirs")
        db.add(session)
        await db.flush()
        db.add(ChatMessage(session_id=session.id, role="user", content="hello", sequence=1))
        await db.commit()
        session_id = session.id
    for manager in (0, 1):  # the owner (by role), one it is shared with at manage
        w.as_user(manager)
        d = (await w.client.get(f"/api/v1/chat/sessions/{session_id}")).json()["data"]
        assert d["chat_by"] == "u2" and [m["content"] for m in d["messages"]] == ["hello"]
        assert (await w.client.get(f"/api/v1/chat/sessions/{session_id}/messages")).status_code == 200
        listed = (await w.client.get(f"/api/v1/agents/{agent}/chat/sessions", params={"everyone": True})).json()["data"]
        assert [(s["id"], s["chat_by"]) for s in listed] == [(session_id, "u2")]
        assert (await w.client.get(f"/api/v1/agents/{agent}/chat/sessions")).json()["data"] == []  # their own: none
        # Reading isn't writing: not renamed, not deleted.
        assert (await w.client.patch(f"/api/v1/chat/sessions/{session_id}", json={"title": "x"})).status_code == 404
        assert (await w.client.delete(f"/api/v1/chat/sessions/{session_id}")).status_code == 404
    w.as_user(2)  # its person: their own, as before
    d = (await w.client.get(f"/api/v1/chat/sessions/{session_id}")).json()["data"]
    assert d["chat_by"] is None
    assert (await w.client.get(f"/api/v1/agents/{agent}/chat/sessions", params={"everyone": True})).status_code == 403
    # One who only uses it doesn't read another's.
    async with w.factory() as db:
        other = ChatSession(agent_id=agent, user_id=w.users[0].id, title="owner's")
        db.add(other)
        await db.commit()
    assert (await w.client.get(f"/api/v1/chat/sessions/{other.id}")).status_code == 404


async def test_listing_one_spaces_agents_whatever_is_selected(w):
    """What the key dialog lists: one space's agents — an organization not selected included."""
    from app.models.user import User
    org = await w.org(0, [])
    other = await w.org(1, [])
    org_agent, mine = await w.agent(owner=0, org_id=org), await w.agent(owner=0)
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(active_org_id=None))
        await db.commit()
    w.users[0].active_org_id = None
    w.as_user(0)
    ids = lambda r: {a["id"] for a in r.json()["data"]}  # noqa: E731
    assert ids(await w.client.get("/api/v1/agents", params={"space": org})) == {org_agent}
    assert mine in ids(await w.client.get("/api/v1/agents", params={"space": "personal"}))
    assert org_agent not in ids(await w.client.get("/api/v1/agents", params={"space": "personal"}))
    assert (await w.client.get("/api/v1/agents", params={"space": other})).status_code == 404  # not one of yours
