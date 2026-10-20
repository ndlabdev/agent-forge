"""What makes installing someone else's agent safe (core/marketplace_safety,
docs/MARKETPLACE_PLAN.md MK0) and seed data that never reaches a live site."""

from __future__ import annotations

import pytest

from app.core.marketplace_safety import public_name, safe_approval_config, split_tools


def test_public_name():
    assert public_name("Long Dang Nguyen") == "Long N."
    assert public_name("  ana  ") == "ana"
    assert public_name(None) == public_name("") == "Heedpilot user"


def test_split_tools_keeps_order():
    assert split_tools(["a", "b", "c"], {"c", "a"}) == (["a", "c"], ["b"])
    assert split_tools(None, {"a"}) == ([], [])


def test_approvals_cover_what_acts_outside_and_keep_the_sources_own():
    assert safe_approval_config(["web_search", "file_create"]) is None
    assert safe_approval_config(["web_search", "email_send", "browser"]) == {
        "enabled": True, "tools": ["email_send"], "timeout_seconds": 3600}
    # A custom or MCP tool counts: we can't know what it does.
    assert safe_approval_config(["my_crm_tool"])["tools"] == ["my_crm_tool"]
    kept = safe_approval_config(["web_search", "file_create"],
                                {"enabled": True, "tools": ["file_create", "gone"], "timeout_seconds": 600})
    assert kept == {"enabled": True, "tools": ["file_create"], "timeout_seconds": 600}


def test_seed_scripts_refuse_in_production(monkeypatch):
    from types import SimpleNamespace

    from scripts import _guard
    monkeypatch.setattr("app.config.get_settings", lambda: SimpleNamespace(APP_ENV="production"))
    with pytest.raises(SystemExit, match="refused"):
        _guard.refuse_in_production("seed_marketplace")
    monkeypatch.setattr("app.config.get_settings", lambda: SimpleNamespace(APP_ENV="development"))
    _guard.refuse_in_production("seed_marketplace")  # no exit
