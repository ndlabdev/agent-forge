"""Time-to-first-token work: query-embedding cache / prewarm, skipping recall
for agents with nothing to recall, the knowledge prefetch gate, and run
event replay (docs/perf/ttft.md, T1–T7)."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.core import query_embedding as qe
from app.core import run_events


class FakeRedis:
    def __init__(self):
        self.kv: dict[str, str] = {}
        self.lists: dict[str, list[str]] = {}
        self.published: list[tuple[str, str]] = []

    async def get(self, k):
        return self.kv.get(k)

    async def set(self, k, v, ex=None, nx=False):
        if nx and k in self.kv:
            return False
        self.kv[k] = v
        return True

    async def delete(self, k):
        self.kv.pop(k, None)

    async def publish(self, ch, msg):
        self.published.append((ch, msg))

    async def eval(self, script, numkeys, seq_key, log_key, channel, body, maxlen, ttl):
        seq = int(self.kv.get(seq_key, 0)) + 1
        self.kv[seq_key] = str(seq)
        msg = '{"seq":' + str(seq) + "," + body
        self.lists.setdefault(log_key, []).append(msg)
        self.lists[log_key] = self.lists[log_key][-int(maxlen):]
        self.published.append((channel, msg))
        return seq

    async def lrange(self, k, a, b):
        return list(self.lists.get(k, []))


@pytest.fixture
def redis(monkeypatch):
    r = FakeRedis()

    async def get_r():
        return r
    monkeypatch.setattr(qe, "_redis", get_r)
    return r


@pytest.fixture
def embed_calls(monkeypatch):
    calls: list[str] = []

    async def fake_embed(text):
        calls.append(text)
        await asyncio.sleep(0.05)
        return [0.25, -0.5, 1.0]
    monkeypatch.setattr(qe.embeddings, "embed_query", fake_embed)
    return calls


# ── T1 / T2: cache + prewarm ─────────────────────────────────


@pytest.mark.asyncio
async def test_cache_hit_skips_the_provider(redis, embed_calls):
    assert await qe.get("Giá sạc DC?") == [0.25, -0.5, 1.0]
    assert await qe.get("Giá sạc DC?") == [0.25, -0.5, 1.0]
    assert embed_calls == ["Giá sạc DC?"]
    assert all(k.startswith("qemb:") and "Giá" not in k for k in redis.kv)  # hashed key, no text


@pytest.mark.asyncio
async def test_key_depends_on_the_embedding_model(redis, embed_calls, monkeypatch):
    k1 = qe._key("hello")
    monkeypatch.setattr(qe.embeddings, "model_id", lambda: "openai/text-embedding-3-small@1536")
    assert qe._key("hello") != k1


@pytest.mark.asyncio
async def test_engine_waits_for_the_api_prewarm(redis, embed_calls):
    qe.prewarm("Câu hỏi")
    await asyncio.sleep(0)  # prewarm has set its in-flight marker
    assert await qe.get("Câu hỏi") == [0.25, -0.5, 1.0]
    assert embed_calls == ["Câu hỏi"]  # one call, shared


@pytest.mark.asyncio
async def test_failed_prewarm_lets_the_engine_compute(redis, monkeypatch):
    async def boom(text):
        raise RuntimeError("provider down")
    monkeypatch.setattr(qe.embeddings, "embed_query", boom)
    await qe._prewarm("x")
    assert redis.kv == {}  # no stale "pending" left behind

    async def ok(text):
        return [1.0]
    monkeypatch.setattr(qe.embeddings, "embed_query", ok)
    assert await qe.get("x") == [1.0]


@pytest.mark.asyncio
async def test_stuck_marker_times_out(redis, embed_calls, monkeypatch):
    monkeypatch.setattr(qe, "WAIT_SECONDS", 0.1)
    redis.kv[qe._key("q")] = qe._PENDING  # an API process died mid-prewarm
    assert await qe.get("q") == [0.25, -0.5, 1.0]


@pytest.mark.asyncio
async def test_redis_down_still_embeds(monkeypatch, embed_calls):
    async def no_redis():
        raise ConnectionError("down")
    monkeypatch.setattr(qe, "_redis", no_redis)
    assert await qe.get("q") == [0.25, -0.5, 1.0]


# ── T3: no prewarm of raw text for guardrails "hide" ─────────


@pytest.mark.asyncio
async def test_api_doesnt_prewarm_hide_or_research(monkeypatch):
    from app.api.v1 import runs
    started: list[str] = []
    monkeypatch.setattr(qe, "prewarm", lambda text: started.append(text))

    async def yes(*a, **k):
        return True
    monkeypatch.setattr(qe, "has_recall_sources", yes)
    plain = SimpleNamespace(id="a", guardrails=None)
    hide = SimpleNamespace(id="a", guardrails={"pii": {"input": "hide"}})
    block = SimpleNamespace(id="a", guardrails={"pii": {"input": "block"}})
    await runs._prewarm_query_embedding(None, plain, "Email a@b.co", "standard")
    await runs._prewarm_query_embedding(None, hide, "Email a@b.co", "standard")
    await runs._prewarm_query_embedding(None, block, "Email a@b.co", "standard")
    await runs._prewarm_query_embedding(None, plain, "deep question", "research")
    assert started == ["Email a@b.co"]


# ── T4: skip the embedding when there's nothing to recall ────


@pytest.mark.asyncio
async def test_engine_skips_embedding_without_recall_sources(monkeypatch):
    from app.core import engine as engine_mod
    calls = []

    async def none(*a, **k):
        return False

    async def some(*a, **k):
        return True

    async def fake_get(text):
        calls.append(text)
        return [0.1]

    async def nothing(*a, **k):
        return []
    monkeypatch.setattr(engine_mod.context.query_embedding, "get", fake_get)
    monkeypatch.setattr(engine_mod.context.examples, "recall", nothing)

    class _DB:
        def begin_nested(self):
            class _C:
                async def __aenter__(s):
                    return s

                async def __aexit__(s, *a):
                    return False
            return _C()

    agent = SimpleNamespace(id="a", system_prompt="s", prompt_template_id=None)
    run = SimpleNamespace(id="r", task="hello", attachments=None)
    for has, expected in ((none, 0), (some, 1)):
        calls.clear()
        monkeypatch.setattr(engine_mod.context.query_embedding, "has_recall_sources", has)
        await engine_mod.context.build_initial_context(
            agent=agent, run=run, db=_DB(), user_tier="pro", history=None,
            model="m", tool_count=0, kb_ids=[], registry=engine_mod.context.SourceRegistry())
        assert len(calls) == expected


# ── T4b: TTFT is the first text the user sees, not a tool call ──


def test_ttft_counts_tool_only_steps(monkeypatch):
    import time as _t
    from app.core import engine as engine_mod
    from app.core import run_timing
    seen = []
    monkeypatch.setattr(run_timing.RunTimer, "first_token", lambda self, mode="stream": seen.append(mode))
    timer = run_timing.start(SimpleNamespace(id="r", created_at=None))
    t1 = _t.perf_counter() - 1.0              # step 1 (search_knowledge) took ~1 s
    engine_mod.llm_call._tool_step(t1)
    engine_mod.llm_call._tool_step(_t.perf_counter())  # a second tool step doesn't move the start
    t2 = _t.perf_counter() - 0.2
    engine_mod.llm_call._first_output(t2, "stream")
    assert seen == ["stream_after_tools"]
    assert 0.75 < timer.phases["tool_steps"] < 0.9 and 0.15 < timer.phases["llm_first_token"] < 0.4


# ── T5: knowledge prefetch gate ──────────────────────────────


def _row(i, dist, keyword_hit=False):
    return SimpleNamespace(id=f"c{i}", content=f"passage {i}", context=None, kb_id="kb", doc_id="d",
                           chunk_index=i, filename="f.md", rrf=0.1, keyword_hit=keyword_hit, dist=dist)


@pytest.mark.asyncio
@pytest.mark.parametrize("origin, dists, reranked, keyword", [
    ("prefetch", [0.45, 0.5], False, set()),                       # nothing close → gated
    ("prefetch", [0.25, 0.5], False, set()),                       # ≤ 5 candidates → distance cutoff ("few")
    ("prefetch", [0.25, 0.3, 0.35, 0.38, 0.4, 0.5], True, set()),  # more candidates than returned → reranked
    ("tool", [0.45, 0.5], True, set()),                            # the model's own search is never gated
    # A passage matched by its words (an order number, a code) is never lost to a shortcut:
    ("prefetch", [0.45, 0.9], True, {1}),                          # nothing close, but a keyword hit → reranked
    ("prefetch", [0.25, 0.9], True, {1}),                          # few, but the keyword hit is past the cutoff → reranked
    ("prefetch", [0.25, 0.5], False, {0}),                         # keyword hit within the cutoff → "few" still applies
])
async def test_prefetch_gate(monkeypatch, origin, dists, reranked, keyword):
    from app.core import kb
    called = []

    async def fake_rerank(query, passages):
        called.append(len(passages))
        return [0.9] * len(passages)

    async def no_named(*a, **k):
        return []

    class _DB:
        async def execute(self, stmt, params=None):
            return SimpleNamespace(all=lambda: [_row(i, d, i in keyword) for i, d in enumerate(dists)])
    monkeypatch.setattr("app.core.rerank.rerank", fake_rerank)
    monkeypatch.setattr(kb, "_named_doc_ids", no_named)
    stats = {}
    hits = await kb.recall_kb(_DB(), ["kb"], "q", [0.1, 0.2], origin=origin, stats=stats)
    assert bool(called) == reranked
    if not reranked and min(dists) > 0.4:
        assert hits == [] and stats["rerank"] == "gated"
    if not reranked and min(dists) <= 0.4:
        assert stats["rerank"] == "few" and [h.distance for h in hits] == [0.25]  # 0.5 > the 0.42 cutoff
    if reranked and keyword:
        assert any(h.metadata["keyword_hit"] for h in hits)  # the keyword hit came back


# ── T6 / T7: event log + replay ─────────────────────────────


@pytest.mark.asyncio
async def test_run_events_are_numbered_and_logged():
    r = FakeRedis()
    for i in range(3):
        await run_events.publish(r, "run:1", "text_delta", {"chunk": str(i)})
    await run_events.publish(r, "user:9", "notification", {})  # not a run channel: not logged
    log = await run_events.backlog(r, "run:1")
    assert [run_events.seq_of(m) for m in log] == [1, 2, 3]
    assert [json.loads(m)["data"]["chunk"] for m in log] == ["0", "1", "2"]
    assert await run_events.backlog(r, "user:9") == []
    assert r.published[-1] == ("user:9", '{"event": "notification", "data": {}}')


class _PubSub:
    """Delivers the given live messages after subscribe."""

    def __init__(self, live):
        self.live = live

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def subscribe(self, ch):
        pass

    async def listen(self):
        yield {"type": "subscribe", "data": 1}
        for m in self.live:
            yield {"type": "message", "data": m}


class _WS:
    def __init__(self):
        self.sent: list[str] = []

    async def send_text(self, t):
        self.sent.append(t)

    async def close(self, code=None):
        pass


@pytest.mark.asyncio
async def test_websocket_replays_then_continues_without_duplicates(monkeypatch):
    from app.api.v1 import runs
    r = FakeRedis()
    for i in range(3):  # streamed before the client subscribed
        await run_events.publish(r, "run:7", "text_delta", {"chunk": f"t{i}"})
    log = await run_events.backlog(r, "run:7")
    await run_events.publish(r, "run:7", "text_delta", {"chunk": "t3"})
    await run_events.publish(r, "run:7", "done", {"status": "success"})
    live = [log[2], *[m for _, m in r.published[-2:]]]  # seq 3 arrives live too (subscribe/backlog overlap)
    r.pubsub = lambda: _PubSub(live)

    async def get_r():
        return r
    monkeypatch.setattr(runs, "get_pubsub_redis", get_r)
    ws = _WS()
    await runs._ws_subscribe_and_forward(ws, "run:7", timeout=5)
    events = [json.loads(m) for m in ws.sent]
    assert [e["seq"] for e in events] == [1, 2, 3, 4, 5]
    assert "".join(e["data"].get("chunk", "") for e in events) == "t0t1t2t3"
    assert events[-1]["event"] == "done"


@pytest.mark.asyncio
async def test_finished_run_replays_done_and_closes(monkeypatch):
    from app.api.v1 import runs
    r = FakeRedis()
    await run_events.publish(r, "run:8", "text_delta", {"chunk": "hi"})
    await run_events.publish(r, "run:8", "done", {"status": "success"})
    r.pubsub = lambda: _PubSub([])  # nothing live any more: the client came too late

    async def get_r():
        return r
    monkeypatch.setattr(runs, "get_pubsub_redis", get_r)
    ws = _WS()
    await asyncio.wait_for(runs._ws_subscribe_and_forward(ws, "run:8", timeout=5), 2)  # no hang
    assert [json.loads(m)["event"] for m in ws.sent] == ["text_delta", "done"]
