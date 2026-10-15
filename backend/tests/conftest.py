"""Suite-wide safety nets."""

import os

import pytest

# Tests never report to Sentry: a local .env may hold the real DSN, and the
# suite raises errors on purpose. Set before any test module imports the app
# (environment variables take precedence over .env).
os.environ["SENTRY_DSN"] = ""


@pytest.fixture(autouse=True)
def _no_real_embedding_calls(monkeypatch):
    """Tests must never reach an embedding provider (a local .env may hold real
    keys). Code under test sees the provider as unavailable — the same path as
    a production outage — unless a test patches `_embed_batch` itself."""
    from app.core import embeddings

    async def _offline(texts):
        raise embeddings.EmbeddingError("embedding provider disabled in tests")

    monkeypatch.setattr(embeddings, "_embed_batch", _offline)


# The SQLite-backed tests create the real tables: JSONB columns are JSON there.
# (They used to swap each JSONB column's type for JSON on the shared metadata,
# for good — so Postgres tests that ran later wrote None as JSON null instead of
# SQL NULL, and failed or passed by test order.)
from sqlalchemy.dialects.postgresql import JSONB as _JSONB  # noqa: E402
from sqlalchemy.ext.compiler import compiles as _compiles  # noqa: E402


@_compiles(_JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kw) -> str:
    return "JSON"

