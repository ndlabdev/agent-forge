"""The Gallery (docs/MARKETPLACE_PLAN.md MK1): official listings from files,
their fixed versions, browsing without an account, and installs that make a
safe agent of your own. Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import delete, select, update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

ME, OTHER, THIRD = 0, 1, 2


@pytest.fixture(autouse=True)
def open_limits(w, monkeypatch):
    from app.api.v1 import gallery
    from app.core import database

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(gallery, "check_rate_limit", no_limit)
    w.client._transport.app.dependency_overrides[gallery.gallery_rate_limit] = lambda: None
    from app.core import rate_limit
    for name in dir(rate_limit):  # the Prompt Library's too (they need Redis)
        if name.endswith("_rate_limit"):
            w.client._transport.app.dependency_overrides[getattr(rate_limit, name)] = lambda: None
    monkeypatch.setattr(database, "AsyncSessionFactory", w.factory)


@pytest_asyncio.fixture()
async def tidy(w):
    """Slugs made in a test, deleted after it (the Gallery is shared by every test)."""
    made: list[str] = []
    yield made
    from app.models.listing import Listing
    async with w.factory() as db:
        await db.execute(delete(Listing).where(Listing.slug.in_(made)))
        await db.commit()


def _spec(slug: str, **over: Any) -> dict:
    base = {
        "slug": slug, "kind": "agent", "category": "operations", "icon": "i-lucide-clipboard-check",
        "name": "Meeting Tracker", "summary": "Turns meeting notes into action items.",
        "description": "Reads notes, lists who does what by when, and can tell the team.",
        "agent": {"system_prompt": "You track meetings.", "tools": ["web_search", "email_send", "file_create"],
                  "max_steps": 6, "max_budget": 0.3},
        "requirements": {"secrets": [], "knowledge": None},
        "example": {"input": "Notes: Ana ships Friday.", "output": "- Ana: ship (Friday)", "model": "gpt-5-mini",
                    "date": "2026-10-20"},
        "evals": [{"input": "Notes: Bo writes docs by Monday.",
                   "assertions": [{"type": "contains", "value": "Bo"}]}],
    }
    base.update(over)
    return base


def _listing(slug: str, **over: Any):
    from app.gallery.content import OfficialListing
    return OfficialListing.model_validate(_spec(slug, **over))


def _slug(tidy: list[str], stem: str = "t") -> str:
    slug = f"{stem}-{uuid.uuid4().hex[:8]}"
    tidy.append(slug)
    return slug


async def _sync(w: World, *listings: Any):
    from app.gallery.sync import sync_official
    async with w.factory() as db:
        return await sync_official(db, tuple(listings))


async def _tier(w: World, who: int, tier: str) -> None:
    from app.models.user import User
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[who].id).values(tier=tier))
        await db.commit()
    w.users[who].tier = tier


# ── content files ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("over, why", [
    ({"slug": "Bad Slug"}, "slug"),
    ({"category": "misc"}, "category"),
    ({"agent": {"system_prompt": "p", "tools": ["my_custom_tool"]}}, "not built-in"),
    ({"agent": {"system_prompt": "p", "tools": ["web_search"], "ask_before": ["email_send"]}}, "ask_before"),
    ({"kind": "multi_step"}, "multi_step"),
    ({"kind": "prompt", "agent": None, "prompt": {"content": "Hi {{name}}"}}, "no eval"),
    ({"evals": [{"input": "x", "assertions": []}]}, "assertions"),
    ({"requirements": {"secrets": ["lower_case"]}}, "UPPER_SNAKE"),
    ({"surprise": 1}, "extra"),
    ({"tested": {"passed": 1, "total": 2, "model": "m", "date": "2026-10-20"}}, "number of eval cases"),
    ({"tested": {"passed": 2, "total": 1, "model": "m", "date": "2026-10-20"}}, "exceed"),
])
def test_a_bad_listing_file_is_refused(over, why):
    from pydantic import ValidationError

    from app.gallery.content import OfficialListing
    with pytest.raises(ValidationError, match=why if why not in ("extra", "assertions") else None):
        OfficialListing.model_validate({**_spec("ok-slug"), **over})


def test_a_file_name_must_match_its_slug(tmp_path):
    import yaml

    from app.gallery.content import load_file
    path = tmp_path / "other-name.yaml"
    path.write_text(yaml.safe_dump(_spec("my-slug")))
    with pytest.raises(ValueError, match="must match"):
        load_file(path)


# ── sync ─────────────────────────────────────────────────────────────────────

async def test_sync_adds_versions_only_when_what_it_makes_changes(w, tidy):
    from app.models.listing import Listing, ListingVersion
    slug = _slug(tidy)
    report = await _sync(w, _listing(slug))
    assert report.added == [slug]
    assert (await _sync(w, _listing(slug))).new_versions == []  # again: nothing new

    # A new card text or a new real example: same version.
    report = await _sync(w, _listing(slug, summary="Turns notes into action items, fast.",
                                     example={"input": "i", "output": "o", "model": "m", "date": "2026-10-21"}))
    assert report.new_versions == []
    async with w.factory() as db:
        card = (await db.execute(select(Listing).where(Listing.slug == slug))).scalar_one()
    assert card.summary == "Turns notes into action items, fast." and card.current_version == 1
    # Its tests run: recorded on the same version too.
    tested = {"passed": 1, "total": 1, "model": "m", "date": "2026-10-21"}
    assert (await _sync(w, _listing(slug, tested=tested,
                                    example={"input": "i", "output": "o", "model": "m", "date": "2026-10-21"}))
            ).new_versions == []
    assert (await w.client.get(f"/api/v1/gallery/{slug}")).json()["data"]["tested"] == tested
    # A new prompt: version 2; version 1 is untouched.
    changed = _spec(slug)
    changed["agent"] = {**changed["agent"], "system_prompt": "You track meetings carefully."}
    report = await _sync(w, _listing(slug, **{k: v for k, v in changed.items() if k != "slug"}))
    assert report.new_versions == [f"{slug}@2"]

    async with w.factory() as db:
        listing = (await db.execute(select(Listing).where(Listing.slug == slug))).scalar_one()
        versions = (await db.execute(select(ListingVersion).where(ListingVersion.listing_id == listing.id)
                                     .order_by(ListingVersion.version))).scalars().all()
    assert listing.current_version == 2 and listing.summary == "Turns meeting notes into action items."  # the file's
    assert [v.snapshot["system_prompt"] for v in versions] == ["You track meetings.", "You track meetings carefully."]
    assert versions[0].example["date"] == "2026-10-21"


async def test_a_listing_whose_file_is_gone_is_hidden(w, tidy):
    keep, gone = _slug(tidy), _slug(tidy)
    await _sync(w, _listing(keep), _listing(gone))
    report = await _sync(w, _listing(keep))
    assert gone in report.hidden
    assert (await w.client.get(f"/api/v1/gallery/{gone}")).status_code == 404
    assert (await w.client.post(f"/api/v1/gallery/{gone}/install", json={})).status_code == 404


# ── browse ───────────────────────────────────────────────────────────────────

async def test_anyone_can_browse_without_an_account(w, tidy):
    from app.api import deps
    slug = _slug(tidy, "meeting")
    await _sync(w, _listing(slug))
    overrides = w.client._transport.app.dependency_overrides
    overrides.pop(deps.get_current_user)
    overrides.pop(deps.get_current_user_or_api_key)
    listed = (await w.client.get("/api/v1/gallery")).json()
    card = next(c for c in listed["data"] if c["slug"] == slug)
    assert card["official"] and card["tests"] == 1 and card["has_example"]
    assert card["asks_before"] == ["email_send"] and card["needs_plan"] is None
    detail = (await w.client.get(f"/api/v1/gallery/{slug}")).json()["data"]
    assert detail["agent"]["system_prompt"] == "You track meetings."  # shown in full before an install
    assert detail["example"]["output"] == "- Ana: ship (Friday)"
    assert detail["evals"] == [{"input": "Notes: Bo writes docs by Monday.", "checks": ["contains: Bo"]}]
    assert detail["versions"][0]["version"] == 1
    assert (await w.client.get(f"/api/v1/gallery/{slug}/check")).status_code == 401


async def test_search_matches_word_starts_without_accents_and_filters(w, tidy):
    a, b = _slug(tidy, "resume"), _slug(tidy, "other")
    await _sync(w, _listing(a, name="Résumé Reviewer", category="content", summary="Tóm tắt hồ sơ ứng viên nhanh."),
                _listing(b, name="Data Cleaner", category="data"))

    async def slugs(**params: Any) -> list[str]:
        r = await w.client.get("/api/v1/gallery", params=params)
        return [c["slug"] for c in r.json()["data"] if c["slug"] in (a, b)]
    assert await slugs(q="resum") == [a]
    assert await slugs(q="tom tat") == [a]
    assert await slugs(q="RÉSUMÉ") == [a]
    assert await slugs(category="data") == [b]
    assert sorted(await slugs(kind="agent")) == sorted([a, b])
    assert await slugs(kind="prompt") == []
    assert await slugs(q="'); drop table listings; --") == []


async def test_used_by_counts_people_who_ran_an_install_not_evals(w, tidy):
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    w.as_user(ME)
    mine = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]["id"]
    w.as_user(OTHER)
    theirs = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]["id"]
    await w.finished_run(mine, ME)
    await w.finished_run(mine, ME)
    await w.finished_run(theirs, OTHER, origin="eval")
    await w.finished_run(theirs, OTHER, status="error")

    async def used_by() -> int:
        return (await w.client.get(f"/api/v1/gallery/{slug}")).json()["data"]["used_by"]
    assert await used_by() == 1
    await w.finished_run(theirs, OTHER)
    assert await used_by() == 2


# ── check and install ────────────────────────────────────────────────────────

async def test_check_says_what_the_account_has(w, tidy):
    from app.models.secret import Secret
    slug = _slug(tidy)
    await _sync(w, _listing(slug, agent={"system_prompt": "p", "tools": ["browser", "web_search"]},
                            requirements={"secrets": ["SHOP_PASSWORD", "SHOP_USER"], "knowledge": "Your docs"}))
    async with w.factory() as db:
        db.add(Secret(user_id=w.users[ME].id, name="SHOP_USER", encrypted_value="x"))
        await db.commit()
    await _tier(w, ME, "free")
    w.as_user(ME)
    data = (await w.client.get(f"/api/v1/gallery/{slug}/check")).json()["data"]
    assert data["plan"] == "free"
    assert data["tools"] == [{"name": "browser", "status": "needs_plan"}, {"name": "web_search", "status": "ok"}]
    assert data["secrets"] == [{"name": "SHOP_PASSWORD", "have": False}, {"name": "SHOP_USER", "have": True}]
    assert data["knowledge"] == "Your docs" and data["tests_available"] is False and data["installs"] == []


async def test_install_makes_a_safe_agent_with_its_tests(w, tidy):
    from app.models.eval import EvalSuite
    from app.models.listing import ListingInstall
    slug = _slug(tidy)
    await _sync(w, _listing(slug, agent={"system_prompt": "p", "tools": ["web_search", "email_send", "file_create"],
                                         "ask_before": ["file_create"], "max_steps": 6}))
    w.as_user(ME)
    r = await w.client.post(f"/api/v1/gallery/{slug}/install", json={"name": "My tracker"})
    assert r.status_code == 201, r.text
    agent, meta = r.json()["data"], r.json()["meta"]
    assert agent["name"] == "My tracker" and agent["max_steps"] == 6 and not agent["is_public"]
    assert agent["tools"] == ["web_search", "email_send", "file_create"]
    assert agent["approval_config"] == {"enabled": True, "tools": ["email_send", "file_create"], "timeout_seconds": 3600}
    assert meta == {"left_out": [], "needs_plan": [], "asks_before": ["email_send", "file_create"],
                    "tests": 1, "tests_skipped": None, "apps": []}
    async with w.factory() as db:
        suite = (await db.execute(select(EvalSuite).where(EvalSuite.agent_id == agent["id"]))).scalar_one()
        install = (await db.execute(select(ListingInstall).where(ListingInstall.agent_id == agent["id"]))).scalar_one()
    assert suite.user_id == w.users[ME].id and suite.cases[0]["id"] and suite.cases[0]["input"].startswith("Notes")
    assert install.user_id == w.users[ME].id and install.version == 1
    check = (await w.client.get(f"/api/v1/gallery/{slug}/check")).json()["data"]
    assert [i["agent_id"] for i in check["installs"]] == [agent["id"]]


async def test_the_installer_can_choose_what_it_asks_about(w, tidy):
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    w.as_user(ME)
    none = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={"ask_before": []})).json()
    assert none["data"]["approval_config"] is None and none["meta"]["asks_before"] == []
    # Only tools the agent has count.
    some = (await w.client.post(f"/api/v1/gallery/{slug}/install",
                                json={"ask_before": ["web_search", "slack_notify"]})).json()
    assert some["data"]["approval_config"]["tools"] == ["web_search"]


async def test_on_free_a_paid_tool_is_left_out_and_tests_skipped(w, tidy):
    slug = _slug(tidy)
    await _sync(w, _listing(slug, agent={"system_prompt": "p", "tools": ["browser", "web_search"]}))
    await _tier(w, ME, "free")
    w.as_user(ME)
    body = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()
    assert body["data"]["tools"] == ["web_search"]
    assert body["meta"]["needs_plan"] == ["browser"] and body["meta"]["tests"] == 0
    assert "Pro" in body["meta"]["tests_skipped"]


async def test_a_tool_turned_off_is_left_out(w, tidy):
    from app.models.tool import Tool
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    async with w.factory() as db:
        await db.execute(update(Tool).where(Tool.name == "file_create").values(is_active=False))
        await db.commit()
    from app.tools import registry
    registry._cache = {}  # read the tools again
    try:
        w.as_user(ME)
        body = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()
        assert body["data"]["tools"] == ["web_search", "email_send"] and body["meta"]["left_out"] == ["file_create"]
    finally:
        async with w.factory() as db:
            await db.execute(update(Tool).where(Tool.name == "file_create").values(is_active=True))
            await db.commit()
        registry._cache = {}


MULTI = {
    "kind": "multi_step",
    "agent": {
        "pipeline": [
            {"id": "research", "agent_id": "researcher", "task_template": "Research: {{input}}"},
            {"id": "write", "agent_id": "writer", "task_template": "Write it up: {{step:research.result}}"},
        ],
        "step_agents": {
            "researcher": {"name": "Researcher", "system_prompt": "You research.", "tools": ["web_search"]},
            "writer": {"name": "Writer", "system_prompt": "You write and send.", "tools": ["email_send"]},
        },
    },
    "evals": [],
}


async def test_install_of_a_multi_step_listing_makes_its_step_agents(w, tidy):
    from app.models.agent import Agent
    slug = _slug(tidy)
    await _sync(w, _listing(slug, **MULTI))
    w.as_user(ME)
    r = await w.client.post(f"/api/v1/gallery/{slug}/install", json={})
    assert r.status_code == 201, r.text
    agent = r.json()["data"]
    step_ids = [s["agent_id"] for s in agent["pipeline"]]
    async with w.factory() as db:
        steps = {a.id: a for a in (await db.execute(select(Agent).where(Agent.id.in_(step_ids)))).scalars()}
    assert len(steps) == 2 and all(a.user_id == w.users[ME].id and a.pipeline is None for a in steps.values())
    researcher, writer = steps[step_ids[0]], steps[step_ids[1]]
    assert researcher.approval_config is None
    assert writer.approval_config == {"enabled": True, "tools": ["email_send"], "timeout_seconds": 3600}
    assert r.json()["meta"]["asks_before"] == ["email_send"]


async def test_install_into_an_organization(w, tidy):
    from app.models.agent_assignment import AgentAssignment
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    org_id = await w.org(OTHER, [ME])
    w.as_user(ME)  # a member
    agent = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={"org_agent": True})).json()["data"]
    assert agent["org_id"] == org_id
    async with w.factory() as db:
        share = (await db.execute(select(AgentAssignment).where(AgentAssignment.agent_id == agent["id"]))).scalar_one()
    assert share.user_id == w.users[ME].id and share.level == "manage"

    from app.models.org_member import OrgMember
    async with w.factory() as db:
        await db.execute(update(OrgMember).where(OrgMember.org_id == org_id, OrgMember.user_id == w.users[ME].id)
                         .values(role="viewer"))
        await db.commit()
    r = await w.client.post(f"/api/v1/gallery/{slug}/install", json={"org_agent": True})
    assert r.status_code == 403
    w.as_user(THIRD)  # not in it
    assert (await w.client.post(f"/api/v1/gallery/{slug}/install", json={"org_agent": True})).status_code == 400


async def test_install_of_a_prompt_puts_it_in_your_library(w, tidy):
    from app.models.prompt_template import PromptTemplate, PromptTemplateVersion
    slug = _slug(tidy)
    await _sync(w, _listing(slug, kind="prompt", agent=None, evals=[],
                            prompt={"content": "Summarize {{text}} in {{n}} bullets.",
                                    "variables": [{"name": "text", "required": True}, {"name": "n", "default": "3"}]}))
    w.as_user(ME)
    first = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]
    second = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]
    assert first["kind"] == "prompt" and first["name"] == "Meeting Tracker" and second["name"] == "Meeting Tracker 2"
    async with w.factory() as db:
        template = await db.get(PromptTemplate, first["prompt_template_id"])
        version = (await db.execute(select(PromptTemplateVersion).where(
            PromptTemplateVersion.template_id == template.id))).scalar_one()
    assert template.user_id == w.users[ME].id and template.org_id is None
    assert version.content.startswith("Summarize") and [v["name"] for v in version.variables] == ["text", "n"]


# ── updates (MK3) ────────────────────────────────────────────────────────────

def _v2(slug: str, **agent: Any):
    spec = _spec(slug)
    spec["agent"] = {**spec["agent"], "system_prompt": "You track meetings, v2.", **agent}
    spec["changelog"] = "Sharper prompt."
    return _listing(slug, **{k: v for k, v in spec.items() if k != "slug"})


async def test_a_new_version_is_offered_never_applied_by_itself(w, tidy):
    from app.models.notification import Notification
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    w.as_user(ME)
    agent = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]
    assert (await w.client.get("/api/v1/gallery/installs/updates")).json()["data"] == []

    report = await _sync(w, _v2(slug))
    assert report.notified == 1
    async with w.factory() as db:
        note = (await db.execute(select(Notification).where(
            Notification.agent_id == agent["id"], Notification.event == "gallery_update"))).scalar_one()
    assert "version 2" in note.title and note.body == "Sharper prompt."
    # Untouched until the owner chooses.
    assert (await w.client.get(f"/api/v1/agents/{agent['id']}")).json()["data"]["system_prompt"] == "You track meetings."
    [pending] = (await w.client.get("/api/v1/gallery/installs/updates", params={"agent_id": agent["id"]})).json()["data"]
    assert (pending["from_version"], pending["to_version"], pending["in_place"]) == (1, 2, True)


async def test_update_shows_the_differences_and_keeps_the_old_settings(w, tidy):
    from app.models.agent_version import AgentVersion
    from app.models.eval import EvalSuite
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    w.as_user(ME)
    agent = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={"ask_before": ["file_create"]})).json()["data"]
    # The owner edits it.
    assert (await w.client.put(f"/api/v1/agents/{agent['id']}", json={"system_prompt": "Mine."})).status_code == 200
    new_evals = [{"input": "Notes: Al ships Monday.", "assertions": [{"type": "contains", "value": "Al"}]},
                 {"input": "Notes: none.", "assertions": [{"type": "contains", "value": "none"}]}]
    await _sync(w, _v2(slug, tools=["web_search", "file_create", "slack_notify"]).model_copy(update={"evals": new_evals}))
    [pending] = (await w.client.get("/api/v1/gallery/installs/updates")).json()["data"]

    d = (await w.client.get(f"/api/v1/gallery/installs/{pending['install_id']}/diff")).json()["data"]
    assert set(d["changed"]) == {"system_prompt", "tools"}
    assert d["your_changes"] == ["system_prompt"]
    assert d["after"]["tools"] == ["web_search", "file_create", "slack_notify"]
    assert d["tests"] == {"before": 1, "after": 2, "changed": True}
    assert d["changelog"] == [{"version": 2, "changelog": "Sharper prompt."}]

    r = await w.client.post(f"/api/v1/gallery/installs/{pending['install_id']}/update")
    assert r.status_code == 200, r.text
    updated, meta = r.json()["data"], r.json()["meta"]
    assert updated["system_prompt"] == "You track meetings, v2."
    assert updated["tools"] == ["web_search", "file_create", "slack_notify"]
    # Asks before what it asked before (file_create, the owner's choice) and the new outside tool.
    assert updated["approval_config"]["tools"] == ["file_create", "slack_notify"]
    assert meta["tests_updated"] is True and meta["saved_version"] is not None
    async with w.factory() as db:
        kept = (await db.execute(select(AgentVersion).where(
            AgentVersion.agent_id == agent["id"], AgentVersion.version == meta["saved_version"]))).scalar_one()
        suite = (await db.execute(select(EvalSuite).where(EvalSuite.agent_id == agent["id"]))).scalar_one()
    assert kept.system_prompt == "Mine."  # restorable from History
    assert [c["input"] for c in suite.cases] == ["Notes: Al ships Monday.", "Notes: none."] and suite.revision == 2
    assert (await w.client.get("/api/v1/gallery/installs/updates")).json()["data"] == []
    again = await w.client.post(f"/api/v1/gallery/installs/{pending['install_id']}/update")
    assert again.json()["detail"]["code"] == "UP_TO_DATE"


async def test_an_update_never_stops_asking(w, tidy):
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    w.as_user(ME)
    agent = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]
    assert agent["approval_config"]["tools"] == ["email_send"]
    await _sync(w, _v2(slug))
    [pending] = (await w.client.get("/api/v1/gallery/installs/updates")).json()["data"]
    updated = (await w.client.post(f"/api/v1/gallery/installs/{pending['install_id']}/update")).json()["data"]
    assert updated["approval_config"]["tools"] == ["email_send"]


async def test_a_skipped_version_waits_for_the_next(w, tidy):
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    w.as_user(ME)
    await w.client.post(f"/api/v1/gallery/{slug}/install", json={})
    await _sync(w, _v2(slug))
    [pending] = (await w.client.get("/api/v1/gallery/installs/updates")).json()["data"]
    assert (await w.client.post(f"/api/v1/gallery/installs/{pending['install_id']}/dismiss")).status_code == 200
    assert (await w.client.get("/api/v1/gallery/installs/updates")).json()["data"] == []
    await _sync(w, _v2(slug, max_steps=9))
    assert [p["to_version"] for p in (await w.client.get("/api/v1/gallery/installs/updates")).json()["data"]] == [3]


async def test_a_multi_step_install_updates_as_a_new_copy(w, tidy):
    slug = _slug(tidy)
    await _sync(w, _listing(slug, **MULTI))
    w.as_user(ME)
    await w.client.post(f"/api/v1/gallery/{slug}/install", json={})
    changed = {**MULTI, "changelog": "x"}
    changed["agent"] = {**MULTI["agent"], "step_agents": {**MULTI["agent"]["step_agents"],
                        "writer": {"name": "Writer", "system_prompt": "You write well.", "tools": ["email_send"]}}}
    await _sync(w, _listing(slug, **changed))
    [pending] = (await w.client.get("/api/v1/gallery/installs/updates")).json()["data"]
    assert pending["in_place"] is False
    r = await w.client.post(f"/api/v1/gallery/installs/{pending['install_id']}/update")
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "INSTALL_NEW_COPY")


async def test_someone_elses_install_is_not_yours(w, tidy):
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    w.as_user(ME)
    await w.client.post(f"/api/v1/gallery/{slug}/install", json={})
    await _sync(w, _v2(slug))
    [pending] = (await w.client.get("/api/v1/gallery/installs/updates")).json()["data"]
    w.as_user(OTHER)
    assert (await w.client.get("/api/v1/gallery/installs/updates")).json()["data"] == []
    for method, path in (("GET", "diff"), ("POST", "update"), ("POST", "dismiss")):
        r = await w.client.request(method, f"/api/v1/gallery/installs/{pending['install_id']}/{path}")
        assert r.status_code == 404, (path, r.status_code)


# ── verified reviews and ranking (MK4) ───────────────────────────────────────

async def test_only_someone_who_ran_their_install_reviews_it(w, tidy):
    from app.models.user import User
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[ME].id).values(name="Mai Anh Tran"))
        await db.commit()
    w.users[ME].name = "Mai Anh Tran"  # the harness hands the endpoint this object
    w.as_user(ME)
    agent = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]
    await w.finished_run(agent["id"], ME)
    await w.finished_run(agent["id"], ME)
    await w.finished_run(agent["id"], ME, origin="eval")     # tests don't count
    await w.finished_run(agent["id"], ME, status="error")    # nor do failures
    mine = (await w.client.get(f"/api/v1/gallery/{slug}/reviews/mine")).json()["data"]
    assert (mine["runs"], mine["can_review"]) == (2, False)
    r = await w.client.put(f"/api/v1/gallery/{slug}/reviews/mine", json={"rating": 5})
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "USE_FIRST")

    await w.finished_run(agent["id"], ME)
    r = await w.client.put(f"/api/v1/gallery/{slug}/reviews/mine", json={"rating": 4, "comment": "Saves me an hour."})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["by"] == "Mai T." and r.json()["data"]["version"] == 1
    listed = (await w.client.get(f"/api/v1/gallery/{slug}/reviews")).json()
    assert [x["rating"] for x in listed["data"]] == [4] and w.users[ME].id not in str(listed)
    assert listed["meta"]["rating"]["count"] == 1
    # Changing it keeps one review.
    await w.client.put(f"/api/v1/gallery/{slug}/reviews/mine", json={"rating": 5})
    assert [x["rating"] for x in (await w.client.get(f"/api/v1/gallery/{slug}/reviews")).json()["data"]] == [5]
    bad = await w.client.put(f"/api/v1/gallery/{slug}/reviews/mine", json={"rating": 5, "comment": "Mail me: a@b.co"})
    assert bad.json()["detail"]["code"] == "PERSONAL_DATA"


async def test_runs_of_someone_elses_install_dont_count(w, tidy):
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    w.as_user(OTHER)
    theirs = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]
    for _ in range(3):
        await w.finished_run(theirs["id"], OTHER)
    w.as_user(ME)
    assert (await w.client.put(f"/api/v1/gallery/{slug}/reviews/mine", json={"rating": 1})).status_code == 403


async def test_top_rated_is_bayesian_not_one_lucky_review(w, tidy):
    from app.models.listing import Listing, ListingReview
    from app.models.user import User
    one, many = _slug(tidy, "one"), _slug(tidy, "many")
    await _sync(w, _listing(one, name="One review"), _listing(many, name="Many reviews"))
    async with w.factory() as db:
        ids = dict((await db.execute(select(Listing.slug, Listing.id).where(Listing.slug.in_([one, many])))).all())
        people = [User(email=f"rv{i}-{w.users[0].id[:6]}@hook.test", name=f"r{i}", is_active=True, is_verified=True)
                  for i in range(5)]
        db.add_all(people)
        await db.flush()
        db.add(ListingReview(listing_id=ids[one], user_id=people[0].id, version=1, rating=5))
        db.add_all([ListingReview(listing_id=ids[many], user_id=p.id, version=1, rating=5) for p in people])
        await db.commit()
    try:
        data = (await w.client.get("/api/v1/gallery", params={"sort": "rating"})).json()["data"]
        order = [c["slug"] for c in data if c["slug"] in (one, many)]
        assert order == [many, one]
        card = next(c for c in data if c["slug"] == one)
        assert card["rating"]["average"] == 5 and card["rating"]["count"] == 1
        assert card["rating"]["score"] == pytest.approx((5 * 3 + 5) / 6, abs=1e-3)  # held back towards neutral
    finally:
        from sqlalchemy import delete
        async with w.factory() as db:
            await db.execute(delete(User).where(User.id.in_([p.id for p in people])))
            await db.commit()


async def test_an_admin_deletes_a_review_with_a_reason(w, tidy):
    from app.models.admin_audit_log import AdminAuditLog
    from app.models.user import User
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    w.as_user(ME)
    agent = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]
    for _ in range(3):
        await w.finished_run(agent["id"], ME)
    review = (await w.client.put(f"/api/v1/gallery/{slug}/reviews/mine", json={"rating": 1, "comment": "rude"})).json()["data"]
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[THIRD].id).values(is_admin=True))
        await db.commit()
    w.users[THIRD].is_admin = True
    w.as_user(THIRD)
    r = await w.client.request("DELETE", f"/api/v1/admin/gallery/reviews/{review['id']}", json={"reason": "Abusive."})
    assert r.status_code == 200, r.text
    assert (await w.client.get(f"/api/v1/gallery/{slug}/reviews")).json()["data"] == []
    async with w.factory() as db:
        logged = (await db.execute(select(AdminAuditLog).where(AdminAuditLog.action == "gallery_review_delete",
                                                              AdminAuditLog.admin_id == w.users[THIRD].id))).scalars().all()
    assert logged


async def test_running_an_agent_someone_else_installed_doesnt_make_a_reviewer(w, tidy):
    """A shared copy (an organization's agent, say): its runs make its installer
    a verified user, not whoever else ran it."""
    slug = _slug(tidy)
    await _sync(w, _listing(slug))
    w.as_user(ME)
    agent = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]
    for _ in range(3):
        await w.finished_run(agent["id"], OTHER)
    w.as_user(OTHER)
    assert (await w.client.put(f"/api/v1/gallery/{slug}/reviews/mine", json={"rating": 5})).status_code == 403


# ── a prompt's new version: a draft in the installer's Library (PROMPT_LIBRARY_PLAN PL5) ──

def _prompt_listing(slug: str, content: str, changelog: str = "First version."):
    return _listing(slug, kind="prompt", agent=None, evals=[], changelog=changelog,
                    prompt={"content": content, "variables": [{"name": "text", "required": True}]})


async def _versions(w: World, template_id: str) -> list[tuple[int, str, str]]:
    from app.models.prompt_template import PromptTemplateVersion
    async with w.factory() as db:
        return [(v.version, v.status, v.content) for v in (await db.execute(
            select(PromptTemplateVersion).where(PromptTemplateVersion.template_id == template_id)
            .order_by(PromptTemplateVersion.version))).scalars()]


async def _notes(w: World, who: int) -> list[str]:
    from app.models.notification import Notification
    async with w.factory() as db:
        return list((await db.execute(select(Notification.body).where(
            Notification.user_id == w.users[who].id, Notification.event == "gallery_update"))).scalars())


async def test_a_prompts_new_version_arrives_as_a_draft_never_released(w, tidy):
    from app.models.prompt_template import PromptTemplate
    slug = _slug(tidy)
    await _sync(w, _prompt_listing(slug, "Summarize {{text}}."))
    w.as_user(ME)
    pid = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]["prompt_template_id"]
    report = await _sync(w, _prompt_listing(slug, "Summarize {{text}} in three bullets.", "Bullets."))
    assert report.notified == 1
    assert await _versions(w, pid) == [(1, "released", "Summarize {{text}}."),
                                       (2, "draft", "Summarize {{text}} in three bullets.")]
    from app.models.listing import ListingInstall
    async with w.factory() as db:
        assert (await db.get(PromptTemplate, pid)).current_version == 1  # nothing released
        assert (await db.execute(select(ListingInstall.version).where(
            ListingInstall.prompt_template_id == pid))).scalar_one() == 2  # offered: it's up to date
    assert any("draft v2" in n for n in await _notes(w, ME))
    # once is enough: the next sync offers nothing more
    assert (await _sync(w, _prompt_listing(slug, "Summarize {{text}} in three bullets.", "Bullets."))).notified == 0
    assert len(await _versions(w, pid)) == 2


async def test_an_install_still_behind_gets_the_draft_at_the_next_sync(w, tidy):
    """Installs from before prompt drafts (or offered while full): the next sync brings them up."""
    from app.models.listing import ListingInstall
    slug = _slug(tidy)
    await _sync(w, _prompt_listing(slug, "A {{text}}"))
    w.as_user(ME)
    pid = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]["prompt_template_id"]
    await _sync(w, _prompt_listing(slug, "B {{text}}", "B."))
    async with w.factory() as db:  # as if it had been installed before, and v2 never offered
        from app.models.prompt_template import PromptTemplateVersion
        await db.execute(delete(PromptTemplateVersion).where(PromptTemplateVersion.template_id == pid,
                                                             PromptTemplateVersion.version == 2))
        await db.execute(update(ListingInstall).where(ListingInstall.prompt_template_id == pid).values(version=1))
        await db.commit()
    assert (await _sync(w, _prompt_listing(slug, "B {{text}}", "B."))).notified == 1
    assert [v[:2] for v in await _versions(w, pid)] == [(1, "released"), (2, "draft")]


async def test_no_draft_when_the_prompt_already_has_that_text_or_is_not_theirs(w, tidy):
    from app.models.listing import ListingInstall
    from app.models.prompt_template import PromptTemplate
    slug, slug2 = _slug(tidy), _slug(tidy, "u")
    await _sync(w, _prompt_listing(slug, "One {{text}}"), _prompt_listing(slug2, "Two {{text}}"))
    w.as_user(ME)
    mine = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]["prompt_template_id"]
    gone = (await w.client.post(f"/api/v1/gallery/{slug2}/install", json={})).json()["data"]["prompt_template_id"]
    # they already wrote the new text themselves
    r = await w.client.post(f"/api/v1/prompt-templates/{mine}/versions", json={
        "content": "One {{text}}, better.", "variables": [{"name": "text", "required": True}], "release": True})
    assert r.status_code == 201
    async with w.factory() as db:  # and the other prompt is turned off
        await db.execute(update(PromptTemplate).where(PromptTemplate.id == gone).values(is_active=False))
        await db.commit()
    report = await _sync(w, _prompt_listing(slug, "One {{text}}, better.", "Better."),
                         _prompt_listing(slug2, "Two {{text}}, better.", "Better."))
    assert report.notified == 0
    assert len(await _versions(w, mine)) == 2 and len(await _versions(w, gone)) == 1
    async with w.factory() as db:  # the install of the first caught up (nothing to offer); the other waits
        versions = dict((await db.execute(select(ListingInstall.prompt_template_id, ListingInstall.version)
                                           .where(ListingInstall.prompt_template_id.in_([mine, gone])))).all())
    assert versions == {mine: 2, gone: 1}


async def test_a_prompt_with_its_maximum_of_drafts_is_offered_later(w, tidy):
    slug = _slug(tidy)
    await _sync(w, _prompt_listing(slug, "X {{text}}"))
    w.as_user(ME)
    pid = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]["prompt_template_id"]
    for i in range(3):
        await w.client.post(f"/api/v1/prompt-templates/{pid}/versions",
                            json={"content": f"mine {i} {{{{text}}}}", "variables": [{"name": "text"}]})
    assert (await _sync(w, _prompt_listing(slug, "X2 {{text}}", "Two."))).notified == 0
    await w.client.delete(f"/api/v1/prompt-templates/{pid}/versions/4")  # one discarded
    assert (await _sync(w, _prompt_listing(slug, "X2 {{text}}", "Two."))).notified == 1
    assert (await _versions(w, pid))[-1][1:] == ("draft", "X2 {{text}}")


async def test_one_offer_brings_the_install_up_to_date(w, tidy):
    """As the community and admin paths call it (notify_installers): once."""
    from app.gallery.updates import notify_installers
    from app.models.listing import Listing, ListingInstall, ListingVersion
    slug = _slug(tidy)
    await _sync(w, _prompt_listing(slug, "P {{text}}"))
    w.as_user(ME)
    pid = (await w.client.post(f"/api/v1/gallery/{slug}/install", json={})).json()["data"]["prompt_template_id"]
    async with w.factory() as db:
        listing = (await db.execute(select(Listing).where(Listing.slug == slug))).scalar_one()
        v1 = (await db.execute(select(ListingVersion).where(ListingVersion.listing_id == listing.id))).scalar_one()
        db.add(ListingVersion(listing_id=listing.id, version=2, content_hash="x" * 64, changelog="Two.",
                              snapshot={**v1.snapshot, "content": "P2 {{text}}"}, requirements=v1.requirements,
                              evals=[]))
        listing.current_version = 2
        await db.flush()
        assert await notify_installers(db, listing, 2, "Two.") == 1
        await db.commit()
        assert (await db.execute(select(ListingInstall.version).where(
            ListingInstall.prompt_template_id == pid))).scalar_one() == 2
    assert (await _versions(w, pid))[-1][1:] == ("draft", "P2 {{text}}")
