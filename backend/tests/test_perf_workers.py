"""Performance changes: decryption off the event loop, lazy custom-tool
auth, one DB pool per process without a replica."""

from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace

import pytest

from app.utils import crypto


@pytest.mark.asyncio
async def test_decrypt_async_doesnt_block_the_event_loop():
    sealed = crypto.encrypt_api_key("sk-test-123")
    ticks = 0
    stop = False

    async def ticker():
        nonlocal ticks
        while not stop:
            ticks += 1
            await asyncio.sleep(0.005)

    task = asyncio.create_task(ticker())
    t0 = time.perf_counter()
    assert await crypto.decrypt_api_key_async(sealed) == "sk-test-123"
    elapsed = time.perf_counter() - t0
    stop = True
    await task
    # The loop kept running during the ~0.1 s PBKDF2 (a blocking call would leave ticks at ~1).
    assert elapsed > 0.02 and ticks >= 5, (elapsed, ticks)


def _tool_model(encrypted):
    return SimpleNamespace(
        name="crm", description="CRM", input_schema={"type": "object", "properties": {}},
        http_method="GET", url_template="https://example.com/x", headers_template={}, body_template=None,
        query_params_template=None, auth_type="bearer", auth_config_encrypted=encrypted, timeout_seconds=10,
    )


@pytest.mark.asyncio
async def test_custom_tool_auth_is_decrypted_on_first_use_only(monkeypatch):
    from app.tools.custom_tool_executor import CustomToolExecutor
    calls = []
    real = crypto.decrypt_api_key

    def counting(value):
        calls.append(value)
        return real(value)
    monkeypatch.setattr(crypto, "decrypt_api_key", counting)

    sealed = crypto.encrypt_api_key(json.dumps({"token": "t0k"}))
    tool = CustomToolExecutor.from_model(_tool_model(sealed))
    assert calls == []  # loading the agent's tools decrypts nothing
    await tool._load_auth()
    await tool._load_auth()
    assert calls == [sealed]  # once, on first use
    assert tool._auth_headers({})[0]["Authorization"] == "Bearer t0k"


def test_reads_share_the_primary_engine_without_a_replica():
    from app.core import database
    from app.config import get_settings
    s = get_settings()
    if not s.DATABASE_READ_URL or s.DATABASE_READ_URL == s.DATABASE_URL:
        assert database.read_engine is database.engine
