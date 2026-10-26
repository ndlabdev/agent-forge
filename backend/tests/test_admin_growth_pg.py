"""Admin → Overview → Growth (docs/features/charts.md): every day of the
period, 0 on a quiet one — a chart of only the busy days drew them as
neighbours (4 points for 30 days). Skipped unless TEST_PG_URL."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import update

from tests.test_webhooks_pg import PG_URL, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

NOW = lambda: datetime.now(timezone.utc)  # noqa: E731


async def test_admin_growth_has_every_day_with_zero_on_quiet_ones(w):
    from app.models.user import User
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(created_at=NOW() - timedelta(days=3)))
        await db.commit()
    w.users[2].is_admin = True
    w.as_user(2)
    try:
        r = await w.client.get("/api/v1/admin/analytics/growth", params={"days": 30})
        assert r.status_code == 200, r.text
        users = r.json()["data"]["users"]
    finally:
        w.users[2].is_admin = False
    today = datetime.now(timezone.utc).date()
    assert len(users) == 31 and users[-1]["date"] == str(today)
    assert [u["date"] for u in users] == sorted(u["date"] for u in users)
    by_day = {u["date"]: u["count"] for u in users}
    assert by_day[str(today - timedelta(days=3))] >= 1
    assert by_day[str(today - timedelta(days=10))] == 0      # a quiet day is there, as 0
