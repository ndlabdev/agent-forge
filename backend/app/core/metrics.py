"""Lightweight Prometheus metrics using prometheus_client.

Exposes:
- HTTP request latency histogram (by method, path, status)
- HTTP requests total counter
- Active WebSocket connections gauge
- Celery task latency histogram
- LLM request latency histogram (by provider)
- LLM prompt tokens counter (total / cache read / cache write)
"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.requests import Request
from starlette.responses import Response

# ── HTTP metrics ──────────────────────────────────────────────────────────────

http_requests_total = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)

http_request_duration_seconds = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

# ── WebSocket metrics ─────────────────────────────────────────────────────────

ws_active_connections = Gauge(
    "ws_active_connections",
    "Number of active WebSocket connections",
)

# ── Celery / task metrics ─────────────────────────────────────────────────────

task_duration_seconds = Histogram(
    "task_duration_seconds",
    "Celery task execution time in seconds",
    ["task_name"],
    buckets=(0.1, 0.5, 1.0, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0),
)

# ── LLM provider metrics ─────────────────────────────────────────────────────

llm_request_duration_seconds = Histogram(
    "llm_request_duration_seconds",
    "LLM API call latency in seconds",
    ["provider", "model"],
    buckets=(0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0),
)

llm_requests_total = Counter(
    "llm_requests_total",
    "Total LLM API calls",
    ["provider", "model", "status"],
)

# kind: "input" (total prompt tokens), "cache_read", "cache_write".
# Cache hit rate = cache_read / input.
llm_prompt_tokens_total = Counter(
    "llm_prompt_tokens_total",
    "LLM prompt tokens, split by prompt-cache usage",
    ["provider", "model", "kind"],
)

# ── Endpoint ──────────────────────────────────────────────────────────────────


async def metrics_endpoint(request: Request) -> Response:
    """Serve Prometheus metrics at /metrics."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )
