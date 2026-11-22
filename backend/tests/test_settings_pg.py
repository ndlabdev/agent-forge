"""Settings (docs/SETTINGS_PLAN.md): the security log's catalogue and its
grouped list, what the Settings menu shows next to each item, a person's time
zone and the emails that go out in it, the real client address behind proxies.
Postgres tests skip unless TEST_PG_URL."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pg = pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)")
APP = Path(__file__).resolve().parents[1] / "app"
CHROME_MAC = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/153.0.8010.12 Safari/537.36")


# ── The catalogue (S2) ───────────────────────────────────────


def test_every_action_the_code_records_is_in_the_catalogue():
    from app.utils import audit
    recorded: set[str] = set()
    for path in APP.rglob("*.py"):
        src = path.read_text()
        if "record_audit(" not in src:
            continue
        recorded |= set(re.findall(r'record_audit\(\s*[^,]+,\s*[^,]+,\s*"([a-z0-9_.]+)"\s*[,)]', src))
    recorded |= {"platform_key.created", "platform_key.rotated", "platform_key.revoked"}  # "platform_key." + event
    assert len(recorded) > 25
    missing = sorted(recorded - set(audit.KINDS))
    assert not missing, f"not in utils/audit.KINDS: {missing}"
    assert {k.group for k in audit.KINDS.values()} == set(audit.GROUPS)
    assert audit.kind_of("something_old").label == "something_old"


@pytest.mark.parametrize("ua, said", [
    (CHROME_MAC, "Chrome on macOS"),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
     "Version/18.0 Mobile/15E148 Safari/604.1", "Safari on iPhone"),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 "
     "Safari/537.36 Edg/130.0", "Edge on Windows"),
    ("Mozilla/5.0 (X11; Linux x86_64; rv:131.0) Gecko/20100101 Firefox/131.0", "Firefox on Linux"),
    ("Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36",
     "Chrome on Android"),
    ("python-httpx/0.28.1", "python-httpx 0.28"),
    ("curl/8.7.1", "curl 8.7"),
    (None, None),
    ("", None),
])
def test_a_user_agent_as_people_say_it(ua, said):
    from app.utils.user_agent import describe
    assert describe(ua) == said


def _request(peer: str, xff: str | None = None, ua: str = CHROME_MAC) -> Any:
    headers = {"user-agent": ua, **({"X-Forwarded-For": xff} if xff else {})}
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers=headers)


def test_the_log_keeps_the_real_client_address_behind_a_trusted_proxy(monkeypatch):
    from app.core import rate_limit
    monkeypatch.setattr(rate_limit.settings, "TRUSTED_PROXIES", ["172.28.0.0/24"])
    rate_limit._trusted_networks.cache_clear()
    try:
        assert rate_limit.client_ip(_request("172.28.0.5", "203.0.113.9")) == "203.0.113.9"
        # A client can't pick its address: the header counts only from a trusted proxy.
        assert rate_limit.client_ip(_request("198.51.100.7", "203.0.113.9")) == "198.51.100.7"
        assert rate_limit.client_ip(SimpleNamespace(client=None, headers={})) is None
    finally:
        rate_limit._trusted_networks.cache_clear()


# ── The security log (S2, Q4) ────────────────────────────────


async def _log(w: World, user: int, *rows: dict) -> list[str]:
    from app.models.audit_log import AuditLog
    async with w.factory() as db:
        made = [AuditLog(user_id=w.users[user].id, **{"ip_address": "203.0.113.9", "user_agent": CHROME_MAC, **r})
                for r in rows]
        db.add_all(made)
        await db.commit()
        return [m.id for m in made]


def _at(iso: str) -> datetime:
    return datetime.fromisoformat(iso).replace(tzinfo=timezone.utc)


@pg
@pytest.mark.asyncio
async def test_repeats_are_one_line_per_event_device_details_and_day_in_the_viewers_time_zone(w):
    await _log(w, 0, *[{"action": "login", "created_at": _at("2026-10-26T16:30:00")} for _ in range(3)],
               {"action": "login", "created_at": _at("2026-10-26T17:30:00")},        # 00:30 the next day in Saigon
               {"action": "login", "user_agent": "python-httpx/0.28.1", "created_at": _at("2026-10-26T16:40:00")},
               {"action": "mcp_tool.approved", "details": "server=a tool=x", "created_at": _at("2026-10-26T10:00:00")},
               {"action": "mcp_tool.approved", "details": "server=a tool=y", "created_at": _at("2026-10-26T11:00:00")},
               {"action": "login_failed", "created_at": _at("2026-10-26T09:00:00")})
    await _log(w, 1, {"action": "login_failed", "created_at": _at("2026-10-26T12:00:00")})
    w.as_user(0)
    get = lambda **p: w.client.get("/api/v1/audit-logs", params=p)  # noqa: E731
    utc = (await get()).json()
    assert [(i["action"], i["device"], i["count"]) for i in utc["data"]] == [
        ("login", "Chrome on macOS", 4), ("login", "python-httpx 0.28", 1),
        ("mcp_tool.approved", "Chrome on macOS", 1), ("mcp_tool.approved", "Chrome on macOS", 1),
        ("login_failed", "Chrome on macOS", 1)]
    first = utc["data"][0]
    assert (first["label"], first["group"], first["tone"], first["ip_address"], first["day"]) == (
        "Signed in", "signin", "success", "203.0.113.9", "2026-10-26")
    assert first["first_at"] < first["created_at"]
    saigon = (await get(tz="Asia/Ho_Chi_Minh")).json()
    assert [(i["count"], i["day"]) for i in saigon["data"] if i["device"] == "Chrome on macOS" and i["action"] == "login"] == [
        (1, "2026-10-27"), (3, "2026-10-26")]
    assert utc["meta"]["groups"] == {"security": 1, "signin": 5, "tools": 2, "agents": 0, "prompts": 0, "org": 0}
    assert utc["meta"]["total"] == 8                       # yours only
    assert [i["action"] for i in (await get(group="security")).json()["data"]] == ["login_failed"]
    both = (await get(group=["security", "tools"])).json()["data"]
    assert sorted({i["action"] for i in both}) == ["login_failed", "mcp_tool.approved"]
    assert (await get(group="nope")).status_code == 422
    assert (await get(tz="Mars/Base")).status_code == 422


@pg
@pytest.mark.asyncio
async def test_paging_the_log_and_old_kinds_are_shown_under_security(w):
    await _log(w, 0, *[{"action": "password_changed", "created_at": _at(f"2026-10-2{d}T08:00:00")} for d in range(5)],
               {"action": "account_unlocked_by_magic", "created_at": _at("2026-10-19T08:00:00")})
    w.as_user(0)
    seen, cursor = [], None
    while True:
        page = (await w.client.get("/api/v1/audit-logs", params={"limit": 2, **({"cursor": cursor} if cursor else {})})).json()
        seen += [i["day"] for i in page["data"]]
        cursor = page["meta"]["next_cursor"]
        if not cursor:
            break
    assert seen == ["2026-10-24", "2026-10-23", "2026-10-22", "2026-10-21", "2026-10-20", "2026-10-19"]
    old = (await w.client.get("/api/v1/audit-logs", params={"group": "security"})).json()["data"]
    assert old[-1]["label"] == "account_unlocked_by_magic"
    kinds = (await w.client.get("/api/v1/audit-logs/kinds")).json()["data"]
    assert {g["id"] for g in kinds["groups"]} == {"security", "signin", "tools", "agents", "prompts", "org"}


# ── What the Settings menu shows (S3) ────────────────────────


@pg
@pytest.mark.asyncio
async def test_settings_summary_counts_yours_and_the_organization_you_work_in(w, monkeypatch):
    from app.api.v1 import users as users_api
    from app.models.platform_api_key import PlatformApiKey
    from app.models.secret import Secret
    from app.models.trace_export import TraceExport
    from app.models.user_api_key import UserApiKey

    async def two_sessions(_uid: str) -> list[dict]:
        return [{"sid": "a"}, {"sid": "b"}]
    monkeypatch.setattr(users_api, "list_sessions", two_sessions)
    org = await w.org(0, [1])
    async with w.factory() as db:
        mine, theirs = w.users[0].id, w.users[1].id
        db.add_all([
            UserApiKey(user_id=mine, provider="openai", encrypted_key="x", is_active=True),
            UserApiKey(user_id=mine, provider="google", encrypted_key="x", is_active=False),
            Secret(user_id=mine, name="A", encrypted_value="x"),
            Secret(user_id=mine, name="B", encrypted_value="x"),
            Secret(user_id=mine, org_id=org, name="ORG", encrypted_value="x"),
            Secret(user_id=theirs, name="C", encrypted_value="x"),
            PlatformApiKey(user_id=mine, name="k", key_prefix="af_live_1", hashed_key="h", scopes=[], is_active=True),
            PlatformApiKey(user_id=mine, name="old", key_prefix="af_live_2", hashed_key="h2", scopes=[], is_active=False),
            TraceExport(user_id=mine, name="t", endpoint="https://example.com/v1/traces", enabled=True),
        ])
        await db.commit()
    await _log(w, 0, {"action": "login_failed"}, {"action": "login_failed", "created_at": _at("2020-01-01T00:00:00")})
    w.as_user(0)
    data = (await w.client.get("/api/v1/users/me/settings-summary")).json()["data"]
    assert {k: data[k] for k in ("two_factor", "provider_keys", "secrets", "org_secrets", "platform_keys",
                                 "trace_exports", "failed_sign_ins_30d", "sessions")} == {
        "two_factor": False, "provider_keys": 1, "secrets": 2, "org_secrets": 1, "platform_keys": 1,
        "trace_exports": 1, "failed_sign_ins_30d": 1, "sessions": 2}
    assert data["low_credit"] == 20 and data["monthly_budget"] is None       # the defaults, no row yet
    assert data["org"] == {"id": org, "name": "o", "role": "owner", "members": 2}
    w.as_user(1)
    theirs_view = (await w.client.get("/api/v1/users/me/settings-summary")).json()["data"]
    assert (theirs_view["secrets"], theirs_view["provider_keys"], theirs_view["org"]["role"]) == (1, 0, "member")
    w.as_user(2)
    assert (await w.client.get("/api/v1/users/me/settings-summary")).json()["data"]["org"] is None


# ── Time zone (S4) ───────────────────────────────────────────


def test_a_time_zone_is_an_iana_name():
    from pydantic import ValidationError
    from app.schemas.user import UserOut, UserUpdate
    assert UserUpdate(timezone="Asia/Ho_Chi_Minh").timezone == "Asia/Ho_Chi_Minh"
    assert UserUpdate(timezone="UTC").timezone == "UTC"
    for bad in ("Mars/Base", "../etc/passwd", "/etc/passwd", ""):
        with pytest.raises(ValidationError):
            UserUpdate(timezone=bad)
    assert "timezone" in UserOut.model_fields


def test_nine_oclock_is_where_the_person_is():
    from app.workers.tasks.reports import _local_now
    now = datetime(2026, 10, 26, 2, 15, tzinfo=timezone.utc)     # Monday 02:15 UTC
    assert _local_now(now, "Asia/Ho_Chi_Minh").hour == 9           # 09:15 in Saigon
    assert _local_now(now, None).hour == 2
    assert _local_now(now, "Not/AZone").hour == 2                  # unknown: UTC, never a crash
    assert _local_now(now, "America/Los_Angeles").weekday() == 6   # still Sunday there


@pg
@pytest.mark.asyncio
async def test_digests_and_reports_go_out_at_nine_in_each_persons_time_zone(w, monkeypatch):
    from sqlalchemy import update
    from app.models.run import Run
    from app.models.user import User
    from app.workers import tasks

    sent: list[str] = []

    async def send_email(to: str, *_a: Any, **_kw: Any) -> None:
        sent.append(to)

    class Lock:
        async def set(self, *_a: Any, **_kw: Any) -> bool:
            return True

    async def lock() -> Lock:
        return Lock()
    import app.utils.email as email_mod
    monkeypatch.setattr(email_mod, "send_email", send_email)
    monkeypatch.setattr(tasks.reports, "send_email", send_email, raising=False)
    monkeypatch.setattr(tasks.infra, "_get_redis", lock)

    saigon, utc_user = w.users[0], w.users[1]
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == saigon.id).values(
            timezone="Asia/Ho_Chi_Minh", email_digest="daily", email_report_frequency="weekly"))
        await db.execute(update(User).where(User.id == utc_user.id).values(
            timezone=None, email_digest="daily", email_report_frequency="weekly"))
        await db.commit()
    a0, a1 = await w.agent(0), await w.agent(1)
    for agent, user in ((a0, 0), (a1, 1)):
        await w.finished_run(agent, user)

    class Clock(datetime):
        current = datetime(2026, 10, 26, 2, 30, tzinfo=timezone.utc)   # Monday: 09:30 in Saigon, 02:30 UTC

        @classmethod
        def now(cls, tz: Any = None) -> datetime:
            return cls.current
    monkeypatch.setattr(tasks.reports, "datetime", Clock)
    async with w.factory() as db:  # the runs finished "just now"
        await db.execute(update(Run).values(completed_at=Clock.current, created_at=Clock.current))
        await db.commit()

    await tasks.reports._send_email_digests()
    await tasks.reports._send_reports()
    assert sent == [saigon.email, saigon.email]
    sent.clear()
    Clock.current = datetime(2026, 10, 26, 9, 30, tzinfo=timezone.utc)
    async with w.factory() as db:
        await db.execute(update(Run).values(completed_at=Clock.current, created_at=Clock.current))
        await db.commit()
    await tasks.reports._send_email_digests()
    await tasks.reports._send_reports()
    assert sent == [utc_user.email, utc_user.email]


# ── Admin › Audit logs › User events: the same catalogue, email search ──


@pg
@pytest.mark.asyncio
async def test_admin_user_events_say_what_each_is_and_find_people_by_email(w):
    await _log(w, 0, {"action": "login"}, {"action": "secret.created", "details": "BANK_PIN"})
    await _log(w, 1, {"action": "login_failed", "user_agent": "python-httpx/0.28.1"})
    w.as_user(2)
    assert (await w.client.get("/api/v1/admin/audit-logs/user-events")).status_code == 403   # admins only
    w.users[0].is_admin = True
    w.as_user(0)
    get = lambda **p: w.client.get("/api/v1/admin/audit-logs/user-events", params=p)  # noqa: E731
    mine = (await get(search=w.users[0].email[:8])).json()
    assert {(e["label"], e["group"], e["device"]) for e in mine["data"]} == {
        ("Signed in", "signin", "Chrome on macOS"), ("Secret added", "security", "Chrome on macOS")}
    assert mine["meta"]["total"] == 2
    failed = (await get(group="security", search=w.users[1].email)).json()["data"]
    assert [(e["label"], e["device"], e["tone"]) for e in failed] == [("Failed sign-in", "python-httpx 0.28", "error")]
    assert (await get(search="100%_")).json()["meta"]["total"] == 0           # LIKE wildcards are literal
    assert (await get(group="nope")).status_code == 422
