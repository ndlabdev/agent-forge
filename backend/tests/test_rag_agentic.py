"""Phase 3: citations, agentic knowledge tools, native Claude citations,
learned examples. LLM, embeddings and DB access are faked."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.core import citations, examples
from app.core.citations import SourceRegistry, format_sources
from app.core.kb import RetrievedChunk


def _chunk(cid: str, content: str, *, filename="guide.md", section="Install", doc="d1", idx=0, kb="kb1"):
    return RetrievedChunk(content=content, distance=0.2, metadata={
        "chunk_id": cid, "kb_id": kb, "doc_id": doc, "chunk_index": idx, "filename": filename,
        "context": f"Section: {section}. More context." if section else None,
    })


class TestSourceRegistry:
    def test_ids_stable_per_chunk_and_title(self):
        reg = SourceRegistry()
        a = reg.add_chunk(_chunk("c1", "alpha"))
        b = reg.add_chunk(_chunk("c2", "beta", section=None))
        again = reg.add_chunk(_chunk("c1", "alpha"))
        assert (a.id, b.id, again.id) == ("S1", "S2", "S1")
        assert a.title == "guide.md › Install" and b.title == "guide.md"

    def test_cited_parses_markers_and_native_ids_in_order(self):
        reg = SourceRegistry()
        for i in range(1, 5):
            reg.add_chunk(_chunk(f"c{i}", f"text {i}"))
        text = "Install it [S2]. Then run [S1, S3]. Ignore [S99] and [note]."
        assert [s.id for s in reg.cited(text)] == ["S2", "S1", "S3"]
        assert [s.id for s in reg.cited("No markers", ["S4", "S4"])] == ["S4"]

    def test_state_roundtrip(self):
        reg = SourceRegistry()
        reg.add_chunk(_chunk("c1", "alpha"))
        restored = SourceRegistry.from_state(json.loads(json.dumps(reg.to_state())))
        assert restored.add_chunk(_chunk("c1", "alpha")).id == "S1"
        assert restored.add_chunk(_chunk("c9", "new")).id == "S2"

    def test_format_sources_includes_rule_and_ids(self):
        reg = SourceRegistry()
        block = format_sources([reg.add_chunk(_chunk("c1", "alpha"))])
        assert citations.CITATION_INSTRUCTION in block
        assert '<source id="S1" title="guide.md › Install">\nalpha\n</source>' in block
        assert format_sources([]) == ""

    def test_public_view_is_compact(self):
        src = SourceRegistry().add_chunk(_chunk("c1", "x " * 500))
        view = citations.public_view(src)
        assert set(view) == {"id", "title", "filename", "section", "kb_id", "doc_id", "chunk_index", "url", "snippet"}
        assert len(view["snippet"]) <= 300
        # Which passage, so the KB page can open it; a visitor never gets it.
        assert view["chunk_index"] == src.chunk_index is not None
        from app.core.widgets import visitor_sources
        assert visitor_sources([view]) == [{"title": view["title"]}]


@pytest.mark.asyncio
class TestKnowledgeTools:
    async def test_search_registers_sources_and_returns_payload(self, monkeypatch):
        from app.core import embeddings, kb
        from app.tools.knowledge import SearchKnowledgeTool

        async def fake_embed(q):
            return [0.1]

        seen = {}

        async def fake_recall(db, kb_ids, query, vector, n=5, **kw):
            seen.update(kb_ids=kb_ids, query=query, n=n, origin=kw["origin"])
            kw["stats"].update(candidates=7, rerank="ok", latency_ms=12)
            return [_chunk("c1", "Run npx sv create."), _chunk("c2", "Use --template.", idx=1)]

        class _Session:
            async def __aenter__(self):
                return object()

            async def __aexit__(self, *a):
                return False

        monkeypatch.setattr(embeddings, "embed_query", fake_embed)
        monkeypatch.setattr(kb, "recall_kb", fake_recall)
        monkeypatch.setattr("app.core.database.AsyncSessionFactory", lambda: _Session())

        reg = SourceRegistry()
        tool = SearchKnowledgeTool()
        tool.set_knowledge_context(["kb1"], reg)
        result = await tool.execute(query="create project", max_results=50)
        assert seen == {"kb_ids": ["kb1"], "query": "create project", "n": 8, "origin": "tool"}  # n clamped
        assert not result.is_error and '<source id="S1"' in result.content
        assert [r["id"] for r in result.metadata["search_results"]] == ["S1", "S2"]
        assert len(reg) == 2
        trace = result.metadata["retrieval"]
        assert trace["origin"] == "tool" and trace["candidates"] == 7 and trace["rerank"] == "ok"
        assert [(r["id"], r["title"]) for r in trace["results"]] == [
            ("S1", "guide.md › Install"), ("S2", "guide.md › Install"),
        ]

    async def test_search_no_results_and_no_kb(self, monkeypatch):
        from app.core import embeddings, kb
        from app.tools.knowledge import SearchKnowledgeTool

        async def fake_embed(q):
            return [0.1]

        async def empty(*a, **k):
            return []

        class _Session:
            async def __aenter__(self):
                return object()

            async def __aexit__(self, *a):
                return False

        monkeypatch.setattr(embeddings, "embed_query", fake_embed)
        monkeypatch.setattr(kb, "recall_kb", empty)
        monkeypatch.setattr("app.core.database.AsyncSessionFactory", lambda: _Session())
        tool = SearchKnowledgeTool()
        tool.set_knowledge_context(["kb1"], SourceRegistry())
        result = await tool.execute(query="x")
        assert not result.is_error and "No sufficiently relevant" in result.content
        assert "search_results" not in result.metadata
        assert result.metadata["retrieval"]["results"] == []  # empty searches are traced too

        bare = SearchKnowledgeTool()
        assert (await bare.execute(query="x")).is_error

    async def test_read_document_rejects_unknown_or_foreign_sources(self):
        from app.tools.knowledge import ReadDocumentTool
        reg = SourceRegistry()
        reg.add_chunk(_chunk("c1", "mine", kb="kb1"))
        reg.add_chunk(_chunk("c2", "foreign", kb="other"))
        tool = ReadDocumentTool()
        tool.set_knowledge_context(["kb1"], reg)
        assert (await tool.execute(source_id="S9")).is_error
        assert (await tool.execute(source_id="S2")).is_error


class TestAnthropicCitations:
    def test_search_results_become_search_result_blocks(self):
        from app.core.providers.anthropic_adapter import AnthropicAdapter
        msgs = AnthropicAdapter().format_tool_results([
            {"id": "t1", "result": "text", "is_error": False,
             "search_results": [{"id": "S1", "title": "guide.md › Install", "content": "Run it."}]},
            {"id": "t2", "result": "plain", "is_error": False},
        ])
        first, second = msgs[0]["content"]
        assert first["content"][0]["type"] == "text"
        block = first["content"][1]
        assert block == {
            "type": "search_result", "source": "S1", "title": "guide.md › Install",
            "content": [{"type": "text", "text": "Run it."}], "citations": {"enabled": True},
        }
        assert second["content"] == "plain"

    def test_native_citations_parsed_and_marked_inline(self):
        from app.core.providers.anthropic_adapter import _text_and_citations
        cite = SimpleNamespace(type="search_result_location", source="S2", cited_text="Run it.")
        blocks = [
            SimpleNamespace(type="text", text="To install, ", citations=None),
            SimpleNamespace(type="text", text="run npx sv create.", citations=[cite]),
            SimpleNamespace(type="text", text=" Done.", citations=None),
        ]
        text, ids = _text_and_citations(blocks)
        assert text == "To install, run npx sv create. [S2] Done."
        assert ids == ["S2"]

    def test_without_citations_text_joined_as_before(self):
        from app.core.providers.anthropic_adapter import _text_and_citations
        blocks = [SimpleNamespace(type="text", text="a"), SimpleNamespace(type="thinking", thinking=""),
                  SimpleNamespace(type="text", text="b")]
        assert _text_and_citations(blocks) == ("a\nb", [])


class TestExamples:
    def test_approach_condenses_tool_calls(self):
        steps = [
            {"tool_calls": [
                {"name": "web_search", "input": {"query": "refund policy " * 20}, "result": "Found 3 pages", "is_error": False},
                {"name": "http_request", "input": {"url": "x"}, "result": "boom", "is_error": True},
            ]},
            {"tool_calls": []},
        ]
        approach = examples.approach_from_steps(steps)
        lines = approach.splitlines()
        assert lines[0].startswith("- web_search(") and lines[0].endswith("→ Found 3 pages")
        assert lines[1].endswith("→ error")
        assert examples.approach_from_steps([]) is None

    def test_approach_capped(self):
        steps = [{"tool_calls": [{"name": f"t{i}", "input": {}, "result": "ok"} for i in range(20)]}]
        assert examples.approach_from_steps(steps).splitlines()[-1] == "- …"

    def test_format_for_prompt(self):
        ex = SimpleNamespace(task="Write weekly report", approach="- search(...) → ok", answer="Report body")
        block = examples.format_for_prompt([ex])
        assert block.startswith("<examples>") and "do not copy" in block
        assert "<task>Write weekly report</task>" in block and "<answer>Report body</answer>" in block
        assert examples.format_for_prompt([]) == ""


# ── Engine: pre-retrieved + agentic sources end up in EngineResult.sources ──

from tests import test_resumable_approvals as _ra  # noqa: E402

_agent, _final, _roundtrip, _run, _tool_use = _ra._agent, _ra._final, _ra._roundtrip, _ra._run, _ra._tool_use
harness = _ra.harness  # re-exported so pytest registers the fixture here


class _KBFakeDB:
    """Links the agent to one KB; every other query returns nothing."""

    async def execute(self, stmt, *_a, **_kw):
        rows = [("kb1",)] if "agent_knowledge_bases" in str(stmt) else []
        return SimpleNamespace(all=lambda: rows)

    def begin_nested(self):
        class _Savepoint:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False
        return _Savepoint()


@pytest.fixture
def kb_harness(harness, monkeypatch):
    from app.core import embeddings, engine as engine_mod, kb

    async def fake_embed(_q):
        return [0.1]

    calls = {"recall": 0}

    async def fake_recall(db, kb_ids, query, vector, n=5, **kw):
        calls["recall"] += 1
        if kw.get("stats") is not None:
            kw["stats"].update(candidates=3, rerank="ok", latency_ms=5)
        if calls["recall"] == 1:  # pre-retrieval for the task
            return [_chunk("c1", "Run npx sv create.")]
        return [_chunk("c2", "Pass --template minimal.", idx=1)]  # agentic search

    async def no_examples(*_a, **_kw):
        return []

    class _Session:
        async def __aenter__(self):
            return _KBFakeDB()

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(embeddings, "embed_query", fake_embed)
    monkeypatch.setattr(kb, "recall_kb", fake_recall)
    monkeypatch.setattr(engine_mod.context.examples, "recall", no_examples)
    monkeypatch.setattr("app.core.database.AsyncSessionFactory", lambda: _Session())
    return harness


async def _run_kb(agent, **kw):
    from app.core.engine import AgentEngine
    return await AgentEngine().run(agent=agent, run=_run(), user_tier="pro", db=_KBFakeDB(),
                                   allow_suspend=True, **kw)


@pytest.mark.asyncio
class TestEngineSources:
    async def test_pre_retrieved_source_cited(self, kb_harness, monkeypatch):
        from app.core import engine as engine_mod
        tools, script, sent = kb_harness
        systems: list[str] = []
        inner = engine_mod.llm_call._call_with_streaming

        async def capture(**kwargs):
            systems.append(kwargs["system_prompt"])
            return await inner(**kwargs)

        monkeypatch.setattr(engine_mod.llm_call, "_call_with_streaming", capture)
        script.append(_final("Create it with npx [S1]."))
        result = await _run_kb(_agent(approval_tools=()))
        assert engine_mod.context._KB_CITATION_POLICY in systems[0]
        # …and the model is told what day it is, last (the line changes once a day).
        assert systems[0].endswith(engine_mod.context._today_line())
        first_user = str(sent[0][0]["content"])
        assert '<source id="S1"' in first_user
        assert [s["id"] for s in result.sources] == ["S1"]
        assert result.sources[0]["title"] == "guide.md › Install"

    async def test_agentic_search_source_cited_and_uncited_dropped(self, kb_harness):
        from app.core.providers.base import LLMResponse, ToolCall
        tools, script, sent = kb_harness
        call = ToolCall(id="k1", name="search_knowledge", input={"query": "template flag"})
        script.append(LLMResponse(text="", tool_calls=[call], stop_reason="tool_use",
                                  input_tokens=100, output_tokens=10,
                                  raw_response=SimpleNamespace(content=[])))
        script.append(_final("Use the minimal template [S2]."))
        result = await _run_kb(_agent(approval_tools=()))
        assert [s["id"] for s in result.sources] == ["S2"]  # S1 retrieved but not cited

        # Retrieval trace: prefetch on step 1, the search on its tool call.
        assert result.steps[0]["retrieval"][0]["origin"] == "prefetch"
        assert [r["id"] for r in result.steps[0]["retrieval"][0]["results"]] == ["S1"]
        tool_trace = result.steps[0]["tool_calls"][0]["retrieval"]
        assert tool_trace["query"] == "template flag" and tool_trace["results"][0]["id"] == "S2"

        from app.core import eval_scoring
        assert [s["id"] for s in eval_scoring.retrieved_sources(result.steps)] == ["S1", "S2"]

    async def test_sources_survive_approval_pause(self, kb_harness):
        from app.core.run_state import EngineSuspended
        tools, script, sent = kb_harness
        script.append(_tool_use(("t1", "danger")))
        with pytest.raises(EngineSuspended) as exc:
            await _run_kb(_agent())
        state = _roundtrip(exc.value.state)
        assert state["kb_ids"] == ["kb1"]
        assert [s["id"] for s in state["sources"]] == ["S1"]


class TestSourceAssertions:
    retrieved = [{"id": "S1", "title": "guide.md › Install"}, {"id": "S2", "title": "faq.md › Refunds"}]
    cited = [{"id": "S2", "title": "faq.md › Refunds"}]

    def test_retrieves_source_hit_and_miss(self):
        from app.core.eval_scoring import evaluate_source
        ok, detail = evaluate_source("retrieves_source", "GUIDE.md", retrieved=self.retrieved, cited=[])
        assert ok and detail == "S1: guide.md › Install"
        ok, detail = evaluate_source("retrieves_source", "pricing.md", retrieved=self.retrieved, cited=[])
        assert not ok and detail.startswith("retrieved: faq.md › Refunds, guide.md › Install")

    def test_cites_source_uses_cited_only(self):
        from app.core.eval_scoring import evaluate_source
        assert evaluate_source("cites_source", "refunds", retrieved=self.retrieved, cited=self.cited)[0]
        ok, detail = evaluate_source("cites_source", "install", retrieved=self.retrieved, cited=self.cited)
        assert not ok and detail.startswith("cited: faq.md")
        assert evaluate_source("cites_source", "x", retrieved=[], cited=[]) == (False, "cited: nothing")

    def test_retrieved_sources_dedupes_across_steps(self):
        from app.core.eval_scoring import retrieved_sources
        steps = [
            {"retrieval": [{"results": [{"id": "S1", "title": "a"}]}],
             "tool_calls": [{"name": "search_knowledge", "retrieval": {"results": [{"id": "S1", "title": "a"},
                                                                                  {"id": "S2", "title": "b"}]}},
                            {"name": "calculator"}]},
            {"tool_calls": []},
        ]
        assert retrieved_sources(steps) == [{"id": "S1", "title": "a"}, {"id": "S2", "title": "b"}]
        assert retrieved_sources(None) == []

    def test_schema_requires_value(self):
        from pydantic import ValidationError
        from app.schemas.eval import Assertion
        assert Assertion(type="cites_source", value="faq.md").type == "cites_source"
        with pytest.raises(ValidationError):
            Assertion(type="retrieves_source", value=" ")


class TestNamedDocuments:
    @pytest.mark.parametrize("query, filename, expected", [
        ("Review CV của NGUYEN_LONG_DANG.pdf, học trường nào?", "NGUYEN_LONG_DANG.pdf", True),
        ("cv của Nguyễn Long Đăng", "NGUYEN_LONG_DANG.pdf", True),     # accents folded
        ("summarise refund-policy", "refund-policy.md", True),          # multi-word stem
        ("open notes.md", "notes.md", True),                            # full name, short stem
        ("my notes please", "notes.md", False),                         # generic word alone
        ("read the readme", "README.md", False),
        ("long dang nguyen", "NGUYEN_LONG_DANG.pdf", False),            # word order matters
    ])
    def test_names_document(self, query, filename, expected):
        from app.core.kb import _name_key, _names_document
        assert _names_document(_name_key(query), filename) is expected

    def test_rerank_passage_carries_document_name(self):
        from app.core.kb import _rerank_passage
        row = SimpleNamespace(filename="cv.pdf", context="Education section.", content="Nha Trang University")
        assert _rerank_passage(row) == "Document: cv.pdf\nEducation section.\n\nNha Trang University"
        row.context = None
        assert _rerank_passage(row) == "Document: cv.pdf\n\nNha Trang University"


class TestRagUsage:
    def test_rerank_recorded_and_priced(self, monkeypatch):
        from app.core import llm_router, rag_usage
        monkeypatch.setattr(llm_router, "estimate_cost", lambda m, i, o: (i + 2 * o) / 1e6)
        usage = rag_usage.start()
        rag_usage.record_llm("rerank", "helper", 1000, 50)
        rag_usage.record_llm("contextualize", "helper", 999, 99)  # ingest-only: not a run cost
        assert (usage.rerank_calls, usage.rerank_input_tokens, usage.rerank_output_tokens) == (1, 1000, 50)
        assert usage.cost == pytest.approx(1100 / 1e6)

    def test_resume_continues_from_snapshot(self):
        from app.core import rag_usage
        first = rag_usage.start()
        rag_usage.record_embedding(10)
        resumed = rag_usage.start(json.loads(json.dumps(first.to_dict())))
        rag_usage.record_embedding(5)
        assert resumed.embedding_calls == 2 and resumed.embedding_tokens == 15
        assert rag_usage.RagUsage().empty and not resumed.empty
