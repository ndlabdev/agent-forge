"""Deep Research phase 3: research steps of multi-step agents, research eval cases with
the faithfulness check, evidence kept on the run, and PDF export."""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

# ── steps of a multi-step agent ───────────────────────────────────────────


class TestResearchStep:
    def test_agent_step_can_be_research(self):
        from app.schemas.pipeline import PipelineStepDef
        s = PipelineStepDef(step_number=1, agent_id="a", task_template="{{input}}", research={"depth": "standard"})
        assert s.research.depth == "standard"
        assert PipelineStepDef(step_number=1, agent_id="a", task_template="x").research is None

    def test_research_only_on_agent_steps(self):
        from app.schemas.pipeline import PipelineStepDef
        with pytest.raises(ValidationError, match="agent steps only"):
            PipelineStepDef(step_number=1, step_type="parallel", research={"depth": "quick"},
                            branches=[{"agent_id": "a", "task_template": "x"}, {"agent_id": "b", "task_template": "y"}])
        with pytest.raises(ValidationError):
            PipelineStepDef(step_number=1, agent_id="a", task_template="x", research={"depth": "ultra"})


# ── eval schema ──────────────────────────────────────────────


class TestEvalResearchCases:
    def _case(self, **kw):
        return {"input": "q", "assertions": [{"type": "faithfulness", "value": "0.8"}], **kw}

    def test_faithfulness_needs_a_research_case(self):
        from app.schemas.eval import EvalCaseDef
        assert EvalCaseDef(**self._case(research={"depth": "quick"})).research.depth == "quick"
        with pytest.raises(ValidationError, match="Deep Research cases only"):
            EvalCaseDef(**self._case())

    def test_faithfulness_value_is_a_score(self):
        from app.schemas.eval import Assertion
        assert Assertion(type="faithfulness").value == ""  # default threshold
        for bad in ("high", "1.5", "-0.1"):
            with pytest.raises(ValidationError, match="minimum score"):
                Assertion(type="faithfulness", value=bad)

    def test_deep_not_offered_and_research_cases_capped(self):
        from app.schemas.eval import MAX_RESEARCH_CASES, EvalCaseDef, EvalSuiteCreate
        with pytest.raises(ValidationError):
            EvalCaseDef(**self._case(research={"depth": "deep"}))
        cases = [self._case(research={"depth": "quick"}) for _ in range(MAX_RESEARCH_CASES + 1)]
        with pytest.raises(ValidationError, match=f"at most {MAX_RESEARCH_CASES}"):
            EvalSuiteCreate(name="s", cases=cases)
        assert EvalSuiteCreate(name="s", cases=cases[:MAX_RESEARCH_CASES])


# ── faithfulness scoring ─────────────────────────────────────

REPORT = """# EV report

## Summary

- VinFast held 35.5% of the whole car market in Jan–Jul 2026 [S1].
- Charging: 150,000 ports by end of 2025 [S2]. Uncited sentence here.

## Market

VinFast sold 115,916 cars in H1 2026 [S3]. It also plans 300,000 in 2026 [S1, S3].

## Sources

- **[S1]** [VnExpress](https://vnexpress.net/a) — 2026-08
- **[S2]** [Charge](https://x.example)
"""


class TestFaithfulness:
    def test_cited_claims_skip_uncited_text_and_source_list(self):
        from app.core.eval_scoring import cited_claims
        claims = cited_claims(REPORT)
        assert [ids for _, ids in claims] == [["S1"], ["S2"], ["S3"], ["S1", "S3"]]
        assert all("Uncited" not in c for c, _ in claims)
        assert all("vnexpress.net" not in c for c, _ in claims)

    @pytest.mark.asyncio
    async def test_scores_supported_partial_unsupported(self, monkeypatch):
        from app.core import eval_scoring, llm_router
        seen = {}

        async def fake_llm(**kw):
            seen["prompt"] = kw["messages"][0]["content"]
            return SimpleNamespace(text=json.dumps({"verdicts": ["supported", "partial", "supported", "unsupported"]}))
        monkeypatch.setattr(llm_router, "call_llm", fake_llm)
        evidence = {"S1": ["VinFast 35.5% share Jan-Jul 2026 (whole market)"], "S2": ["150,000 ports (end of 2025)"],
                    "S3": ["115,916 deliveries H1 2026"]}
        ok, score, detail = await eval_scoring.faithfulness(REPORT, evidence, min_score=0.8, model="m")
        assert score == pytest.approx((1 + 0.5 + 1 + 0) / 4) and not ok
        assert detail.startswith("2/4 claims supported") and "not fully supported" in detail
        assert "[S1] VinFast 35.5%" in seen["prompt"] and "CLAIM 4:" in seen["prompt"]

        ok, score, _ = await eval_scoring.faithfulness(REPORT, evidence, min_score=0.6, model="m")
        assert ok and score == 0.625

    @pytest.mark.asyncio
    async def test_failure_modes_never_raise(self, monkeypatch):
        from app.core import eval_scoring, llm_router
        assert (await eval_scoring.faithfulness("no citations at all", {"S1": ["x"]}, min_score=0.8, model="m"))[2] \
            == "no cited claims in the output"
        assert "no source evidence" in (await eval_scoring.faithfulness(REPORT, {}, min_score=0.8, model="m"))[2]

        async def garbage(**kw):
            return SimpleNamespace(text="I think they're fine")
        monkeypatch.setattr(llm_router, "call_llm", garbage)
        assert (await eval_scoring.faithfulness(REPORT, {"S1": ["x"]}, min_score=0.8, model="m"))[:2] == (False, 0.0)

        async def boom(**kw):
            raise RuntimeError("down")
        monkeypatch.setattr(llm_router, "call_llm", boom)
        assert "check failed" in (await eval_scoring.faithfulness(REPORT, {"S1": ["x"]}, min_score=0.8, model="m"))[2]

    def test_sampling_is_even_and_deterministic(self):
        from app.core.eval_scoring import _sample
        assert _sample(list(range(30)), 6) == [0, 5, 10, 15, 20, 25]
        assert _sample([1, 2], 6) == [1, 2]


# ── evidence on the run ──────────────────────────────────────


@pytest.mark.asyncio
async def test_pipeline_keeps_bounded_evidence_under_final_ids(monkeypatch):
    from tests import test_research as tr
    from app.core.research import pipeline as pipeline_mod

    async def fake_search(query, n=8):
        return [tr.SearchResult(f"r{i}", f"https://s{i}.example/{query}", "s") for i in range(3)]

    async def fake_fetch(url):
        return tr.Page(url=url, title=url, text="content " * 50, content_type="html")
    monkeypatch.setattr(pipeline_mod, "search", fake_search)
    monkeypatch.setattr(pipeline_mod, "fetch_page", fake_fetch)

    class Llm(tr.ScriptedLLM):
        async def complete(self, role, system, user, max_tokens=2048):
            if system.startswith(tr.prompts.EXTRACT.split("{")[0][:40]):
                return json.dumps({"relevant": True, "notes": [f"note {i} " + "x" * 600 for i in range(10)]})
            if system.startswith(tr.prompts.WRITE_SECTION.split("{")[0][:40]):
                return "Claim [S2]."
            return await super().complete(role, system, user, max_tokens)

    llm = Llm(brief={**tr.BRIEF, "subquestions": tr.BRIEF["subquestions"][:1]},
              outline={"sections": [{"heading": "A", "covers": "a", "sources": []}]})
    result = await tr._pipeline(llm).run()
    evidence = result.steps[-1]["evidence"]
    assert set(evidence) == {s["id"] for s in result.sources}  # final ids, cited only
    assert all(len(notes) <= 8 and all(len(n) <= 400 for n in notes) for notes in evidence.values())


# ── PDF export ───────────────────────────────────────────────


def _font_or_skip():
    from app.utils.pdf_export import PdfUnavailable, _font_paths
    try:
        _font_paths()
    except PdfUnavailable:
        pytest.skip("no Unicode font on this machine (the image has fonts-dejavu-core)")


def test_render_pdf_vietnamese_report():
    _font_or_skip()
    from pypdf import PdfReader
    import io
    from app.utils.pdf_export import render_pdf
    report = REPORT.replace("EV report", "Thị trường xe điện Việt Nam") + "\n| Hãng | Thị phần |\n|---|---|\n| VinFast | 35,5% |\n"
    data = render_pdf(report, title="Thị trường xe điện Việt Nam", subtitle="Deep research · quick")
    assert data.startswith(b"%PDF")
    text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages)
    assert "Thị trường xe điện Việt Nam" in text and "[S1]" in text and "Thị phần" in text
    assert text.count("Thị trường xe điện Việt Nam") == 1  # the report's own # title isn't repeated


def test_render_pdf_without_font_says_so(monkeypatch):
    from app.config import get_settings
    from app.utils import pdf_export
    monkeypatch.setattr(pdf_export, "_REGULAR_CANDIDATES", ("/nope.ttf",))
    monkeypatch.setattr(get_settings(), "PDF_FONT_PATH", "")
    with pytest.raises(pdf_export.PdfUnavailable, match="fonts-dejavu-core"):
        pdf_export.render_pdf("# x", title="x")


@pytest.mark.asyncio
async def test_export_endpoint_pdf(monkeypatch):
    _font_or_skip()
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import JSON
    from sqlalchemy.dialects.postgresql import JSONB
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from app import create_app
    from app.api.deps import get_current_user, get_current_user_or_api_key
    from app.core.database import Base, get_db
    from app.models.agent import Agent
    from app.models.run import Run
    from app.models.user import User

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                col.type = JSON()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as db:
        user = User(email=f"{uuid.uuid4().hex[:6]}@t.test", name="u", tier="pro", credits=1)
        db.add(user)
        await db.flush()
        agent = Agent(user_id=user.id, name="Analyst", system_prompt="s")
        db.add(agent)
        await db.flush()
        done = Run(agent_id=agent.id, user_id=user.id, task="t", status="success", result=REPORT,
                   mode="research", research={"depth": "quick"})
        empty = Run(agent_id=agent.id, user_id=user.id, task="t", status="error")
        db.add_all([done, empty])
        await db.commit()

        app = create_app()

        async def _db():
            yield db
        app.dependency_overrides[get_db] = _db
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_current_user_or_api_key] = lambda: user
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            r = await c.get(f"/api/v1/runs/{done.id}/export?format=pdf")
            assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
            assert r.content.startswith(b"%PDF") and r.headers["content-disposition"].endswith('.pdf"')
            r = await c.get(f"/api/v1/runs/{empty.id}/export?format=pdf")
            assert r.status_code == 400 and r.json()["detail"]["code"] == "NO_RESULT"
    await engine.dispose()
