"""Threshold tests for the lifecycle tasks.

These mock the provider fetch + DB layer so the test is fast and
deterministic, and exercises the critical safety logic — namely that
the tasks REFUSE to mutate when the upstream signal looks broken.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest


@pytest.mark.asyncio
async def test_health_check_aborts_when_too_many_would_deactivate() -> None:
    """If the live set is missing >50% of our active models for a provider,
    refuse to mutate — that's almost certainly a provider API regression."""
    from app.workers import model_lifecycle as ml

    class _FakeRow:
        def __init__(self, model_id: str, provider: str = "anthropic") -> None:
            self.model_id = model_id
            self.display_name = model_id
            self.provider = provider
            self.is_active = True

    rows = [_FakeRow("m1"), _FakeRow("m2"), _FakeRow("m3"), _FakeRow("m4")]

    class _FakeScalars:
        def all(self) -> list[_FakeRow]:
            return rows

    class _FakeResult:
        def scalars(self) -> _FakeScalars:
            return _FakeScalars()

    class _FakeDB:
        added: list[object] = []
        commits = 0

        async def execute(self, *_a, **_k):
            return _FakeResult()

        def add(self, obj: object) -> None:
            self.added.append(obj)

        async def commit(self) -> None:
            self.commits += 1

    fake_db = _FakeDB()

    class _FakeFactory:
        async def __aenter__(self):
            return fake_db

        async def __aexit__(self, *_a):
            return None

    with patch.object(ml, "AsyncSessionFactory", return_value=_FakeFactory()), \
         patch.object(ml, "fetch_all_provider_catalogs", AsyncMock(
             return_value={
                 # Only "m1" remains live → 3 out of 4 would deactivate (75%)
                 "anthropic": {"m1"},
                 "openai": None,
                 "google": None,
             }
         )):
        result = await ml._run_health_check()

    # Threshold abort → no rows mutated
    assert result == {"deprecated": 0}
    assert all(row.is_active for row in rows), "rows should NOT have been deactivated"


@pytest.mark.asyncio
async def test_catalog_poll_aborts_when_too_many_new_ids() -> None:
    """If the live set contains >20 unknown IDs for a provider, refuse to
    insert — the filter is probably too broad."""
    from app.workers import model_lifecycle as ml

    class _FakeScalars:
        def all(self) -> list[tuple[str]]:
            return [("existing-model",)]

    class _FakeResult:
        def scalars(self) -> _FakeScalars:
            return _FakeScalars()

        def all(self) -> list[tuple[str]]:
            return [("existing-model",)]

    class _FakeDB:
        added: list[object] = []
        commits = 0

        async def execute(self, *_a, **_k):
            return _FakeResult()

        def add(self, obj: object) -> None:
            self.added.append(obj)

        async def commit(self) -> None:
            self.commits += 1

    fake_db = _FakeDB()

    class _FakeFactory:
        async def __aenter__(self):
            return fake_db

        async def __aexit__(self, *_a):
            return None

    huge_set = {f"new-model-{i}" for i in range(25)}

    with patch.object(ml, "AsyncSessionFactory", return_value=_FakeFactory()), \
         patch.object(ml, "fetch_all_provider_catalogs", AsyncMock(
             return_value={
                 "anthropic": huge_set,
                 "openai": None,
                 "google": None,
             }
         )):
        result = await ml._run_catalog_poll()

    assert result == {"new_models": 0}
    # Only the bookkeeping events (run_started / fetch_failed / threshold_aborted /
    # run_completed) were added — no AIModel rows. Check none of `added` are AIModel.
    from app.models.ai_model import AIModel
    assert not any(isinstance(o, AIModel) for o in fake_db.added)
