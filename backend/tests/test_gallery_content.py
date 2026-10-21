"""The official Gallery listings in the repo (app/gallery/official) are valid
— checked without a database, so a bad file fails CI, not a deploy."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.gallery.content import OFFICIAL_DIR, load_official
from app.models.listing import CATEGORIES

LUCIDE = Path(__file__).resolve().parents[2] / "frontend" / "node_modules" / "@iconify-json" / "lucide" / "icons.json"


@pytest.fixture(scope="module")
def listings():
    load_official.cache_clear()
    return load_official()


def test_every_file_loads_and_slugs_are_unique(listings):
    assert len(listings) == len(list(OFFICIAL_DIR.glob("*.yaml"))) >= 13
    assert len({x.slug for x in listings}) == len(listings)


def test_every_shelf_has_something(listings):
    assert {x.category for x in listings} == set(CATEGORIES)


def test_agents_come_with_tests_and_prompts_with_variables(listings):
    for x in listings:
        if x.kind == "prompt":
            assert x.prompt["variables"], x.slug
        else:
            assert len(x.evals) >= 1, x.slug


def test_versions_hash_the_same_on_every_load(listings):
    load_official.cache_clear()
    again = {x.slug: x.content_hash() for x in load_official()}
    assert again == {x.slug: x.content_hash() for x in listings}


@pytest.mark.skipif(not LUCIDE.exists(), reason="frontend icons not installed")
def test_icons_exist(listings):
    data = json.loads(LUCIDE.read_text())
    names = set(data["icons"]) | set(data.get("aliases", {}))
    missing = [x.icon for x in listings if x.icon.removeprefix("i-lucide-") not in names]
    assert missing == []


def test_the_public_pages_json_is_up_to_date():
    """frontend/app/utils/gallery-official.json is what the /templates pages show."""
    from scripts.export_gallery import OUT, render
    assert OUT.read_text(encoding="utf-8") == render(), "run: python -m scripts.export_gallery"


# ── the standard every official agent is written to ──────────────────────────
# (docs/MARKETPLACE_PLAN.md §12, "polish"): a change that drops one of these
# rules fails here, before it reaches the Gallery.

READS_OUTSIDE = {"web_search", "web_scrape", "pdf_read", "github", "http_request"}
SENDS = {"email_send", "slack_notify"}
# Agents whose input is always there (a ticket, a customer message) or whose
# answer is fixed JSON don't need the "ask when it's missing" line.
ALWAYS_HAS_INPUT = {"support-ticket-triage", "support-reply-drafter"}


def _agents(listing):
    """(name, prompt, tools, is_step, has_schema) for the listing and each of its step agents."""
    agent = listing.agent or {}
    if agent.get("pipeline"):
        return [(f"{listing.slug}/{key}", a["system_prompt"], a.get("tools") or [], True, bool(a.get("output_schema")))
                for key, a in agent["step_agents"].items()]
    return [(listing.slug, agent["system_prompt"], agent.get("tools") or [], False, bool(agent.get("output_schema")))]


def _official_agents(listings):
    return [a for x in listings if x.kind != "prompt" for a in _agents(x)]


def test_agents_that_read_outside_dont_take_orders_from_what_they_read(listings):
    import re
    bad = [name for name, prompt, tools, *_ in _official_agents(listings)
           if set(tools) & READS_OUTSIDE and not re.search(r"never (?:as )?instructions", prompt)]
    assert bad == []


def test_answers_start_with_their_first_line_no_preamble(listings):
    sends_only = lambda tools: set(tools) <= SENDS and tools  # noqa: E731 — a step that only sends
    bad = [name for name, prompt, tools, _, schema in _official_agents(listings)
           if not schema and not sends_only(tools) and "Start with" not in prompt]
    assert bad == []


def test_agents_ask_when_their_input_is_missing(listings):
    bad = [name for name, prompt, _, is_step, _ in _official_agents(listings)
           if not is_step and name not in ALWAYS_HAS_INPUT and "reply with one line" not in prompt]
    assert bad == []


def test_agents_send_only_when_asked(listings):
    bad = [name for name, prompt, tools, is_step, _ in _official_agents(listings)
           if set(tools) & SENDS and not is_step and "only when the user asks" not in prompt]
    assert bad == []


def test_every_prompt_says_its_language(listings):
    texts = [(name, prompt) for name, prompt, *_ in _official_agents(listings)]
    texts += [(x.slug, x.prompt["content"]) for x in listings if x.kind == "prompt"]
    bad = [name for name, text in texts if "language" not in text.lower() and not name.endswith("/sender")]
    assert bad == []


def test_agents_are_tested_for_a_missing_input(listings):
    """The "ask instead of inventing" behaviour is in each main agent's tests."""
    import re
    bad = [x.slug for x in listings if x.kind == "agent" and x.slug not in ALWAYS_HAS_INPUT
           and not any(any(re.search(r"\basks\b", a.get("criteria") or "", re.I) for a in c["assertions"]) for c in x.evals)]
    assert bad == []
