"""Run traces in OpenTelemetry form (GenAI semantic conventions), sent over
OTLP/HTTP JSON to Langfuse, LangSmith, Grafana, Honeycomb, Jaeger, an OTel
Collector…

A trace is built after the run ends, from what the run stored: one
`invoke_agent` span for the run, a `chat` span per model call and an
`execute_tool` span per tool call (timings recorded by the engine). Nothing
on the engine's hot path, and failed / timed-out runs get a trace too.

IDs are derived, not random: the trace id is the root run's UUID and span
ids hash (run id, position) — re-sending a run never duplicates spans, and
a delegated child run lands in its parent's trace. The runs of a workflow
share one trace, named by the workflow run, under a `workflow` span that is
sent when the workflow ends.

Prompts, answers and tool arguments/results are only included when the
destination opts in (semconv makes content opt-in too), cut to 4 KB each.
Stored steps are already free of typed secrets, and of PII when the agent's
guardrails hide or mask it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

SCOPE = {"name": "agentforge", "version": "1.0.0"}
MAX_CONTENT = 4_000
MAX_PAYLOAD = 1_000_000
KIND_INTERNAL, KIND_CLIENT = 1, 3
STATUS_OK, STATUS_ERROR = 1, 2

_PROVIDER = {"anthropic": "anthropic", "openai": "openai", "google": "gcp.gemini"}
_FINISH = {"end_turn": "stop", "tool_use": "tool_call", "max_tokens": "length", "refusal": "content_filter"}


# ── ids & attributes ─────────────────────────────────────────────────────

def trace_id_of(run: Any, workflow_run_id: str | None = None) -> str:
    root = workflow_run_id or getattr(run, "root_run_id", None) or run.id
    try:
        return uuid.UUID(str(root)).hex
    except ValueError:
        return hashlib.sha256(str(root).encode()).hexdigest()[:32]


def span_id(run_id: str, *parts: Any) -> str:
    raw = ":".join([str(run_id), *map(str, parts)])
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _value(v: Any) -> dict:
    if isinstance(v, bool):
        return {"boolValue": v}
    if isinstance(v, int):
        return {"intValue": str(v)}
    if isinstance(v, float):
        return {"doubleValue": v}
    if isinstance(v, (list, tuple)):
        return {"arrayValue": {"values": [_value(x) for x in v]}}
    return {"stringValue": str(v)}


def _attrs(d: dict) -> list[dict]:
    return [{"key": k, "value": _value(v)} for k, v in d.items() if v is not None and v != ""]


def _cut(text: Any) -> str:
    s = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False, default=str)
    return s if len(s) <= MAX_CONTENT else s[:MAX_CONTENT] + "…"


def _messages(role: str, text: str) -> str:
    # gen_ai.input.messages / gen_ai.output.messages: JSON-encoded message list.
    return _cut(json.dumps([{"role": role, "parts": [{"type": "text", "content": _cut(text)}]}], ensure_ascii=False))


def _ns(ms: float) -> str:
    return str(int(ms * 1_000_000))


def _ms(ts: Any) -> float | None:
    if isinstance(ts, datetime):
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return ts.timestamp() * 1000
    return None


# ── building ─────────────────────────────────────────────────────────────

def build_spans(run: Any, agent: Any, *, include_content: bool, provider: str | None = None,
                conversation_id: str | None = None, workflow_run_id: str | None = None) -> list[dict]:
    """workflow_run_id: the workflow run this run (or the root of its
    delegation tree) is a step of — its trace is the workflow's."""
    steps = [s for s in (run.steps or []) if isinstance(s, dict)]
    start = _ms(run.started_at) or _ms(run.created_at) or 0.0
    end = _ms(run.completed_at) or (start + (run.duration_ms or 0))
    tid = trace_id_of(run, workflow_run_id)
    root = span_id(run.id, "run")
    failed = str(run.status) in ("error", "timeout")
    provider_name = _PROVIDER.get(provider or "", provider)

    in_tok = sum(int(s.get("input_tokens") or 0) for s in steps)
    out_tok = sum(int(s.get("output_tokens") or 0) for s in steps)
    root_attrs: dict[str, Any] = {
        "gen_ai.operation.name": "invoke_agent",
        "gen_ai.agent.id": agent.id if agent else run.agent_id,
        "gen_ai.agent.name": getattr(agent, "name", None),
        "gen_ai.provider.name": provider_name,
        "gen_ai.system": provider_name,
        "gen_ai.request.model": run.model_used,
        "gen_ai.usage.input_tokens": in_tok,
        "gen_ai.usage.output_tokens": out_tok,
        "gen_ai.usage.total_tokens": in_tok + out_tok,
        "gen_ai.conversation.id": conversation_id,
        "agentforge.run.id": run.id,
        "agentforge.run.status": str(run.status),
        "agentforge.run.mode": getattr(run, "mode", None),
        "agentforge.run.origin": getattr(run, "origin", None),
        "agentforge.cost_usd": float(run.total_cost or 0),
        "agentforge.credits_used": int(run.credits_used or 0),
        "agentforge.structured_output": getattr(run, "output", None) is not None or None,
        "error.type": ("timeout" if str(run.status) == "timeout" else "agent_error") if failed else None,
        # LangSmith: the run type isn't derived from invoke_agent, and metadata
        # is what its filters and conversation threads read.
        "langsmith.span.kind": "chain",
        "langsmith.metadata.run_id": run.id,
        "langsmith.metadata.thread_id": conversation_id,
        "langsmith.metadata.cost_usd": float(run.total_cost or 0),
        "langsmith.metadata.credits_used": int(run.credits_used or 0),
    }
    if include_content:
        root_attrs["gen_ai.input.messages"] = _messages("user", run.task or "")
        if run.result:
            root_attrs["gen_ai.output.messages"] = _messages("assistant", run.result)
        root_attrs["langfuse.observation.input"] = _cut(run.task or "")
        if run.result:
            root_attrs["langfuse.observation.output"] = _cut(run.result)

    events = [
        {"timeUnixNano": _ns(end), "name": "agentforge.guardrail",
         "attributes": _attrs({f"agentforge.guardrail.{k}": (json.dumps(v) if isinstance(v, dict) else v)
                               for k, v in ev.items()})}
        for ev in (getattr(run, "guardrail_events", None) or []) if isinstance(ev, dict)
    ]
    if getattr(run, "parent_run_id", None):
        parent = span_id(run.parent_run_id, "run")
    else:
        parent = workflow_span_id(workflow_run_id) if workflow_run_id else None
    spans: list[dict] = [{
        "traceId": tid, "spanId": root, **({"parentSpanId": parent} if parent else {}),
        "name": f"invoke_agent {getattr(agent, 'name', None) or 'agent'}", "kind": KIND_INTERNAL,
        "startTimeUnixNano": _ns(start), "endTimeUnixNano": _ns(max(end, start)),
        "attributes": _attrs(root_attrs), "events": events,
        "status": {"code": STATUS_ERROR, "message": (run.error_message or "")[:300]} if failed else {"code": STATUS_OK},
    }]

    cursor = start  # old runs have no recorded start times: lay steps out in order
    for i, s in enumerate(steps):
        s_start = float(s.get("started_at") or cursor)
        s_end = s_start + float(s.get("latency_ms") or 0)
        model = s.get("model") or run.model_used
        attrs: dict[str, Any] = {
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": provider_name,
            "gen_ai.system": provider_name,
            "gen_ai.request.model": model,
            "gen_ai.response.model": model,
            "gen_ai.usage.input_tokens": int(s.get("input_tokens") or 0),
            "gen_ai.usage.output_tokens": int(s.get("output_tokens") or 0),
            "gen_ai.usage.total_tokens": int(s.get("input_tokens") or 0) + int(s.get("output_tokens") or 0),
            "gen_ai.usage.cache_read.input_tokens": int(s.get("cache_read_tokens") or 0) or None,
            "gen_ai.usage.cache_creation.input_tokens": int(s.get("cache_write_tokens") or 0) or None,
            "gen_ai.response.finish_reasons": [_FINISH.get(s.get("stop_reason"), s.get("stop_reason") or "stop")],
            "agentforge.step": s.get("step", i + 1),
            "agentforge.cost_usd": float(s.get("cost") or 0),
            "langsmith.span.kind": "llm",
        }
        if include_content and s.get("output"):
            attrs["gen_ai.output.messages"] = _messages("assistant", s["output"])
        step_events = []
        check = s.get("output_check")
        if isinstance(check, dict) and not check.get("valid"):
            step_events.append({"timeUnixNano": _ns(s_end), "name": "agentforge.output_schema.invalid",
                                "attributes": _attrs({"agentforge.errors": len(check.get("errors") or [])})})
        spans.append({
            "traceId": tid, "spanId": span_id(run.id, "step", i), "parentSpanId": root,
            "name": f"chat {model}", "kind": KIND_CLIENT,
            "startTimeUnixNano": _ns(s_start), "endTimeUnixNano": _ns(s_end), "attributes": _attrs(attrs),
            "events": step_events, "status": {"code": STATUS_OK},
        })
        t_cursor = s_end
        for j, tc in enumerate(s.get("tool_calls") or []):
            if not isinstance(tc, dict):
                continue
            t_start = float(tc.get("started_at") or t_cursor)
            t_end = t_start + float(tc.get("duration_ms") or 0)
            t_attrs: dict[str, Any] = {
                "gen_ai.operation.name": "execute_tool",
                "gen_ai.tool.name": tc.get("name"),
                "gen_ai.tool.call.id": tc.get("id"),
                "gen_ai.tool.type": "function",
                "error.type": "tool_error" if tc.get("is_error") else None,
                "langsmith.span.kind": "tool",
            }
            if include_content:
                t_attrs["gen_ai.tool.call.arguments"] = _cut(tc.get("input") or {})
                t_attrs["gen_ai.tool.call.result"] = _cut(tc.get("result") or "")
            spans.append({
                "traceId": tid, "spanId": span_id(run.id, "tool", i, j), "parentSpanId": root,
                "name": f"execute_tool {tc.get('name')}", "kind": KIND_INTERNAL,
                "startTimeUnixNano": _ns(t_start), "endTimeUnixNano": _ns(t_end), "attributes": _attrs(t_attrs),
                "status": {"code": STATUS_ERROR, "message": "tool returned an error"} if tc.get("is_error")
                else {"code": STATUS_OK},
            })
            t_cursor = t_end
        cursor = max(t_cursor, s_end)
    return spans


def workflow_span_id(workflow_run_id: str) -> str:
    return span_id(workflow_run_id, "workflow")


def build_workflow_spans(wf_run: Any, name: str | None, *, include_content: bool) -> list[dict]:
    """The root span of a workflow run's trace; its steps' runs hang under it."""
    start = _ms(wf_run.started_at) or _ms(wf_run.created_at) or 0.0
    end = _ms(wf_run.completed_at) or (start + (wf_run.duration_ms or 0))
    failed = str(wf_run.status) in ("error", "timeout")
    attrs: dict[str, Any] = {
        "agentforge.workflow.id": wf_run.workflow_id,
        "agentforge.workflow.name": name,
        "agentforge.workflow_run.id": wf_run.id,
        "agentforge.workflow_run.status": str(wf_run.status),
        "agentforge.workflow_run.steps": wf_run.total_steps,
        "agentforge.cost_usd": float(wf_run.total_cost or 0),
        "agentforge.credits_used": int(wf_run.total_credits_used or 0),
        "error.type": ("timeout" if str(wf_run.status) == "timeout" else "workflow_error") if failed else None,
        "langsmith.span.kind": "chain",
        "langsmith.metadata.workflow_run_id": wf_run.id,
    }
    if include_content:
        attrs["gen_ai.input.messages"] = _messages("user", wf_run.input or "")
        attrs["langfuse.observation.input"] = _cut(wf_run.input or "")
        if wf_run.result:
            attrs["gen_ai.output.messages"] = _messages("assistant", wf_run.result)
            attrs["langfuse.observation.output"] = _cut(wf_run.result)
    return [{
        "traceId": trace_id_of(wf_run), "spanId": workflow_span_id(wf_run.id),
        "name": f"workflow {name or 'workflow'}", "kind": KIND_INTERNAL,
        "startTimeUnixNano": _ns(start), "endTimeUnixNano": _ns(max(end, start)),
        "attributes": _attrs(attrs), "events": [],
        "status": {"code": STATUS_ERROR, "message": (wf_run.error_message or "")[:300]} if failed else {"code": STATUS_OK},
    }]


def encode_workflow(wf_run: Any, name: str | None, *, include_content: bool, service_name: str = "agentforge") -> bytes:
    return json.dumps(payload(build_workflow_spans(wf_run, name, include_content=include_content), service_name),
                      ensure_ascii=False).encode()


def payload(spans: list[dict], service_name: str = "agentforge") -> dict:
    return {"resourceSpans": [{
        "resource": {"attributes": _attrs({"service.name": service_name, "telemetry.sdk.name": "agentforge",
                                           "telemetry.sdk.language": "python"})},
        "scopeSpans": [{"scope": SCOPE, "spans": spans}],
    }]}


def encode(run: Any, agent: Any, *, include_content: bool, service_name: str = "agentforge", **kw: Any) -> bytes:
    """OTLP/HTTP JSON body, ≤ MAX_PAYLOAD (content is dropped if it doesn't fit)."""
    body = json.dumps(payload(build_spans(run, agent, include_content=include_content, **kw), service_name),
                      ensure_ascii=False).encode()
    if len(body) > MAX_PAYLOAD and include_content:
        body = json.dumps(payload(build_spans(run, agent, include_content=False, **kw), service_name)).encode()
    return body


# ── sending ──────────────────────────────────────────────────────────────

def traces_url(endpoint: str) -> str:
    """The OTLP/HTTP traces URL: '/v1/traces' is added when missing."""
    endpoint = endpoint.strip().rstrip("/")
    return endpoint if endpoint.endswith("/v1/traces") else endpoint + "/v1/traces"


def check_endpoint(url: str, *, allow_http: bool = False) -> str:
    """Shape check when a destination is saved (the network check — public
    address, pinned — happens on every send)."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in (("https", "http") if allow_http else ("https",)):
        raise ValueError("The endpoint must start with https://")
    if not parsed.hostname:
        raise ValueError("The endpoint needs a host name")
    if parsed.username or parsed.password:
        raise ValueError("Put credentials in a header, not in the URL")
    if parsed.query or parsed.fragment:
        raise ValueError("The endpoint can't have a query string or fragment")
    return url.strip()


class SendError(Exception):
    pass


async def send(url: str, headers: dict[str, str], body: bytes, *, trusted: bool = False, timeout: float = 10) -> int:
    """POST one OTLP/HTTP JSON request; returns the HTTP status.

    trusted=False (user destinations): the host must resolve to a public
    address and the connection is pinned to it (no DNS rebinding), no
    redirects. The response body is never read back to the user — only the
    status — so a destination can't be used to probe other servers.
    """
    from app.tools._ssrf import resolve_pinned, safe_async_client

    target, extra, ext = url, {}, {}
    if not trusted:
        try:
            target, host, ext = await resolve_pinned(url)
        except ValueError as exc:
            raise SendError(str(exc)[:200]) from exc
        extra = {"Host": host}
    async with safe_async_client(timeout=timeout) as client:
        try:
            resp = await client.post(target, content=body, extensions=ext,
                                     headers={**headers, **extra, "Content-Type": "application/json"})
        except Exception as exc:  # network errors: name only, no internals
            raise SendError(f"Couldn't reach the endpoint ({type(exc).__name__})") from exc
    return resp.status_code


def parse_env_headers(raw: str) -> dict[str, str]:
    """OTEL_EXPORTER_OTLP_HEADERS: 'k1=v1,k2=v2' (values may be URL-encoded)."""
    from urllib.parse import unquote
    out = {}
    for item in (raw or "").split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            if k.strip():
                out[k.strip()] = unquote(v.strip())
    return out
