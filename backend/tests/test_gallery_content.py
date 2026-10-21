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
