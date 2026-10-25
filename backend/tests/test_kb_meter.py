"""core/kb_meter: the day's key and reset (UTC), and that a broken Redis doesn't
stop processing (the budget is best-effort)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.core import kb_meter


def test_the_day_is_utc_and_the_key_names_the_space():
    late = datetime(2026, 10, 25, 23, 59, 30, tzinfo=timezone.utc)
    assert kb_meter.day_key("org-1", late) == "kb_passages:org-1:2026-10-25"
    assert kb_meter.seconds_to_reset(late) == 30
    assert kb_meter.seconds_to_reset(datetime(2026, 10, 25, 0, 0, 0, tzinfo=timezone.utc)) == 86_400


@pytest.mark.asyncio
async def test_without_redis_the_budget_isnt_enforced(monkeypatch):
    from app.core import redis_client

    async def down():
        raise ConnectionError("no redis")
    monkeypatch.setattr(redis_client, "get_redis", down)
    assert await kb_meter.used_today("u1") == 0
    assert await kb_meter.reserve("u1", 500, 10) is True


@pytest.mark.asyncio
async def test_nothing_to_reserve_needs_no_redis(monkeypatch):
    from app.core import redis_client

    called = []

    async def must_not_be_called():
        called.append(1)
        raise ConnectionError("no redis")
    monkeypatch.setattr(redis_client, "get_redis", must_not_be_called)
    assert await kb_meter.reserve("u1", 0, 10) is True
    assert called == []
