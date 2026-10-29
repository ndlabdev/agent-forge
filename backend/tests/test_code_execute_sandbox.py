"""code_execute runs code in the sandbox container, never in the worker
(docs/CORE_CAPABILITIES_ANALYSIS.md C1). The sandbox's own isolation (no env,
no network, a uid per run) is checked against the running container; here:
what the worker sends, and that without a sandbox nothing runs locally."""

from __future__ import annotations

import subprocess

import httpx
import pytest

from app.tools import code_execute
from app.tools.code_execute import CodeExecuteTool


def _client(handler):
    """Every httpx.AsyncClient the tool opens goes to *handler*."""
    real = httpx.AsyncClient

    def make(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real(*args, **kwargs)
    return make


@pytest.fixture(autouse=True)
def _no_local_processes(monkeypatch):
    # The old tool ran a subprocess here; the new one must never.
    def boom(*_a, **_kw):
        raise AssertionError("code ran in the worker")
    monkeypatch.setattr(subprocess, "Popen", boom)
    monkeypatch.setattr(code_execute.settings, "SANDBOX_URL", "http://sandbox:8080")
    monkeypatch.setattr(code_execute.settings, "SANDBOX_TOKEN", "t0k")


@pytest.mark.asyncio
async def test_sends_the_code_to_the_sandbox_with_its_token(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = request.read()
        return httpx.Response(200, json={"stdout": "4\n", "stderr": "", "exit_code": 0, "timed_out": False})

    monkeypatch.setattr(code_execute.httpx, "AsyncClient", _client(handler))
    result = await CodeExecuteTool().execute(language="python", code="print(2+2)")
    assert result.content == "4\n" and not result.is_error
    assert seen["url"] == "http://sandbox:8080/run"
    assert seen["auth"] == "Bearer t0k"
    assert b'"code":"print(2+2)"' in seen["body"].replace(b" ", b"")


@pytest.mark.asyncio
async def test_no_sandbox_no_run(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    monkeypatch.setattr(code_execute.httpx, "AsyncClient", _client(handler))
    result = await CodeExecuteTool().execute(language="python", code="print(1)")
    assert result.is_error and "unavailable" in result.content


@pytest.mark.asyncio
@pytest.mark.parametrize("status,words", [(503, "busy"), (401, "unavailable"), (500, "unavailable")])
async def test_sandbox_refusals_are_errors(monkeypatch, status, words):
    monkeypatch.setattr(code_execute.httpx, "AsyncClient",
                        _client(lambda r: httpx.Response(status, json={"error": "x"})))
    result = await CodeExecuteTool().execute(language="python", code="print(1)")
    assert result.is_error and words in result.content


@pytest.mark.asyncio
async def test_output_errors_and_timeouts_read_as_before(monkeypatch):
    replies = iter([
        {"stdout": "", "stderr": "NameError: x", "exit_code": 1, "timed_out": False},
        {"stdout": "", "stderr": "", "exit_code": -9, "timed_out": True},
        {"stdout": "", "stderr": "", "exit_code": 0, "timed_out": False},
    ])
    monkeypatch.setattr(code_execute.httpx, "AsyncClient",
                        _client(lambda r: httpx.Response(200, json=next(replies))))
    tool = CodeExecuteTool()
    assert (await tool.execute(language="python", code="x")).content == "stderr: NameError: x\nexit=1"
    assert (await tool.execute(language="python", code="while 1: pass")).content == "Timed out after 15 seconds"
    assert (await tool.execute(language="python", code="pass")).content == "(no output)"


@pytest.mark.asyncio
async def test_bad_input_never_reaches_the_sandbox(monkeypatch):
    monkeypatch.setattr(code_execute.httpx, "AsyncClient",
                        _client(lambda r: (_ for _ in ()).throw(AssertionError("called"))))
    tool = CodeExecuteTool()
    assert "unsupported language" in (await tool._run(language="ruby", code="puts 1"))
    assert "limit" in (await tool._run(language="python", code="x" * 50_001))
