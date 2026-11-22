"""Auto-Optimize (app/core/optimize) and its groundwork: used-up quota fails
fast, the eval judge model, dry-run tools, prompt edits and their guards, the
test-set assembly, the whole pass (replays / judge / optimizer faked) with
credits, apply and the API."""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import JSON, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base

# ── used-up quota: no retries, a clear message ───────────────


class GoogleError(Exception):
    __module__ = "google.genai.errors"

    def __init__(self, msg, code=429):
        super().__init__(msg)
        self.code = code


class OpenAIRateLimit(Exception):
    __module__ = "openai"
    status_code = 429


DAILY = GoogleError("429 RESOURCE_EXHAUSTED. Quota exceeded for metric: generate_content_free_tier_requests, "
                    "limit: 500. Please retry in 12h30m5.55s.")
MINUTE = GoogleError("429 RESOURCE_EXHAUSTED. Quota exceeded per minute. Please retry in 21.4s.")


class TestQuotaExhausted:
    def test_detects_long_quota_not_short_rate_limit(self):
        from app.core.providers.errors import quota_exhausted
        assert "resets in about 12h 30m" in quota_exhausted(DAILY)
        assert quota_exhausted(MINUTE) is None
        assert "OpenAI account has no credits" in quota_exhausted(
            OpenAIRateLimit("Error code: 429 - {'error': {'message': 'You have no credits remaining.'}}"))
        assert "OpenAI" in quota_exhausted(OpenAIRateLimit("... 'code': 'insufficient_quota' ..."))
        assert "Anthropic" in quota_exhausted(Exception("Your credit balance is too low to access the API"))
        assert quota_exhausted(GoogleError("retryDelay: '86400s'")) is not None

    def test_not_retryable_and_user_message(self):
        from app.core.embeddings import is_retryable
        from app.core.providers.errors import sanitize_error
        assert not is_retryable(DAILY) and is_retryable(MINUTE)
        assert sanitize_error(DAILY).startswith("AI provider quota is used up")

    @pytest.mark.asyncio
    async def test_research_llm_stops_at_once_and_for_every_later_call(self, monkeypatch):
        from app.core import llm_router
        from app.core.providers.errors import QuotaExhaustedError
        from app.core.research import llm as llm_mod
        calls, sleeps = [], []

        async def exhausted(**kw):
            calls.append(kw["model"])
            raise DAILY

        async def fake_sleep(s):
            sleeps.append(s)
        monkeypatch.setattr(llm_router, "call_llm", exhausted)
        monkeypatch.setattr(llm_mod.asyncio, "sleep", fake_sleep)
        llm = llm_mod.ResearchLLM(smart_model="m", fast_model="m")
        for _ in range(3):
            with pytest.raises(QuotaExhaustedError, match="quota is used up"):
                await llm.complete("fast", "s", "u")
        assert calls == ["m"] and sleeps == []  # one provider call, no waiting

    @pytest.mark.asyncio
    async def test_engine_main_call_not_retried(self, monkeypatch):
        from app.core import engine as engine_mod, llm_router
        n = {"calls": 0}

        async def exhausted(**kw):
            n["calls"] += 1
            raise DAILY
        monkeypatch.setattr(llm_router, "call_llm", exhausted)
        with pytest.raises(GoogleError):
            await engine_mod.llm_call._call_with_streaming(model="m", system_prompt="s", messages=[], tools=None,
                                                  api_key=None, emit=None, step_num=1)
        assert n["calls"] == 1

    @pytest.mark.asyncio
    async def test_pipeline_does_not_swallow_it(self, monkeypatch):
        from tests import test_research as tr
        from app.core.providers.errors import QuotaExhaustedError
        from app.core.research import pipeline as pipeline_mod

        async def fake_search(query, n=8):
            return [tr.SearchResult("r", f"https://s.example/{query}", "s")]

        async def fake_fetch(url):
            return tr.Page(url=url, title=url, text="content " * 50, content_type="html")
        monkeypatch.setattr(pipeline_mod, "search", fake_search)
        monkeypatch.setattr(pipeline_mod, "fetch_page", fake_fetch)

        class Llm(tr.ScriptedLLM):
            async def complete(self, role, system, user, max_tokens=2048):
                if system.startswith(tr.prompts.EXTRACT.split("{")[0][:40]):
                    raise QuotaExhaustedError("AI provider quota is used up: test")
                return await super().complete(role, system, user, max_tokens)
        with pytest.raises(QuotaExhaustedError):
            await tr._pipeline(Llm(brief={**tr.BRIEF, "subquestions": tr.BRIEF["subquestions"][:1]})).run()


# ── judge model ──────────────────────────────────────────────


def _m(mid, provider, credits, price=1.0):
    return SimpleNamespace(model_id=mid, provider=provider, credit_cost=credits, input_price=price)


class TestJudgeModel:
    MODELS = {"claude-haiku": _m("claude-haiku", "anthropic", 1, 0.8), "gemini-flash-lite": _m("gemini-flash-lite", "google", 1, 0.1),
              "gemini-pro": _m("gemini-pro", "google", 5), "gpt-mini": _m("gpt-mini", "openai", 1, 0.2)}

    def test_cheapest_of_the_agents_provider(self, monkeypatch):
        from app.config import get_settings
        from app.core.eval_scoring import pick_judge_model
        monkeypatch.setattr(get_settings(), "EVAL_JUDGE_MODEL", "")
        assert pick_judge_model("gemini-pro", self.MODELS) == "gemini-flash-lite"  # not the globally cheapest Claude
        assert pick_judge_model("claude-haiku", self.MODELS) == "claude-haiku"

    def test_configured_model_wins(self, monkeypatch):
        from app.config import get_settings
        from app.core.eval_scoring import pick_judge_model
        monkeypatch.setattr(get_settings(), "EVAL_JUDGE_MODEL", "gpt-mini")
        assert pick_judge_model("gemini-pro", self.MODELS) == "gpt-mini"
        monkeypatch.setattr(get_settings(), "EVAL_JUDGE_MODEL", "not-in-catalog")
        assert pick_judge_model("gemini-pro", self.MODELS) == "gemini-flash-lite"


# ── dry-run tools ────────────────────────────────────────────

from tests import test_resumable_approvals as _ra  # noqa: E402

harness = _ra.harness


class TestDryRun:
    def test_wrapper_keeps_the_schema(self):
        from app.tools.dry_run import DryRunTool, dry_run
        tools = dry_run([_ra._CountingTool("web_search"), _ra._CountingTool("email_send")])
        assert not isinstance(tools[0], DryRunTool) and isinstance(tools[1], DryRunTool)
        assert tools[1].name == "email_send" and tools[1].to_anthropic_schema()["name"] == "email_send"

    @pytest.mark.asyncio
    async def test_engine_does_not_run_side_effects_or_wait_for_approval(self, harness):
        tools, script, sent = harness
        agent = _ra._agent(approval_tools=("danger",))
        script.extend([_ra._tool_use(("c1", "danger")), _ra._final("done")])
        result = await AgentEngine().run(agent=agent, run=_ra._run(), user_tier="pro", db=_ra._FakeDB(),
                                         dry_run_tools=True)
        assert result.result == "done" and tools["danger"].calls == []
        call = result.steps[0]["tool_calls"][0]
        assert call["result"].startswith("[dry run]") and not call["is_error"]


from app.core.engine import AgentEngine  # noqa: E402

# ── edits and guards ─────────────────────────────────────────

BASE = "You are a support agent for Acme.\nBe polite.\nAnswer briefly."


class TestEdits:
    def test_ops(self):
        from app.core.optimize.edits import apply_edits
        prompt, applied, dropped = apply_edits(BASE, [
            {"op": "replace", "old": "Answer briefly.", "new": "Answer briefly, in a bulleted list.", "why": "format"},
            {"op": "add", "after": "Be polite.", "new": "Ask for the order number when it is missing."},
            {"op": "add", "after": "", "new": "Never promise refunds."},
            {"op": "remove", "old": "not in the prompt"},
            {"op": "rewrite", "new": "x"},
        ], set())
        assert prompt == ("You are a support agent for Acme.\nBe polite.\nAsk for the order number when it is missing.\n"
                          "Answer briefly, in a bulleted list.\n\nNever promise refunds.")
        assert len(applied) == 3
        assert [d["reason"] for d in dropped] == ["text to change not found in the prompt", "unknown operation"]

    def test_copying_case_text_is_dropped(self):
        from app.core.optimize.edits import apply_edits, case_corpus
        corpus = case_corpus(["My order 4471 arrived broken and the box was wet, what should I do now?"])
        _, applied, dropped = apply_edits(BASE, [
            {"op": "add", "new": "If asked: my order 4471 arrived broken and the box was wet, offer a replacement."},
            {"op": "add", "new": "When an item arrives damaged, apologise and offer a replacement or refund."},
        ], corpus)
        assert len(applied) == 1 and dropped[0]["reason"] == "copies text from a test case"

    def test_quoting_the_prompt_itself_is_not_copying(self):
        from app.core.optimize.edits import apply_edits, case_corpus
        base = "Always reply in the same language as the customer and keep a friendly tone."
        corpus = case_corpus(["always reply in the same language as the customer and keep a friendly tone please"])
        _, applied, _ = apply_edits(base, [{"op": "add", "new": base + " Use short paragraphs."}], corpus)
        assert applied

    def test_length_cap(self):
        from app.core.optimize.edits import max_prompt_chars
        assert max_prompt_chars("x" * 100) == 2_100 and max_prompt_chars("x" * 10_000) == 16_000
        assert max_prompt_chars("x" * 40_000) == 50_000


# ── decision rules ───────────────────────────────────────────


class TestDecide:
    BASE = {"f1": {"passed": False}, "f2": {"passed": False}, "k1": {"passed": True}, "k2": {"passed": True},
            "e1": {"passed": None}}

    def test_changed_regressions_first(self):
        from app.core.optimize.runner import changed_cases
        res = {"f1": {"passed": True}, "f2": {"passed": False}, "k1": {"passed": False}, "k2": {"passed": None}}
        assert changed_cases(self.BASE, res) == ["k1", "f1"]

    def test_tally_counts_only_confirmed_changes(self):
        from app.core.optimize.runner import tally
        cand = {"results": {"f1": {"passed": True, "confirmed": True}, "f2": {"passed": True, "confirmed": False},
                            "k1": {"passed": False, "confirmed": False}, "k2": {"passed": False}}}
        tally(cand, self.BASE)
        # f1 fixed; f2 / k1 didn't hold; k2 couldn't be re-checked → counted as a regression
        assert (cand["fixed"], cand["regressed"], cand["noise"], cand["score"]) == (1, 1, 2, -1)

    def test_recommend_needs_a_fix_and_no_regression_then_prefers_shorter(self):
        from app.core.optimize.runner import recommend
        c = [{"prompt": "a" * 50, "fixed": 2, "regressed": 0, "score": 2},
             {"prompt": "a" * 30, "fixed": 2, "regressed": 0, "score": 2},
             {"prompt": "a", "fixed": 3, "regressed": 1, "score": 1}]
        assert recommend(c) == 1
        assert recommend([{"prompt": "a", "fixed": 0, "regressed": 0, "score": 0}]) is None
        assert recommend([{"prompt": "a", "fixed": 2, "regressed": 0, "score": 2, "rejected": "x"}]) is None


# ── DB-backed: collect, the whole pass, apply, API ───────────

engine = create_async_engine("sqlite+aiosqlite:///:memory:")
Session = async_sessionmaker(engine, expire_on_commit=False)


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _tables():
    import app.models  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all,
                            tables=[t for n, t in Base.metadata.tables.items() if n not in ("agent_examples", "agent_memories", "kb_chunks")])
    yield


async def _world(tier="pro", credits=500, fixes=3, keeps=2):
    from app.models.agent import Agent
    from app.models.eval import EvalCaseResult, EvalRun, EvalSuite
    from app.models.run import Run
    from app.models.user import User
    async with Session() as db:
        user = User(email=f"{uuid.uuid4().hex[:8]}@t.test", name="u", tier=tier, credits=credits)
        db.add(user)
        await db.flush()
        agent = Agent(user_id=user.id, name="Support", system_prompt=BASE, tools=["web_search", "email_send"])
        db.add(agent)
        await db.flush()
        suite = EvalSuite(agent_id=agent.id, user_id=user.id, name="Format", cases=[
            {"input": "List our plans", "assertions": [{"type": "contains", "value": "- "}]},
            {"input": "Say hi", "assertions": [{"type": "contains", "value": "Hello"}]},
            {"input": "Research the market", "research": {"depth": "quick"},
             "assertions": [{"type": "faithfulness", "value": "0.8"}]},
        ])
        db.add(suite)
        await db.flush()
        er = EvalRun(suite_id=suite.id, agent_id=agent.id, user_id=user.id, status="completed")
        db.add(er)
        await db.flush()
        db.add_all([EvalCaseResult(eval_run_id=er.id, case_index=0, input="List our plans", passed=False),
                    EvalCaseResult(eval_run_id=er.id, case_index=1, input="Say hi", passed=True)])
        for i in range(fixes - 1):
            db.add(Run(agent_id=agent.id, user_id=user.id, task=f"Which plan fits a team of {i + 5}?", status="success",
                       result="Pro.", rating=-1, feedback={"reason": "format", "comment": "use a list"} if i == 0 else None))
        for i in range(keeps - 1):
            db.add(Run(agent_id=agent.id, user_id=user.id, task=f"What is your email {i}?", status="success",
                       result="Hello, it's help@acme.test", rating=1))
        # not used: research, uploads, unrated, failed
        db.add_all([
            Run(agent_id=agent.id, user_id=user.id, task="r", status="success", result="x", rating=-1, mode="research"),
            Run(agent_id=agent.id, user_id=user.id, task="u", status="success", result="x", rating=-1,
                attachments=[{"source": "upload", "filename": "a.pdf"}]),
            Run(agent_id=agent.id, user_id=user.id, task="n", status="success", result="x"),
            Run(agent_id=agent.id, user_id=user.id, task="e", status="error", rating=-1),
        ])
        await db.commit()
        return user, agent


@pytest.mark.asyncio
async def test_collect_builds_fix_and_keep_cases():
    from app.core.optimize.collect import collect
    user, agent = await _world()
    async with Session() as db:
        cases = await collect(db, agent, user.id)
    assert [(c["id"], c["kind"], c["source"]) for c in cases] == [
        ("f1", "fix", "eval"), ("f2", "fix", "rating"), ("f3", "fix", "rating"), ("k1", "keep", "eval"),
        ("k2", "keep", "rating")]
    assert cases[0]["task"] == "List our plans" and cases[3]["task"] == "Say hi"
    assert {c["task"] for c in cases[1:3]} == {"Which plan fits a team of 5?", "Which plan fits a team of 6?"}
    rated = next(c for c in cases if c["task"].endswith("of 5?"))
    assert rated["reason"] == "format" and rated["comment"] == "use a list" and rated["reference"] == "Pro."
    assert all(c["task"] not in ("r", "u", "n", "e", "Research the market") for c in cases)


@pytest.mark.asyncio
async def test_collect_caps_and_dedupes():
    from app.core.optimize import collect as collect_mod
    user, agent = await _world(fixes=12)
    async with Session() as db:
        from app.models.run import Run
        db.add(Run(agent_id=agent.id, user_id=user.id, task="LIST  our plans", status="success", result="x", rating=-1))
        await db.commit()
        cases = await collect_mod.collect(db, agent, user.id)
    fix = [c for c in cases if c["kind"] == "fix"]
    assert len(fix) == collect_mod.MAX_FIX
    assert sum(1 for c in fix if c["task"].lower().split() == ["list", "our", "plans"]) == 1


# The whole pass with the engine, judge and optimizer faked: the baseline
# prompt fails "list" cases; the "minimal" candidate fixes them; the
# "thorough" one also breaks the greeting case.

MINIMAL_RULE = "Format every answer as a bulleted list."
THOROUGH_RULE = "Format every answer as a bulleted list and skip greetings."


def _fake_answer(prompt: str, task: str) -> str:
    listy = MINIMAL_RULE in prompt or THOROUGH_RULE in prompt
    greet = "skip greetings" not in prompt
    body = "- Pro\n- Team" if listy else "Pro."
    return (f"Hello! {body}" if greet else body) if "hi" in task.lower() or "email" in task else body


@pytest.fixture
def faked(monkeypatch):
    from app.core.optimize import runner
    calls = {"replays": 0, "optimizer": []}

    async def fake_replay(ctx, prompt, case):
        calls["replays"] += 1
        async with ctx.lock:
            ctx.used += ctx.replay_credits
        return {"output": _fake_answer(prompt, case["task"]), "steps": [], "sources": [], "tools": [], "dry_run": []}

    async def fake_judge(ctx, criteria, task, output):
        if "approved" in criteria:
            return ("Hello" in output, 1.0, "ok")
        return (output.startswith("- ") or "\n- " in output, 1.0, "list or not")

    async def fake_call(model, key, system, user, max_tokens):
        if system == "Reply with OK.":  # runner.settle_judge's probe
            return SimpleNamespace(text="OK", input_tokens=1, output_tokens=1)
        calls["optimizer"].append(system[:30])
        if "root causes" in system.lower() and "edit" not in system[:80].lower():
            data = {"causes": [{"title": "No output format", "explanation": "Answers are prose.",
                                "cases": ["f1", "f2", "zz"], "hint": "require lists"}],
                    "suggestions": [{"type": "tool", "text": "none needed"}]}
        else:
            data = {"candidates": [
                {"strategy": "minimal", "summary": "Lists", "edits": [
                    {"op": "add", "after": "Be polite.", "new": MINIMAL_RULE, "why": "format", "causes": [0]}]},
                {"strategy": "thorough", "summary": "Lists, no fluff", "edits": [
                    {"op": "replace", "old": "Answer briefly.", "new": f"Answer briefly. {THOROUGH_RULE}", "causes": [0]},
                    {"op": "remove", "old": "missing anchor"}]},
            ]}
        return SimpleNamespace(text=json.dumps(data), input_tokens=100, output_tokens=50)

    async def fake_models(db, agent, tier, keys):
        return {"agent_model": "m", "agent_key": None, "judge_model": "j", "judge_key": None,
                "optimizer_model": "o", "optimizer_key": None, "replay_credits": 1, "call_credits": 2}
    monkeypatch.setattr(runner, "replay", fake_replay)
    monkeypatch.setattr(runner, "judge", fake_judge)
    monkeypatch.setattr(runner, "_call", fake_call)
    monkeypatch.setattr(runner, "models_for", fake_models)
    return calls


async def _start_and_run(user, agent):
    from app.core.optimize import runner, service
    async with Session() as db:
        opt = await service.start(db, agent, user)
    await runner.execute(opt.id, Session)
    async with Session() as db:
        from app.models.agent_optimization import AgentOptimization
        return await db.get(AgentOptimization, opt.id)


@pytest.mark.asyncio
async def test_full_pass_recommends_the_safe_revision_and_settles_credits(faked):
    from app.models.credit_transaction import CreditTransaction
    from app.models.notification import Notification
    from app.models.user import User
    from app.core.optimize import runner
    user, agent = await _world()
    opt = await _start_and_run(user, agent)

    assert opt.status == "ready", opt.error_message
    assert {cid: r["passed"] for cid, r in opt.baseline.items()} == {
        "f1": False, "f2": False, "f3": False, "k1": True, "k2": True}
    assert opt.diagnosis["causes"][0]["cases"] == ["f1", "f2"]  # unknown id dropped
    minimal, thorough = opt.candidates
    assert MINIMAL_RULE in minimal["prompt"] and minimal["edits"][0]["after"] == "Be polite."
    assert thorough["dropped"][0]["reason"] == "text to change not found in the prompt"
    assert (minimal["fixed"], minimal["regressed"]) == (3, 0)
    assert (thorough["fixed"], thorough["regressed"]) == (3, 2)
    assert opt.recommended == 0 and "fixes 3 of 3" in opt.summary

    # 5 baseline + 2×5 candidates + confirm (minimal 3, thorough 5 → capped… all ≤ 6) + baseline re-runs
    expected = 5 + 10 + (3 + 5) + 5
    assert faked["replays"] == expected
    assert opt.credits_used == expected * 1 + 2 * 2
    assert opt.credits_reserved == runner.max_replays(5) + 4
    async with Session() as db:
        txn = (await db.execute(select(CreditTransaction).where(
            CreditTransaction.reference_id == f"optimize:{opt.id}"))).scalar_one()
        balance = (await db.get(User, user.id)).credits
        notes = (await db.execute(select(Notification.event).where(Notification.user_id == user.id))).scalars().all()
    assert txn.type == "deduction" and txn.amount == -opt.credits_used
    assert balance == 500 - opt.credits_used and txn.balance_after == balance
    assert notes == ["optimization_ready"]


@pytest.mark.asyncio
async def test_noise_does_not_count_as_a_regression(faked, monkeypatch):
    from app.core.optimize import runner
    seen: dict[str, int] = {}
    real = runner.replay

    async def flaky(ctx, prompt, case):
        out = await real(ctx, prompt, case)
        if prompt != BASE and case["id"] == "k2":
            seen["k2"] = seen.get("k2", 0) + 1
            if seen["k2"] == 1:  # the minimal candidate's first try forgets the greeting once
                out["output"] = out["output"].replace("Hello! ", "")
        return out
    monkeypatch.setattr(runner, "replay", flaky)
    user, agent = await _world()
    opt = await _start_and_run(user, agent)
    minimal = opt.candidates[0]
    assert minimal["results"]["k2"]["confirmed"] is False
    assert (minimal["fixed"], minimal["regressed"], minimal["noise"]) == (3, 0, 1) and opt.recommended == 0


@pytest.mark.asyncio
async def test_nothing_to_fix_stops_after_the_baseline(faked, monkeypatch):
    from app.core.optimize import runner

    async def always_list(ctx, prompt, case):
        return {"output": "Hello! - a\n- b", "steps": [], "sources": [], "tools": [], "dry_run": []}
    monkeypatch.setattr(runner, "replay", always_list)
    user, agent = await _world()
    opt = await _start_and_run(user, agent)
    assert opt.status == "ready" and opt.candidates == [] and "already passes" in opt.summary
    assert faked["optimizer"] == [] and opt.credits_used == 0  # the always_list fake doesn't bill


@pytest.mark.asyncio
async def test_quota_ends_the_pass_with_its_message_and_refunds(faked, monkeypatch):
    from app.core.optimize import runner
    from app.core.providers.errors import QuotaExhaustedError
    from app.models.user import User

    async def exhausted(ctx, prompt, case):
        raise QuotaExhaustedError("AI provider quota is used up: the Google AI quota resets in about 12h 30m.")
    monkeypatch.setattr(runner, "replay", exhausted)
    user, agent = await _world()
    opt = await _start_and_run(user, agent)
    assert opt.status == "failed" and "resets in about 12h" in opt.error_message
    from app.models.credit_transaction import CreditTransaction
    async with Session() as db:
        assert (await db.get(User, user.id)).credits == 500
        txn = (await db.execute(select(CreditTransaction).where(
            CreditTransaction.reference_id == f"optimize:{opt.id}"))).scalar_one()
        assert txn.type == "refund" and txn.amount == -opt.credits_reserved and txn.balance_after == 500


@pytest.mark.asyncio
async def test_preview_blockers_and_start_refusal(faked):
    from app.core.optimize import service
    user, agent = await _world(tier="free", credits=3, fixes=1)
    async with Session() as db:
        info = await service.preview(db, agent, user)
        codes = {b["code"] for b in info["blockers"]}
        assert codes == {"PLAN", "NOT_ENOUGH_FAILURES", "CREDITS"} and not info["can_start"]
        assert info["dry_run_tools"] == ["email_send"]
        with pytest.raises(service.OptimizeConflict):
            await service.start(db, agent, user)


@pytest.mark.asyncio
async def test_apply_creates_a_version_and_refuses_stale_results(faked):
    from app.core.optimize import service
    from app.models.agent import Agent
    from app.models.agent_optimization import AgentOptimization
    from app.models.agent_version import AgentVersion
    user, agent = await _world()
    opt = await _start_and_run(user, agent)
    async with Session() as db:
        opt = await db.get(AgentOptimization, opt.id)
        ag = await db.get(Agent, agent.id)
        with pytest.raises(service.OptimizeConflict, match="rejected|exist"):
            await service.apply(db, opt, ag, 5)
        ag = await service.apply(db, opt, ag, 0, prompt=opt.candidates[0]["prompt"] + "\nSign as Acme.")
        assert ag.version == 2 and ag.system_prompt.endswith("Sign as Acme.")
        old = (await db.execute(select(AgentVersion).where(AgentVersion.agent_id == agent.id))).scalar_one()
        assert old.version == 1 and old.system_prompt == BASE
        assert opt.status == "applied" and opt.applied_version == 2
        with pytest.raises(service.OptimizeConflict, match="no results"):
            await service.apply(db, opt, ag, 0)
        # a second pass started on v2 can't be applied once the agent moves to v3
        opt2 = AgentOptimization(agent_id=agent.id, user_id=user.id, base_version=2, base_prompt="x",
                                 status="ready", candidates=[{"prompt": "y"}])
        db.add(opt2)
        ag.version = 3
        await db.commit()
        with pytest.raises(service.OptimizeConflict, match="edited after"):
            await service.apply(db, opt2, ag, 0)


@pytest.mark.asyncio
async def test_api_preview_start_detail_discard(faked, monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from app import create_app
    from app.api.deps import get_current_user, get_current_user_or_api_key
    from app.core.database import get_db
    from app.workers import tasks
    user, agent = await _world()
    queued = []
    monkeypatch.setattr(tasks.optimize_agent_task, "delay", lambda oid: queued.append(oid))
    app = create_app()

    async def _db():
        async with Session() as s:
            yield s
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_or_api_key] = lambda: user
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get(f"/api/v1/agents/{agent.id}/optimize/preview")
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["can_start"] and d["cases"]["fix"] == 3 and d["cases"]["keep"] == 2
        assert d["credits"]["max"] >= d["credits"]["typical"] > 0
        r = await c.post(f"/api/v1/agents/{agent.id}/optimizations")
        assert r.status_code == 201, r.text
        oid = r.json()["data"]["id"]
        assert queued == [oid]
        r = await c.post(f"/api/v1/agents/{agent.id}/optimizations")
        assert r.status_code == 409 and r.json()["detail"]["code"] == "ALREADY_RUNNING"
        r = await c.get(f"/api/v1/agents/{agent.id}/optimizations/{oid}")
        assert r.status_code == 200 and r.json()["data"]["status"] == "queued"
        r = await c.get(f"/api/v1/agents/{agent.id}/optimizations")
        assert [o["id"] for o in r.json()["data"]] == [oid]
        r = await c.post(f"/api/v1/agents/{agent.id}/optimizations/{oid}/discard")
        assert r.json()["data"]["status"] == "discarded"
        r = await c.get(f"/api/v1/agents/{agent.id}/optimizations/nope")
        assert r.status_code == 404


@pytest.mark.asyncio
async def test_real_replay_uses_the_candidate_prompt_without_touching_the_agent(harness, monkeypatch):
    """runner.replay on the real engine (model and tools scripted): the
    candidate prompt reaches the model, the agent row keeps its prompt, the
    side-effect tool is a dry run, and no Run row is written."""
    import time
    from app.core import embeddings
    from app.core.optimize import runner
    from app.models.agent import Agent
    from app.models.run import Run
    tools, script, sent = harness
    tools["web_search"] = _ra._CountingTool("web_search")  # read-only: runs for real
    seen_system = []
    from app.core import engine as engine_mod
    real_call = engine_mod.llm_call._call_with_streaming

    async def spy(**kw):
        seen_system.append(kw["system_prompt"])
        return await real_call(**kw)
    monkeypatch.setattr(engine_mod.llm_call, "_call_with_streaming", spy)

    async def no_vector(*a, **k):
        return []
    monkeypatch.setattr(embeddings, "embed_query", no_vector)
    user, agent = await _world()
    async with Session() as db:
        row = await db.get(Agent, agent.id)
        row.tools = ["web_search", "danger"]
        await db.commit()
        runs_before = len((await db.execute(select(Run.id))).all())
    script.extend([_ra._tool_use(("c1", "danger"), ("c2", "web_search")), _ra._final("Here you go")])
    ctx = runner.Ctx(opt_id="o", agent_id=agent.id, user=user, org=None, tier="pro", agent_model="m", agent_key=None,
                     judge_model="j", judge_key=None, optimizer_model="o", optimizer_key=None, replay_credits=1,
                     call_credits=0, sessions=Session, deadline=time.monotonic() + 60)
    out = await runner.replay(ctx, "CANDIDATE PROMPT v2", {"id": "f1", "task": "List our plans"})
    assert out["output"] == "Here you go" and out["dry_run"] == ["danger"] and out["tools"] == ["danger", "web_search"]
    assert tools["danger"].calls == [] and len(tools["web_search"].calls) == 1
    assert all(s.startswith("CANDIDATE PROMPT v2") for s in seen_system) and seen_system
    assert ctx.used == 1
    async with Session() as db:
        assert (await db.get(Agent, agent.id)).system_prompt == BASE
        assert len((await db.execute(select(Run.id))).all()) == runs_before


@pytest.mark.asyncio
async def test_thumbs_down_reason_is_kept_and_chat_messages_carry_the_rating():
    from httpx import ASGITransport, AsyncClient
    from app import create_app
    from app.api.deps import get_current_user, get_current_user_or_api_key
    from app.core.database import get_db
    from app.models.chat import ChatMessage, ChatSession
    from app.models.run import Run
    user, agent = await _world()
    async with Session() as db:
        run = Run(agent_id=agent.id, user_id=user.id, task="hi", status="success", result="Hello")
        db.add(run)
        await db.flush()
        chat = ChatSession(agent_id=agent.id, user_id=user.id)
        db.add(chat)
        await db.flush()
        db.add_all([ChatMessage(session_id=chat.id, sequence=1, role="user", content="hi"),
                    ChatMessage(session_id=chat.id, sequence=2, role="assistant", content="Hello", run_id=run.id)])
        await db.commit()
    app = create_app()

    async def _db():
        async with Session() as s:
            yield s
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_or_api_key] = lambda: user
    from app.core.rate_limit import run_rating_rate_limit
    app.dependency_overrides[run_rating_rate_limit] = lambda: None
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.patch(f"/api/v1/runs/{run.id}/rating",
                          json={"rating": -1, "feedback": {"reason": "too_long", "comment": "Two lines max"}})
        assert r.status_code == 200, r.text
        assert r.json()["data"]["feedback"] == {"reason": "too_long", "comment": "Two lines max"}
        r = await c.get(f"/api/v1/chat/sessions/{chat.id}")
        msgs = r.json()["data"]["messages"]
        assert [(m["role"], m.get("rating")) for m in msgs] == [("user", None), ("assistant", -1)]
        assert msgs[1]["feedback"]["reason"] == "too_long"
        r = await c.patch(f"/api/v1/runs/{run.id}/rating", json={"rating": 1, "feedback": {"reason": "wrong"}})
        assert r.json()["data"]["feedback"] is None  # a reason only goes with a thumbs-down
        assert (await c.patch(f"/api/v1/runs/{run.id}/rating",
                              json={"rating": -1, "feedback": {"reason": "bogus"}})).status_code == 422


@pytest.mark.asyncio
async def test_a_used_up_quota_cancels_the_other_replays(faked, monkeypatch):
    """The live run showed sibling replays kept going after the pass had
    failed (and one was billed). Now they are cancelled and nothing failed
    is charged."""
    import asyncio
    from app.core.optimize import runner
    from app.core.providers.errors import QuotaExhaustedError
    finished = []

    async def replay(ctx, prompt, case):
        if case["id"] == "f1":
            raise QuotaExhaustedError("AI provider quota is used up: test")
        await asyncio.sleep(0.2)
        finished.append(case["id"])
        return {"output": "x", "steps": [], "sources": [], "tools": [], "dry_run": []}
    monkeypatch.setattr(runner, "replay", replay)
    user, agent = await _world()
    opt = await _start_and_run(user, agent)
    await asyncio.sleep(0.4)
    assert opt.status == "failed" and finished == [] and opt.credits_used == 0


@pytest.mark.asyncio
async def test_judge_falls_back_to_the_agent_model_when_its_quota_is_used_up(monkeypatch):
    """Found live: quotas are per model, so the cheap judge model was used up
    while the agent's model worked — the whole pass failed."""
    import time
    from app.core import llm_router
    from app.core.optimize import runner
    called = []

    async def fake_call_llm(**kw):
        called.append(kw["model"])
        if kw["model"] == "cheap":
            raise DAILY
        return SimpleNamespace(text='{"pass": true, "score": 1, "reasoning": "ok"}', input_tokens=1, output_tokens=1)
    monkeypatch.setattr(llm_router, "call_llm", fake_call_llm)
    ctx = runner.Ctx(opt_id="o", agent_id="a", user=None, org=None, tier="pro", agent_model="agent-m", agent_key="k",
                     judge_model="cheap", judge_key=None, optimizer_model="agent-m", optimizer_key="k",
                     replay_credits=1, call_credits=1, sessions=None, deadline=time.monotonic() + 60)
    await runner.settle_judge(ctx)
    assert (ctx.judge_model, ctx.judge_key) == ("agent-m", "k")
    assert await runner.judge(ctx, "c", "t", "o") == (True, 1.0, "ok") and called == ["cheap", "agent-m"]

    # Eval Harness: the same fallback per call; other errors are not retried elsewhere
    from app.core import eval_scoring
    called.clear()
    assert (await eval_scoring.judge("c", "i", "o", model="cheap", fallback=("agent-m", "k")))[0] is True
    assert called == ["cheap", "agent-m"]
    called.clear()
    assert (await eval_scoring.judge("c", "i", "o", model="cheap"))[2].startswith("judge call failed")



@pytest.mark.asyncio
async def test_no_prompt_cause_ends_ready_with_the_suggestions(faked, monkeypatch):
    """Found while planning B4: a 'not a prompt problem' diagnosis failed the
    pass and dropped the suggestions."""
    from app.core.optimize import runner

    async def call(model, key, system, user, max_tokens):
        if system == "Reply with OK.":
            return SimpleNamespace(text="OK", input_tokens=1, output_tokens=1)
        return SimpleNamespace(text=json.dumps({"causes": [], "suggestions": [
            {"type": "knowledge", "text": "Attach the internal directory as a knowledge base."}]}), input_tokens=1, output_tokens=1)
    monkeypatch.setattr(runner, "_call", call)
    user, agent = await _world()
    opt = await _start_and_run(user, agent)
    assert opt.status == "ready" and opt.candidates == [] and "see the suggestions" in opt.summary
    assert opt.diagnosis["suggestions"][0]["type"] == "knowledge"



def test_parse_json_repairs_what_gemini_flash_lite_sends():
    """Found live: 1 in 6 diagnoses came back with \\u escapes cut short and
    mixed with the Vietnamese character ("Vi ph\\u1eaạm"), and both attempts
    of the user's pass failed on it."""
    from app.core.research.llm import parse_json
    broken = '```json\n{"causes": [{"title": "Vi ph\\u1eaạm gi\\u1edbi h\\u1ea1n", "hint": "gi\\u1ea3i th\\u00ớch"}]}\n```'
    assert parse_json(broken) == {"causes": [{"title": "Vi phạm giới hạn", "hint": "giải thớch"}]}
    assert parse_json('{"a": "line one\nline two"}'.replace("\\n", "\n")) == {"a": "line one\nline two"}
    assert parse_json('{"a": "\\u00e0 ok"}') == {"a": "à ok"}  # valid escapes untouched
    assert parse_json("not json") is None


def test_circuit_open_has_a_clear_message():
    from app.core.circuit_breaker import CircuitOpenError
    from app.core.providers.errors import sanitize_error
    assert "temporarily unavailable or rate-limited" in sanitize_error(CircuitOpenError("google", 30))


def test_user_facing_messages_name_no_server_configuration():
    """An end user can't act on 'set OPTIMIZER_MODEL' or 'RESEND_API_KEY is
    not configured' — those details go to the logs. Guards the messages that
    reach users or the agent (who may repeat them)."""
    import inspect
    import re
    from app.api.v1 import runs
    from app.core import image_gen
    from app.core.optimize import runner, service
    from app.tools import email_send, text_to_speech
    config_name = re.compile(r'"[^"\n]*\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b[^"\n]*"')
    for mod in (runner, service, email_send, text_to_speech, image_gen, runs):
        for line in inspect.getsource(mod).splitlines():
            code = line.split("#")[0]
            if "logger." in code or "getLogger" in code or "settings." in code or "get_settings()." in code:
                continue
            for lit in config_name.findall(code):
                assert not re.search(r"(_KEY|_MODEL|_PATH|_PROVIDERS|\.env)\b", lit), f"{mod.__name__}: {lit}"


def test_prompts_forbid_inventing_business_facts():
    """Live run 2026-10-20 (B1, B7): with a weak model the optimizer wrote made-up
    shipping policies into proposals, after the judge decided "facts" itself."""
    from app.core.optimize import prompts
    assert "never decide yourself what is true" in prompts.DIAGNOSE
    assert "NEVER add facts about the business" in prompts.PROPOSE
    assert "concrete rule" in prompts.PROPOSE
    assert "don't judge such facts yourself" in prompts.KEEP_CRITERIA
