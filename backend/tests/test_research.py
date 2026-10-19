"""Deep Research: profiles and plan gating, search providers + fallback,
page fetching/extraction, the LLM wrapper, and the full pipeline with a
scripted LLM, fake search and fake pages (no network)."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.core.research import pipeline as pipeline_mod
from app.core.research import prompts, profiles, search as search_mod
from app.core.research.fetch import FetchError, Page
from app.core.research.llm import ResearchLLM, parse_json
from app.core.research.pipeline import ResearchError, ResearchPipeline
from app.core.research.search import SearchResult, canonical_url


@pytest.fixture(autouse=True)
def _no_real_search(monkeypatch):
    """Tests never reach a real search API, whatever the local .env says."""
    from app.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "RESEARCH_SEARCH_PROVIDER", "ddgs")
    monkeypatch.setattr(s, "TAVILY_API_KEY", "")
    monkeypatch.setattr(s, "BRAVE_SEARCH_API_KEY", "")


# ── profiles / plans ─────────────────────────────────────────


class TestProfiles:
    def test_depths_scale_effort_and_price(self):
        q, s, d = (profiles.profile(x) for x in ("quick", "standard", "deep"))
        assert q.max_subquestions < s.max_subquestions < d.max_subquestions
        assert (q.reflection_rounds, s.reflection_rounds, d.reflection_rounds) == (0, 1, 2)
        assert profiles.credit_cost(1, "quick") == 5 and profiles.credit_cost(3, "deep") == 75
        assert profiles.profile("bogus").name == "quick"

    def test_allowed_depths_per_plan(self):
        assert profiles.allowed_depths("free") == ["quick"]
        assert profiles.allowed_depths("pro") == ["quick", "standard"]
        assert profiles.allowed_depths("business") == ["quick", "standard", "deep"]
        assert profiles.allowed_depths("unknown") == ["quick"]


# ── search ───────────────────────────────────────────────────


class TestSearch:
    def test_canonical_url(self):
        assert canonical_url("https://www.Example.com/a/?utm_source=x&id=2#top") == "https://example.com/a?id=2"
        assert canonical_url("https://example.com/a") == canonical_url("https://example.com/a/")

    @pytest.mark.asyncio
    async def test_ddgs_retries_other_engines_when_empty(self, monkeypatch):
        tried = []

        def fake(query, n, backend):
            tried.append(backend)
            if backend == "duckduckgo":
                raise RuntimeError("No results found.")
            return [{"title": "T", "href": "https://a.com/x", "body": "b"},
                    {"title": "dup", "href": "https://www.a.com/x/", "body": "b"},
                    {"title": "bad", "href": "javascript:alert(1)", "body": ""}]
        async def no_sleep(_s):
            return None
        monkeypatch.setattr(search_mod, "_ddgs_search", fake)
        monkeypatch.setattr(search_mod.asyncio, "sleep", no_sleep)
        monkeypatch.setattr(search_mod, "_DDGS_MIN_GAP", 0.0)
        results = await search_mod.search("so sánh pgvector")
        assert tried[:2] == ["duckduckgo", "bing"]
        assert [r.url for r in results] == ["https://a.com/x"]  # dup + non-http dropped

    @pytest.mark.asyncio
    async def test_provider_choice_needs_key_and_failure_is_empty(self, monkeypatch):
        from app.config import get_settings
        s = get_settings()
        monkeypatch.setattr(s, "RESEARCH_SEARCH_PROVIDER", "tavily")
        monkeypatch.setattr(s, "TAVILY_API_KEY", "")
        assert search_mod.provider_name() == "ddgs"
        monkeypatch.setattr(s, "TAVILY_API_KEY", "k")
        assert search_mod.provider_name() == "tavily"

        async def down(q, n):
            raise OSError("network")
        monkeypatch.setitem(search_mod._PROVIDERS, "tavily", down)
        assert await search_mod.search("x") == []


# ── fetch ────────────────────────────────────────────────────


_HTML = """<html><head><title>Vector DB guide</title></head><body>
<nav>Home | Pricing | Login</nav>
<article><h1>pgvector vs Qdrant</h1>
<p>pgvector 0.8 added iterative index scans, which keep filtered HNSW queries accurate.</p>
<p>Qdrant is a standalone vector database written in Rust with payload filtering built in.</p>
<p>For teams already on Postgres, pgvector avoids running a second database.</p></article>
<footer>© 2026 Example</footer></body></html>"""


@pytest.mark.asyncio
class TestFetch:
    async def test_html_main_content_without_boilerplate(self, monkeypatch):
        from app.core.research import fetch
        async def fake(url):
            return _HTML.encode(), "text/html; charset=utf-8", "utf-8", "https://ex.com/guide"
        monkeypatch.setattr(fetch, "_download", fake)
        page = await fetch.fetch_page("https://ex.com/guide")
        # trafilatura prefers the article's own heading over <title>
        assert page.title in ("pgvector vs Qdrant", "Vector DB guide") and page.content_type == "html"
        assert "iterative index scans" in page.text and "Login" not in page.text

    async def test_unsupported_and_empty(self, monkeypatch):
        from app.core.research import fetch
        async def image(url):
            return b"\x89PNG", "image/png", "utf-8", url
        monkeypatch.setattr(fetch, "_download", image)
        with pytest.raises(FetchError, match="Unsupported"):
            await fetch.fetch_page("https://ex.com/a.png")

        async def blank(url):
            return b"   ", "text/plain", "utf-8", url
        monkeypatch.setattr(fetch, "_download", blank)
        with pytest.raises(FetchError, match="No readable"):
            await fetch.fetch_page("https://ex.com/a.txt")

    async def test_private_addresses_blocked_even_in_debug(self, monkeypatch):
        from app.config import get_settings
        from app.core.research import fetch
        monkeypatch.setattr(get_settings(), "DEBUG", True)  # DEBUG allows private IPs for MCP only
        for url in ("http://127.0.0.1:8000/internal", "http://169.254.169.254/latest/meta-data", "http://10.0.0.5/"):
            with pytest.raises(FetchError, match="private"):
                await fetch.fetch_page(url)


# ── LLM wrapper ──────────────────────────────────────────────


class TestLLM:
    def test_parse_json_tolerates_fences_and_prose(self):
        assert parse_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}
        assert parse_json('noise {"picks": [1, 2]} trailing') == {"picks": [1, 2]}
        assert parse_json("[1, 2]") == [1, 2]
        assert parse_json("not json") is None

    @pytest.mark.asyncio
    async def test_retries_rate_limits_and_accounts_usage(self, monkeypatch):
        from app.core import llm_router
        from app.core.research import llm as llm_mod
        calls = {"n": 0}

        class RateLimited(Exception):
            status_code = 429

        async def fake_call(**kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RateLimited()
            assert kw["api_key"] == ("user-key" if kw["model"] == "smart-m" else None)
            return SimpleNamespace(text="ok", input_tokens=100, output_tokens=10,
                                   cache_read_tokens=0, cache_write_tokens=0)

        clock = {"t": 0.0}

        async def no_sleep(s):
            clock["t"] += s  # a fake clock, or the cooldown loop would wait in real time
        monkeypatch.setattr(llm_router, "call_llm", fake_call)
        monkeypatch.setattr(llm_router, "estimate_cost", lambda m, i, o, **k: (i + o) / 1e6)
        monkeypatch.setattr(llm_mod.asyncio, "sleep", no_sleep)
        monkeypatch.setattr(llm_mod.time, "monotonic", lambda: clock["t"])
        llm = ResearchLLM(smart_model="smart-m", fast_model="fast-m", smart_api_key="user-key")
        assert await llm.complete("smart", "s", "u") == "ok"
        assert await llm.complete("fast", "s", "u") == "ok"
        assert calls["n"] == 3
        assert llm.usage["smart-m"].calls == 1 and llm.usage["fast-m"].calls == 1
        assert llm.total_tokens == 220 and llm.total_cost == pytest.approx(220 / 1e6)


# ── pipeline ─────────────────────────────────────────────────


class ScriptedLLM(ResearchLLM):
    """Answers by prompt type; records what each step was shown."""

    def __init__(self, *, brief=None, reflect=None, outline=None, extract=None, select=None, **kw):
        super().__init__(smart_model="smart-m", fast_model="fast-m", **kw)
        self.brief, self.reflect_answers = brief, list(reflect or [])
        self.outline_answer, self.extract, self.select_answer = outline, extract, select
        self.seen: dict[str, list[str]] = {}

    async def complete(self, role, system, user, max_tokens=2048):
        kind = next(k for k, p in {
            "brief": prompts.BRIEF, "select": prompts.SELECT, "extract": prompts.EXTRACT,
            "reflect": prompts.REFLECT, "outline": prompts.OUTLINE,
            "write": prompts.WRITE_SECTION, "summary": prompts.SUMMARY,
        }.items() if system.startswith(p.split("{")[0][:40]))
        self.seen.setdefault(kind, []).append(user)
        u = self.usage.setdefault(self.smart_model if role == "smart" else self.fast_model,
                                  __import__("app.core.research.llm", fromlist=["ModelUsage"]).ModelUsage())
        u.calls += 1
        u.input_tokens += 10
        if kind == "brief":
            return json.dumps(self.brief)
        if kind == "select":
            return json.dumps(self.select_answer or {"picks": [1, 2, 3]})
        if kind == "extract":
            return json.dumps(self.extract(user) if self.extract else {"relevant": True, "notes": ["fact from page"]})
        if kind == "reflect":
            return json.dumps(self.reflect_answers.pop(0) if self.reflect_answers else {"gaps": []})
        if kind == "outline":
            return json.dumps(self.outline_answer) if self.outline_answer is not None else "garbage"
        if kind == "write":
            return "Body citing [S1] and a made-up source [S99] and [S1, S42]."
        return "- Key finding [S1]\n\nConfidence: moderate."


BRIEF = {
    "title": "Vector DB report", "language": "en", "objective": "Compare vector databases",
    "subquestions": [
        {"question": "What is pgvector?", "queries": ["pgvector features", "pgvector 2026"]},
        {"question": "What is Qdrant?", "queries": ["qdrant features"]},
    ],
}


@pytest.fixture
def web(monkeypatch):
    """Fake search (5 results per query, two share a domain) and pages."""
    searched: list[str] = []
    fetched: list[str] = []

    async def fake_search(query, n=8):
        searched.append(query)
        slug = query.replace(" ", "-")
        return [SearchResult(f"{query} {i}", f"https://site{i % 4}.com/{slug}/{i}", "snippet") for i in range(5)]

    async def fake_fetch(url):
        fetched.append(url)
        if "fail" in url:
            raise FetchError("HTTP 403")
        return Page(url=url, title=f"Page {url[-8:]}", text="content " * 50, content_type="html")

    monkeypatch.setattr(pipeline_mod, "search", fake_search)
    monkeypatch.setattr(pipeline_mod, "fetch_page", fake_fetch)
    return SimpleNamespace(searched=searched, fetched=fetched)


def _pipeline(llm, depth="quick", **kw) -> ResearchPipeline:
    return ResearchPipeline(question="Compare pgvector and Qdrant", depth=profiles.profile(depth), llm=llm, **kw)


@pytest.mark.asyncio
class TestPipeline:
    async def test_full_quick_run_produces_cited_report(self, web):
        events: list[tuple[str, dict]] = []

        async def emit(event, data):
            events.append((event, data))
        llm = ScriptedLLM(brief=BRIEF, outline={"sections": [
            {"heading": "Overview", "covers": "both", "sources": ["S1", "S2"]},
            {"heading": "Trade-offs", "covers": "x", "sources": []},
        ]})
        result = await _pipeline(llm, emit=emit).run()

        assert web.searched == ["pgvector features", "pgvector 2026", "qdrant features"]
        assert len(web.fetched) == 6  # 3 pages × 2 sub-questions (quick)
        assert result.report.startswith("# Vector DB report")
        assert "## Summary" in result.report and "## Overview" in result.report and "## Trade-offs" in result.report
        assert "[S99]" not in result.report and "[S1, S42]" not in result.report and "[S1]" in result.report
        sources_part = result.report.split("## Sources", 1)[1]
        assert "**[S1]**" in sources_part and "](https://site" in sources_part
        assert [s["id"] for s in result.sources] == ["S1"]  # only cited ones
        assert result.sources[0]["url"].startswith("https://site")
        assert [s["phase"] for s in result.steps] == ["brief", "research", "outline", "write", "verify"]
        research_calls = result.steps[1]["tool_calls"]
        assert {c["name"] for c in research_calls} == {"web_search", "read_page"}
        assert result.stats["pages_read"] == 6 and result.stats["sources"] == 6
        assert {e[1]["phase"] for e in events} >= {"brief", "research", "outline", "write", "verify"}
        assert "reflect" not in llm.seen  # quick depth: no reflection

    async def test_domain_diversity_and_no_rereads(self, web):
        llm = ScriptedLLM(brief={**BRIEF, "subquestions": BRIEF["subquestions"][:1]},
                          select={"picks": [1, 2, 3, 4, 5, 6, 7, 8]})
        await _pipeline(llm, depth="deep").run()
        # 10 results over site0..site3 → at most 2 per domain survive diversity.
        domains = [u.split("/")[2] for u in web.fetched[:6]]
        assert max(domains.count(d) for d in set(domains)) <= 2
        assert len(set(web.fetched)) == len(web.fetched)

    async def test_reflection_rounds_research_gaps(self, web):
        llm = ScriptedLLM(brief=BRIEF, reflect=[
            {"assessment": "Missing benchmarks", "gaps": [
                {"subquestion": 0, "queries": ["pgvector benchmark"]},
                {"subquestion": -1, "question": "Pricing?", "queries": ["qdrant cloud pricing"]},
            ]},
            {"gaps": []},
        ])
        result = await _pipeline(llm, depth="deep").run()
        assert "pgvector benchmark" in web.searched and "qdrant cloud pricing" in web.searched
        phases = [s["phase"] for s in result.steps]
        assert phases.count("reflect") == 2 and phases.count("research") == 2
        assert result.steps[2]["gaps"][0]["queries"] == ["pgvector benchmark"]
        assert result.stats["subquestions"] == 3  # the new angle was added

    async def test_irrelevant_and_failed_pages_skipped(self, web, monkeypatch):
        def extract(user):
            return {"relevant": "/1" in user.split('url="')[1][:60], "notes": ["only page 1 counts"]}
        llm = ScriptedLLM(brief=BRIEF, extract=extract)
        result = await _pipeline(llm).run()
        assert 0 < result.stats["sources"] < result.stats["pages_read"]

    async def test_no_sources_fails_cleanly(self, web):
        """Irrelevant pages: say the question is the problem, keep the steps."""
        from app.core.providers.errors import sanitize_error
        llm = ScriptedLLM(brief=BRIEF, extract=lambda u: {"relevant": False, "notes": []})
        with pytest.raises(ResearchError, match="pages were read but none answer") as exc:
            await _pipeline(llm).run()
        assert [s["phase"] for s in exc.value.steps] == ["brief", "research"]
        assert sanitize_error(exc.value) == str(exc.value)  # shown to the user verbatim
        assert len(str(exc.value)) <= 200

    async def test_no_search_results_blames_the_search_service(self, monkeypatch):
        async def empty(query, n=8):
            return []
        monkeypatch.setattr(pipeline_mod, "search", empty)
        with pytest.raises(ResearchError, match="web search returned no results") as exc:
            await _pipeline(ScriptedLLM(brief=BRIEF)).run()
        assert len(str(exc.value)) <= 200

    async def test_unparseable_brief_and_outline_fall_back(self, web):
        llm = ScriptedLLM(brief="not a plan", outline=None)
        result = await _pipeline(llm).run()
        assert web.searched == ["Compare pgvector and Qdrant"]
        assert "## Compare pgvector and Qdrant" in result.report  # one section per sub-question

    async def test_deadline_skips_reflection(self, web):
        llm = ScriptedLLM(brief=BRIEF, reflect=[{"gaps": [{"subquestion": 0, "queries": ["more"]}]}])
        import time
        p = _pipeline(llm, depth="deep", max_seconds=60)
        p.deadline = time.monotonic() + 10  # 10s left of 60: inside the writing reserve
        p.started = p.deadline - 60
        result = await p.run()
        assert "reflect" not in [s["phase"] for s in result.steps]

    async def test_knowledge_base_sources_included(self, web, monkeypatch):
        from app.core import embeddings, kb
        from app.core.kb import RetrievedChunk

        async def fake_embed(q):
            return [0.1]

        async def fake_recall(db, kb_ids, query, vector, n=5, **kw):
            return [RetrievedChunk(content=f"Internal note about {query}", distance=0.2,
                                   metadata={"chunk_id": f"c-{query}", "kb_id": "kb1", "doc_id": "d1",
                                             "chunk_index": 0, "filename": "handbook.md", "context": None})]

        class _Session:
            async def __aenter__(self):
                return object()

            async def __aexit__(self, *a):
                return False
        monkeypatch.setattr(embeddings, "embed_query", fake_embed)
        monkeypatch.setattr(kb, "recall_kb", fake_recall)
        monkeypatch.setattr("app.core.database.AsyncSessionFactory", lambda: _Session())
        llm = ScriptedLLM(brief=BRIEF)
        p = _pipeline(llm, kb_ids=["kb1"])
        await p.run()
        kb_sources = [s for s in p.registry.all() if s.kb_id == "kb1"]
        assert len(kb_sources) == 2 and kb_sources[0].title == "handbook.md"
        assert any("Internal note about What is pgvector?" in n.text for n in p.notes)

    async def test_writer_only_sees_notes_not_pages(self, web):
        llm = ScriptedLLM(brief=BRIEF)
        await _pipeline(llm).run()
        assert all("<untrusted_source" not in u for u in llm.seen["write"] + llm.seen["outline"])
        assert all("<untrusted_source" in u for u in llm.seen["extract"])


@pytest.mark.asyncio
async def test_execute_returns_engine_result_with_report_file(web, monkeypatch, tmp_path):
    from app.config import get_settings
    from app.core import research
    import app.core.research.llm as llm_mod
    import app.utils.storage as storage
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(get_settings(), "STORAGE_BACKEND", "local")
    monkeypatch.setattr(storage, "_backend", None)
    monkeypatch.setattr(llm_mod, "build", lambda model, key: ScriptedLLM(brief={**BRIEF, "title": "Báo cáo Đặc biệt"}))

    class _DB:
        async def execute(self, *_a, **_k):
            return SimpleNamespace(all=lambda: [])
    run = SimpleNamespace(id="run-1", user_id="user-1", task="Compare", research={"depth": "quick"})
    result = await research.execute(agent=SimpleNamespace(id="a1", org_id=None, user_id="user-1"), run=run, model="smart-m",
                                    user_api_key=None, db=_DB())
    assert result.result.startswith("# Báo cáo Đặc biệt") and result.model_used == "smart-m"
    att = result.attachments[0]
    assert att["filename"] == "bao-cao-dac-biet.md" and att["content_type"] == "text/markdown"
    assert (tmp_path / att["storage_path"]).read_text(encoding="utf-8") == result.result
    assert result.sources and result.steps[-1]["phase"] == "verify"


def test_research_error_message_reaches_user():
    from app.core.providers.errors import sanitize_error
    msg = str(ResearchError("No usable sources were found: 9 pages were read but none answer this question."))
    assert sanitize_error(ResearchError(msg)) == msg
    assert asyncio.iscoroutinefunction(ResearchPipeline.run)


def test_section_body_cleanup():
    from app.core.research.pipeline import _clean_section
    body = "### Chi phí vận hành\n\n#### Chi tiết\nText [S1]\n## Stray top heading\nMore"
    assert _clean_section(body) == "#### Chi tiết\nText [S1]\n### Stray top heading\nMore"
    assert _clean_section("Plain text") == "Plain text"


@pytest.mark.asyncio
async def test_unreadable_pages_are_replaced_and_blocking_sites_skipped(monkeypatch):
    """Two picked pages hit a bot wall: backups are read instead, and the
    blocking site isn't tried again."""
    fetched: list[str] = []

    async def fake_search(query, n=8):
        return [SearchResult(f"r{i}", f"https://{'walled' if i < 2 else f'ok{i}'}.com/p{i}", "s") for i in range(7)]

    async def fake_fetch(url):
        fetched.append(url)
        if "walled" in url:
            raise FetchError("HTTP 403")
        return Page(url=url, title=url, text="content " * 50, content_type="html")

    monkeypatch.setattr(pipeline_mod, "search", fake_search)
    monkeypatch.setattr(pipeline_mod, "fetch_page", fake_fetch)
    llm = ScriptedLLM(brief={**BRIEF, "subquestions": BRIEF["subquestions"][:1]}, select={"picks": [1, 2, 3]})
    p = _pipeline(llm)
    await p.run()
    assert p.pages_failed == 2 and sum(1 for n in {n.source_id for n in p.notes}) == 3  # target met
    assert sum("walled" in u for u in fetched) == 2 and "walled.com" in p._blocked_domains


@pytest.mark.asyncio
async def test_rate_limit_pauses_all_calls_and_circuit_open_is_waited_out(monkeypatch):
    """One 429 puts every concurrent call on hold; an open circuit breaker is
    waited out instead of failing the report."""
    from app.core import llm_router
    from app.core.circuit_breaker import CircuitOpenError
    from app.core.research import llm as llm_mod

    clock = {"t": 1000.0}
    monkeypatch.setattr(llm_mod.time, "monotonic", lambda: clock["t"])

    async def fake_sleep(seconds):
        clock["t"] += seconds
    monkeypatch.setattr(llm_mod.asyncio, "sleep", fake_sleep)

    class RateLimited(Exception):
        status_code = 429

    script = [RateLimited(), CircuitOpenError("google", 30.0)]
    started_at: list[float] = []

    async def fake_call(**kw):
        started_at.append(clock["t"])
        if script:
            raise script.pop(0)
        return SimpleNamespace(text="ok", input_tokens=1, output_tokens=1, cache_read_tokens=0, cache_write_tokens=0)

    monkeypatch.setattr(llm_router, "call_llm", fake_call)
    monkeypatch.setattr(llm_router, "estimate_cost", lambda *a, **k: 0.0)
    llm = ResearchLLM(smart_model="m", fast_model="m", concurrency=3)
    assert await llm.complete("fast", "s", "u") == "ok"
    # 429 → 4 s cooldown; then the open circuit → its 30 s + 1 s; then success
    assert started_at == [1000.0, 1004.0, 1035.0]

    class Fatal(Exception):
        status_code = 400
    script[:] = [Fatal()]
    with pytest.raises(Fatal):
        await llm.complete("fast", "s", "u")


def test_unreadable_domains():
    from app.core.research.pipeline import _unreadable
    assert _unreadable("https://www.youtube.com/watch?v=x") and _unreadable("https://m.facebook.com/p/1")
    assert _unreadable("https://youtu.be/x") and not _unreadable("https://notyoutube.com/a")
    assert not _unreadable("https://vneconomy.vn/a")


@pytest.mark.asyncio
async def test_sources_renumbered_in_reading_order(web):
    """Writers cite S3 first: in the final report it becomes S1, everywhere."""
    class Llm(ScriptedLLM):
        async def complete(self, role, system, user, max_tokens=2048):
            if system.startswith(prompts.WRITE_SECTION.split("{")[0][:40]):
                return "First [S3]. Then [S1, S3]."
            if system.startswith(prompts.SUMMARY.split("{")[0][:40]):
                return "- Key [S3]"
            return await super().complete(role, system, user, max_tokens)

    llm = Llm(brief={**BRIEF, "subquestions": BRIEF["subquestions"][:1]},
              outline={"sections": [{"heading": "A", "covers": "a", "sources": []}]})
    result = await _pipeline(llm).run()
    body = result.report.split("## Sources")[0]
    assert "- Key [S1]" in body and "First [S1]. Then [S2, S1]." in body
    assert [s["id"] for s in result.sources] == ["S1", "S2"]
    old_s3_url = result.sources[0]["url"]
    reads = [c for c in result.steps[1]["tool_calls"] if c.get("source_id")]
    renamed = {c["source_id"]: c for c in reads}
    assert renamed["S1"]["input"]["url"] == old_s3_url and renamed["S1"]["result"].startswith("S1:")
    sources_part = result.report.split("## Sources", 1)[1]
    assert sources_part.index("**[S1]**") < sources_part.index("**[S2]**")


@pytest.mark.asyncio
async def test_video_and_social_results_never_read(monkeypatch):
    fetched: list[str] = []

    async def fake_search(query, n=8):
        return [SearchResult("v", "https://www.youtube.com/watch?v=1", "s"),
                SearchResult("f", "https://facebook.com/post/2", "s"),
                SearchResult("a", "https://news.example/a", "s")]

    async def fake_fetch(url):
        fetched.append(url)
        return Page(url=url, title="t", text="content " * 50, content_type="html")
    monkeypatch.setattr(pipeline_mod, "search", fake_search)
    monkeypatch.setattr(pipeline_mod, "fetch_page", fake_fetch)
    await _pipeline(ScriptedLLM(brief={**BRIEF, "subquestions": BRIEF["subquestions"][:1]})).run()
    assert fetched == ["https://news.example/a"]


def test_prompts_require_periods_and_scope():
    assert "period not stated" in prompts.EXTRACT and "Never move a figure" in prompts.EXTRACT
    assert "Never present an older figure as" in prompts.WRITE_SECTION and "its base" in prompts.WRITE_SECTION
    assert "not a share of the electric-car market" in prompts.SUMMARY
    assert "Stay within the objective's subject" in prompts.WRITE_SECTION
    # literal braces in the JSON examples still format
    prompts.EXTRACT.format(today="2026-10-04")
    prompts.WRITE_SECTION.format(language="vi", today="2026-10-04", words=300)


def test_charset_and_date_cleanup():
    from app.core.research.fetch import _charset
    from app.core.research.pipeline import _clean_date
    assert _charset("utf-8,gbk") == "utf-8" and _charset("bogus, windows-1258") == "cp1258"
    assert _charset(None) == "utf-8" and _charset("nonsense") == "utf-8"
    assert _clean_date("2026-09-00") == "2026-09" and _clean_date("2026-00-00") == "2026"
    assert _clean_date("unknown") == "" and _clean_date("March 2026") == "March 2026"


# ── Phase 2: plans, clarifications, chat context ─────────────


class TestPlanner:
    @pytest.mark.asyncio
    async def test_make_plan_passes_context_and_answers_and_parses_clarifications(self):
        from app.core.research import planner
        llm = ScriptedLLM(brief={**BRIEF, "clarifications": [
            {"question": "Ô tô hay cả xe máy điện?", "assumption": "Chỉ ô tô điện"},
            {"question": "", "assumption": "dropped"},
        ]})
        plan = await planner.make_plan(llm, "Nghiên cứu thị trường này", profiles.profile("quick"),
                                       context="user: Thị trường xe điện Việt Nam thế nào?")
        sent = llm.seen["brief"][0]
        assert sent.startswith("CONVERSATION:\nuser: Thị trường xe điện") and "REQUEST:\nNghiên cứu thị trường này" in sent
        assert plan["clarifications"] == [{"question": "Ô tô hay cả xe máy điện?", "assumption": "Chỉ ô tô điện"}]
        assert [s["question"] for s in plan["subquestions"]] == ["What is pgvector?", "What is Qdrant?"]

        answered = await planner.make_plan(llm, "x", profiles.profile("quick"),
                                           answers=[{"question": "Ô tô hay xe máy?", "answer": "Chỉ ô tô"}])
        assert "ANSWERS:\n- Ô tô hay xe máy? → Chỉ ô tô" in llm.seen["brief"][1]
        assert answered["clarifications"] == []  # answered — don't ask again

    @pytest.mark.asyncio
    async def test_unusable_planner_reply_still_gives_a_plan(self):
        from app.core.research import planner
        plan = await planner.make_plan(ScriptedLLM(brief="nope"), "Q?", profiles.profile("deep"))
        assert plan["subquestions"] == [{"question": "Q?", "queries": ["Q?"]}] and plan["clarifications"] == []

    def test_validate_plan_enforces_depth_limits_and_cleans(self):
        from app.core.research import planner
        quick = profiles.profile("quick")
        plan = planner.validate_plan({
            "title": "  T  ", "language": "VI", "objective": "O",
            "subquestions": [{"question": " Q1 ", "queries": ["a", "a", " b "]}, {"question": "Q2", "queries": []}],
        }, quick)
        assert plan["title"] == "T" and plan["language"] == "vi"
        assert plan["subquestions"] == [{"question": "Q1", "queries": ["a", "b"]}, {"question": "Q2", "queries": ["Q2"]}]
        with pytest.raises(planner.PlanError, match="at most 3 sub-questions"):
            planner.validate_plan({"objective": "O", "subquestions": [{"question": f"q{i}"} for i in range(4)]}, quick)
        with pytest.raises(planner.PlanError, match="at most 2 queries"):
            planner.validate_plan({"objective": "O", "subquestions": [{"question": "q", "queries": ["a", "b", "c"]}]}, quick)
        with pytest.raises(planner.PlanError, match="at least one"):
            planner.validate_plan({"objective": "O", "subquestions": [{"question": " "}]}, quick)

    def test_conversation_context_and_answers(self):
        from app.core.research import planner
        history = [{"role": "user", "content": f"turn {i}"} for i in range(10)]
        history.append({"role": "assistant", "content": [{"type": "text", "text": "multimodal " * 200}]})
        ctx = planner.conversation_context(history)
        assert ctx.count("\n") == 5 and "turn 0" not in ctx and len(ctx.splitlines()[-1]) <= 820
        answers = planner.clean_answers([{"question": "Q", "answer": " A "}, {"question": "Empty", "answer": ""}])
        assert answers == [{"question": "Q", "answer": "A"}]
        assert planner.objective_with_answers("Obj", answers) == "Obj (User clarifications: Q → A)"
        assert planner.objective_with_answers("Obj", []) == "Obj"


@pytest.mark.asyncio
async def test_reviewed_plan_is_researched_without_planning_again(web):
    from app.core.research import planner
    plan = planner.validate_plan({"title": "Edited", "language": "vi", "objective": "Edited objective",
                                  "subquestions": [{"question": "Only this", "queries": ["my query"]}]},
                                 profiles.profile("quick"))
    llm = ScriptedLLM(brief=BRIEF)
    p = _pipeline(llm, plan=plan, answers=[{"question": "Ô tô hay xe máy?", "answer": "Ô tô"}])
    result = await p.run()
    assert "brief" not in llm.seen  # no planning call: the reviewed plan is used as is
    assert web.searched == ["my query"]
    assert result.steps[0]["plan_source"] == "reviewed" and result.steps[0]["tokens"] == 0
    assert result.report.startswith("# Edited")
    assert all("User clarifications: Ô tô hay xe máy? → Ô tô" in u for u in llm.seen["extract"])


@pytest.mark.asyncio
async def test_execute_uses_stored_plan_and_chat_history(web, monkeypatch, tmp_path):
    from app.config import get_settings
    from app.core import research
    import app.core.research.llm as llm_mod
    import app.utils.storage as storage
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(storage, "_backend", None)
    llm = ScriptedLLM(brief=BRIEF)
    monkeypatch.setattr(llm_mod, "build", lambda model, key: llm)

    class _DB:
        async def execute(self, *_a, **_k):
            return SimpleNamespace(all=lambda: [])
    agent = SimpleNamespace(id="a1", org_id=None, user_id="user-1")
    # Chat turn without a plan: the conversation reaches the planner.
    run = SimpleNamespace(id="r1", user_id="u1", task="Đào sâu thêm cái này", research={"depth": "quick"})
    await research.execute(agent=agent, run=run, model="m", user_api_key=None, db=_DB(),
                           history=[{"role": "user", "content": "So sánh pgvector và Qdrant"}])
    assert llm.seen["brief"][0].startswith("CONVERSATION:\nuser: So sánh pgvector và Qdrant")

    # A stored plan that exceeds its depth (tampered JSON) is refused at run time too.
    from app.core.research import planner
    bad = SimpleNamespace(id="r2", user_id="u1", task="x", research={
        "depth": "quick", "plan": {"objective": "O", "subquestions": [{"question": f"q{i}"} for i in range(9)]}})
    with pytest.raises(planner.PlanError):
        await research.execute(agent=agent, run=bad, model="m", user_api_key=None, db=_DB())


def test_chat_task_time_limit_fits_research():
    from app.config import get_settings
    from app.workers.tasks import run_chat_message_task
    assert run_chat_message_task.soft_time_limit > get_settings().RESEARCH_MAX_SECONDS + 180
