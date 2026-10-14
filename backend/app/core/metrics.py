"""Lightweight Prometheus metrics using prometheus_client.

Exposes:
- HTTP request latency histogram (by method, path, status)
- HTTP requests total counter
- Active WebSocket connections gauge
- Celery task latency histogram
- LLM request latency histogram (by provider)
- LLM prompt tokens counter (total / cache read / cache write)
- RAG: retrieval latency / outcome, reranker fallbacks, embedding failures,
  cited answers
- Batches: tasks recorded by outcome, batches ended by outcome, tasks the
  sweep had to record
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
    multiprocess_mode="livesum",  # summed over live uvicorn workers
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

# ── RAG metrics ──────────────────────────────────────────────────────────────

# origin: "prefetch" (task-based, before step 1) or "tool" (search_knowledge).
rag_retrieval_duration_seconds = Histogram(
    "rag_retrieval_duration_seconds",
    "Knowledge retrieval latency (hybrid SQL + rerank) in seconds",
    ["origin"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0),
)

# outcome: "hit" (≥ 1 passage kept) or "empty" (nothing relevant enough).
rag_retrievals_total = Counter(
    "rag_retrievals_total",
    "Knowledge retrievals by outcome",
    ["origin", "outcome"],
)

# outcome: "ok", "fallback" (reranker failed → distance cutoff), "disabled".
rag_rerank_total = Counter(
    "rag_rerank_total",
    "Reranker calls by outcome",
    ["outcome"],
)

rag_embedding_failures_total = Counter(
    "rag_embedding_failures_total",
    "Embedding requests that failed after retries",
    ["kind"],
)

# Tokens spent by retrieval helpers (platform cost, not billed to runs).
# purpose: "embedding" | "rerank" | "contextualize"; kind: "input" | "output".
rag_helper_tokens_total = Counter(
    "rag_helper_tokens_total",
    "Tokens used by RAG helper calls",
    ["purpose", "kind"],
)

# For runs that were shown knowledge sources: did the answer cite any?
rag_answers_total = Counter(
    "rag_answers_total",
    "Answers of runs with knowledge sources, by whether they cite them",
    ["cited"],
)

# ── Image generation ─────────────────────────────────────────────────────────

# outcome: "ok" (counted per image) or an ImageGenError kind
# ("blocked", "quota", "auth", "unavailable", "invalid").
image_generations_total = Counter(
    "image_generations_total",
    "Image generation results by provider",
    ["provider", "outcome"],
)

image_generation_duration_seconds = Histogram(
    "image_generation_duration_seconds",
    "Image generation latency in seconds (successful calls)",
    ["provider"],
    buckets=(2.0, 5.0, 10.0, 20.0, 30.0, 60.0, 90.0, 150.0),
)

# ── Deep Research ─────────────────────────────────────────────────────────────

# outcome: "ok" | "no_sources" | "error" | "timeout"
research_runs_total = Counter(
    "research_runs_total",
    "Deep Research runs by depth and outcome",
    ["depth", "outcome"],
)

research_duration_seconds = Histogram(
    "research_duration_seconds",
    "Deep Research wall-clock time in seconds (completed runs)",
    ["depth"],
    buckets=(30, 60, 120, 240, 480, 900, 1200, 1800),
)

# Plans drafted for review (POST /agents/{id}/research/plan); outcome: ok | error
research_plans_total = Counter(
    "research_plans_total",
    "Deep Research plans drafted for review",
    ["outcome"],
)

# outcome: "useful" (notes extracted), "irrelevant", "failed" (fetch error)
research_pages_total = Counter(
    "research_pages_total",
    "Pages read by Deep Research",
    ["outcome"],
)

# ── Time to first token (core/run_timing.py) ─────────────────────────────────

_TTFT_BUCKETS = (0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 20, 30, 60)

run_ttft_seconds = Histogram(
    "run_ttft_seconds",
    "Time from a run's creation to the first text the user sees",
    # stream (first token) | stream_after_tools (first token after steps that only called tools)
    # | response (first answer, no streaming)
    ["mode"],
    buckets=_TTFT_BUCKETS,
)

run_startup_phase_seconds = Histogram(
    "run_startup_phase_seconds",
    "Time spent in each phase before a run's first model output",
    ["phase"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 4, 8, 15, 30),
)

# ── Endpoint ──────────────────────────────────────────────────────────────────


async def metrics_endpoint(request: Request) -> Response:
    """Serve Prometheus metrics at /metrics.

    With several uvicorn workers (PROMETHEUS_MULTIPROC_DIR set), every
    process writes its samples to that directory and this aggregates all of
    them — otherwise a scrape would see one random worker's numbers."""
    import os
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        from prometheus_client import CollectorRegistry, multiprocess
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        content = generate_latest(registry)
    else:
        content = generate_latest()
    return Response(content=content, media_type=CONTENT_TYPE_LATEST)


# ── Batch runs (workers/batch_runner.py) ──────────────────────────────────────

batch_items_total = Counter(
    "batch_items_total",
    "Batch tasks whose run ended, by outcome",
    ["status"],  # success | error | timeout
)

batches_ended_total = Counter(
    "batches_ended_total",
    "Batches that stopped handing out tasks, by how",
    ["outcome"],  # completed | stopped
)

# Should stay near zero: every count is a run whose worker never told its
# batch (it died, or the call failed) — or a run that was lost.
batch_sweep_repairs_total = Counter(
    "batch_sweep_repairs_total",
    "Batch tasks the sweep recorded because nothing else had",
)


# ── Agent memory (core/memory.py) ─────────────────────────────────────────────

memory_facts_total = Counter(
    "memory_facts_total",
    "Facts about a person the agent tried to keep, by outcome",
    # saved | updated | refused_outside | refused_limit | refused_secret | refused_other
    ["outcome"],
)

memory_recalled_total = Counter(
    "memory_recalled_total",
    "Memory items put in front of the model, by kind",
    ["kind"],  # note | person
)

memory_pruned_total = Counter(
    "memory_pruned_total",
    "Memory rows deleted when they expired, by kind",
    ["kind"],  # legacy | person
)


# ── Evals (workers/eval_runner.py) ────────────────────────────────────────────

eval_cases_total = Counter(
    "eval_cases_total",
    "Eval cases scored, by how their run ended and whether they passed",
    ["status", "passed"],  # status: success | error | timeout
)

evals_ended_total = Counter(
    "evals_ended_total",
    "Evals that ended, by status",
    ["status"],  # completed | partial | failed | cancelled
)

# Should stay near zero: cases whose run ended without being scored, a scorer
# that died, or a run that went missing.
eval_sweep_repairs_total = Counter(
    "eval_sweep_repairs_total",
    "Eval cases the sweep repaired because nothing else had",
)
