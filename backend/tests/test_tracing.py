"""Run traces (OTLP/HTTP JSON, GenAI semconv): span tree, ids, content
opt-in, size cap, and the destination safety checks."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.core import tracing
from app.schemas.trace_export import TraceExportCreate

T0 = datetime(2026, 10, 6, 10, 0, tzinfo=timezone.utc)
MS0 = T0.timestamp() * 1000


def _run(**kw):
    base = dict(
        id="6ac0dfc0-1111-4222-8333-444455556666", root_run_id=None, parent_run_id=None, agent_id="a1",
        task="Find the price of X", result="It costs $5.", status="success", error_message=None,
        started_at=T0, created_at=T0, completed_at=T0 + timedelta(seconds=3), duration_ms=3000,
        model_used="claude-sonnet-5-5", total_cost=0.0123, credits_used=2, mode="standard", origin=None,
        output=None, guardrail_events=[{"check": "pii", "direction": "input", "action": "hidden", "types": {"email": 1}}],
        steps=[
            {"step": 1, "model": "claude-sonnet-5-5", "stop_reason": "tool_use", "input_tokens": 1000,
             "output_tokens": 50, "cache_read_tokens": 800, "cache_write_tokens": 0, "cost": 0.004,
             "latency_ms": 900, "started_at": MS0 + 10, "output": "",
             "tool_calls": [{"id": "tc1", "name": "web_search", "input": {"query": "price of X"},
                             "result": "X is $5", "is_error": False, "started_at": MS0 + 920, "duration_ms": 700}]},
            {"step": 2, "model": "claude-sonnet-5-5", "stop_reason": "end_turn", "input_tokens": 1200,
             "output_tokens": 30, "cost": 0.005, "latency_ms": 600, "started_at": MS0 + 1700,
             "output": "It costs $5.", "tool_calls": []},
        ],
    )
    base.update(kw)
    return SimpleNamespace(**base)


AGENT = SimpleNamespace(id="a1", name="Shopper")


def _attrs(span):
    out = {}
    for a in span["attributes"]:
        v = a["value"]
        out[a["key"]] = next(iter(v.values()))
    return out


class TestSpans:
    def test_tree_names_kinds_and_semconv(self):
        spans = tracing.build_spans(_run(), AGENT, include_content=False, provider="anthropic")
        assert [s["name"] for s in spans] == [
            "invoke_agent Shopper", "chat claude-sonnet-5-5", "execute_tool web_search", "chat claude-sonnet-5-5"]
        root, chat1, tool, _ = spans
        assert root["traceId"] == "6ac0dfc011114222833344445555666" + "6"
        assert all(s["traceId"] == root["traceId"] for s in spans)
        assert all(s["parentSpanId"] == root["spanId"] for s in spans[1:])
        assert chat1["kind"] == tracing.KIND_CLIENT and tool["kind"] == tracing.KIND_INTERNAL
        r = _attrs(root)
        assert r["gen_ai.operation.name"] == "invoke_agent"
        assert r["gen_ai.provider.name"] == "anthropic"
        assert r["gen_ai.usage.input_tokens"] == "2200" and r["gen_ai.usage.output_tokens"] == "80"
        assert r["agentforge.cost_usd"] == pytest.approx(0.0123)
        c = _attrs(chat1)
        assert c["gen_ai.usage.cache_read.input_tokens"] == "800"
        assert "gen_ai.usage.cache_creation.input_tokens" not in c
        assert c["gen_ai.response.finish_reasons"] == {"values": [{"stringValue": "tool_call"}]}
        t = _attrs(tool)
        assert t["gen_ai.tool.name"] == "web_search" and t["gen_ai.tool.call.id"] == "tc1"
        assert int(tool["startTimeUnixNano"]) == int((MS0 + 920) * 1e6)
        assert int(tool["endTimeUnixNano"]) - int(tool["startTimeUnixNano"]) == 700_000_000
        assert root["events"][0]["name"] == "agentforge.guardrail"

    def test_langsmith_reads_run_types_provider_and_thread(self):
        root, chat, tool, _ = tracing.build_spans(_run(), AGENT, include_content=False, provider="anthropic",
                                                  conversation_id="conv-1")
        assert [_attrs(s)["langsmith.span.kind"] for s in (root, chat, tool)] == ["chain", "llm", "tool"]
        r, c = _attrs(root), _attrs(chat)
        assert r["gen_ai.system"] == c["gen_ai.system"] == "anthropic"
        assert r["gen_ai.usage.total_tokens"] == "2280" and c["gen_ai.usage.total_tokens"] == "1050"
        assert r["langsmith.metadata.run_id"] == _run().id
        assert r["langsmith.metadata.thread_id"] == "conv-1"
        assert r["langsmith.metadata.cost_usd"] == pytest.approx(0.0123)
        assert r["langsmith.metadata.credits_used"] == "2"
        assert "langsmith.metadata.thread_id" not in _attrs(tracing.build_spans(_run(), AGENT, include_content=False)[0])

    def test_content_is_opt_in(self):
        off = json.dumps(tracing.build_spans(_run(), AGENT, include_content=False))
        assert "price of X" not in off and "It costs" not in off and "X is $5" not in off
        on = tracing.build_spans(_run(), AGENT, include_content=True)
        r = _attrs(on[0])
        assert json.loads(r["gen_ai.input.messages"])[0]["parts"][0]["content"] == "Find the price of X"
        assert _attrs(on[2])["gen_ai.tool.call.result"] == "X is $5"

    def test_ids_are_stable_and_children_join_parent_trace(self):
        a = tracing.build_spans(_run(), AGENT, include_content=False)
        b = tracing.build_spans(_run(), AGENT, include_content=False)
        assert [s["spanId"] for s in a] == [s["spanId"] for s in b]
        child = _run(id="77777777-1111-4222-8333-444455556666", root_run_id=_run().id, parent_run_id=_run().id)
        cs = tracing.build_spans(child, AGENT, include_content=False)
        assert cs[0]["traceId"] == a[0]["traceId"]
        assert cs[0]["parentSpanId"] == a[0]["spanId"]

    def test_workflow_steps_and_their_delegates_share_the_workflow_trace(self):
        wf_run = SimpleNamespace(
            id="99999999-1111-4222-8333-444455556666", workflow_id="w1", input="Plan a launch", result="Done.",
            status="success", error_message=None, started_at=T0, created_at=T0,
            completed_at=T0 + timedelta(seconds=9), duration_ms=9000, total_steps=2, total_cost=0.05,
            total_credits_used=4)
        [workflow] = tracing.build_workflow_spans(wf_run, "Launch", include_content=True)
        assert workflow["name"] == "workflow Launch" and "parentSpanId" not in workflow
        assert workflow["traceId"] == wf_run.id.replace("-", "")
        w = _attrs(workflow)
        assert w["langsmith.span.kind"] == "chain" and w["agentforge.credits_used"] == "4"
        assert json.loads(w["gen_ai.input.messages"])[0]["parts"][0]["content"] == "Plan a launch"
        assert "Plan a launch" not in json.dumps(tracing.build_workflow_spans(wf_run, "Launch", include_content=False))

        step = tracing.build_spans(_run(), AGENT, include_content=False, workflow_run_id=wf_run.id)
        assert step[0]["traceId"] == workflow["traceId"] and step[0]["parentSpanId"] == workflow["spanId"]
        delegate = _run(id="77777777-1111-4222-8333-444455556666", root_run_id=_run().id, parent_run_id=_run().id)
        child = tracing.build_spans(delegate, AGENT, include_content=False, workflow_run_id=wf_run.id)
        assert child[0]["traceId"] == workflow["traceId"] and child[0]["parentSpanId"] == step[0]["spanId"]

    def test_failed_run_and_tool_error(self):
        run = _run(status="error", error_message="Budget limit exceeded for this run")
        run.steps[0]["tool_calls"][0]["is_error"] = True
        spans = tracing.build_spans(run, AGENT, include_content=False)
        assert spans[0]["status"]["code"] == tracing.STATUS_ERROR
        assert _attrs(spans[0])["error.type"] == "agent_error"
        assert spans[2]["status"]["code"] == tracing.STATUS_ERROR

    def test_old_runs_without_timings_are_laid_out_in_order(self):
        run = _run()
        for s in run.steps:
            s.pop("started_at")
            for tc in s["tool_calls"]:
                tc.pop("started_at"), tc.pop("duration_ms")
        spans = tracing.build_spans(run, AGENT, include_content=False)
        starts = [int(s["startTimeUnixNano"]) for s in spans[1:]]
        assert starts == sorted(starts)

    def test_payload_cap_drops_content(self):
        run = _run(result="x" * 3000)
        for i in range(400):
            run.steps[0]["tool_calls"].append({"id": f"t{i}", "name": "web_search", "input": {"q": "y" * 3000},
                                               "result": "z" * 3000, "is_error": False})
        body = tracing.encode(run, AGENT, include_content=True)
        assert len(body) <= tracing.MAX_PAYLOAD
        assert b"zzzz" not in body
        doc = json.loads(body)
        assert doc["resourceSpans"][0]["scopeSpans"][0]["scope"]["name"] == "agentforge"


class TestDestinations:
    def test_traces_url(self):
        assert tracing.traces_url("https://cloud.langfuse.com/api/public/otel") == \
            "https://cloud.langfuse.com/api/public/otel/v1/traces"
        assert tracing.traces_url("https://api.honeycomb.io/v1/traces/") == "https://api.honeycomb.io/v1/traces"

    @pytest.mark.parametrize("url", ["http://x.com", "ftp://x.com", "https://u:p@x.com/v1", "https://x.com/?a=1",
                                     "https:///nohost"])
    def test_endpoint_shape(self, url):
        with pytest.raises(ValueError):
            tracing.check_endpoint(url)

    def test_headers_validation(self):
        TraceExportCreate(name="L", endpoint="https://x.com", headers={"Authorization": "Basic a"})
        for bad in ({"Host": "a"}, {"Content-Type": "x"}, {"Bad Name": "x"}, {"X-A": "a\nb"},
                    {f"X-{i}": "v" for i in range(11)}):
            with pytest.raises(ValueError):
                TraceExportCreate(name="L", endpoint="https://x.com", headers=bad)

    @pytest.mark.asyncio
    async def test_send_refuses_private_addresses(self, monkeypatch):
        from app.config import get_settings
        monkeypatch.setattr(get_settings(), "DEBUG", False)
        for url in ("https://127.0.0.1/v1/traces", "https://169.254.169.254/v1/traces", "https://localhost/v1/traces"):
            with pytest.raises(tracing.SendError, match="private|internal"):
                await tracing.send(url, {}, b"{}")

    def test_env_headers(self):
        assert tracing.parse_env_headers("Authorization=Basic%20abc,x-team=k=v , bad") == \
            {"Authorization": "Basic abc", "x-team": "k=v"}
