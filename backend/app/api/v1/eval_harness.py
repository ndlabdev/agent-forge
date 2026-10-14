"""Agent Eval Harness — suite CRUD (L0). Execution + scoring added in L1."""

import asyncio
import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent
from app.core import run_cost
from app.core.rate_limit import check_rate_limit
from app.core.database import get_db
from app.models.agent import Agent
from app.models.eval import EvalCaseResult, EvalRun, EvalStatus, EvalSuite
from app.models.organization import Organization
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.models.run import Run, RunStatus
from app.schemas.eval import (
    MAX_EVAL_CASES,
    CaseFromRun,
    EvalCaseDef,
    EvalCaseResultOut,
    EvalRunCreate,
    EvalRunDetailOut,
    EvalRunOut,
    EvalSuiteCreate,
    EvalSuiteOut,
    EvalSuiteUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter()

EVAL_STARTS_PER_HOUR = 20
# Evals of one account running at the same time (each holds a worker while it lasts).
EVALS_AT_ONCE = {"pro": 2, "business": 5}


def _require_paid(user: User) -> None:
    if user.tier == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The eval harness requires a Pro or Business plan.",
        )


# What an eval reads from one agent's own run: the documents it retrieved and
# cited. A multi-step agent's answer comes out of several agents' runs.
_SINGLE_STEP_ASSERTIONS = {"retrieves_source", "cites_source", "faithfulness"}


def _check_cases_fit(agent: Agent, cases: list[dict]) -> None:
    """An agent with steps is judged on its final answer only, and its evals
    run unattended."""
    if not agent.pipeline:
        return
    for case in cases:
        if case.get("research"):
            reason = "Deep Research cases don't apply to an agent with steps"
        elif any(a.get("type") in _SINGLE_STEP_ASSERTIONS for a in case.get("assertions") or []):
            reason = "Source and faithfulness checks don't apply to an agent with steps"
        else:
            continue
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EVAL_CASE_NOT_FOR_MULTI_STEP", "message": reason},
        )


def _require_unattended(agent: Agent) -> None:
    from app.schemas.pipeline import has_approval_step
    if has_approval_step(agent.pipeline):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EVAL_HAS_APPROVAL_STEP",
                    "message": "An eval runs unattended, and this agent has a step that waits for approval"},
        )


async def _get_owned_suite(suite_id: str, user_id: str, db: AsyncSession) -> EvalSuite:
    suite = (
        await db.execute(
            select(EvalSuite).where(and_(EvalSuite.id == suite_id, EvalSuite.user_id == user_id))
        )
    ).scalar_one_or_none()
    if not suite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EVAL_SUITE_NOT_FOUND", "message": "Eval suite not found"},
        )
    return suite


@router.post("/{agent_id}/eval-suites", status_code=status.HTTP_201_CREATED, summary="Create an eval suite")
async def create_suite(
    agent_id: str,
    body: EvalSuiteCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _require_paid(current_user)
    agent = await get_owned_agent(agent_id, current_user.id, db)
    _check_cases_fit(agent, [c.model_dump() for c in body.cases])

    suite = EvalSuite(
        agent_id=agent_id,
        user_id=current_user.id,
        name=body.name,
        description=body.description,
        cases=[c.model_dump() for c in body.cases],
    )
    db.add(suite)
    await db.commit()
    await db.refresh(suite)
    return {"status": "success", "data": EvalSuiteOut.model_validate(suite).model_dump()}


# The reference answer a judge compares later answers with.
_REFERENCE_CHARS = 1_500
_FROM_RUN_CRITERIA = (
    "The answer is as correct and complete as the reference answer below and does not contradict it. "
    "Wording may differ.\n\nReference answer:\n{reference}"
)


@router.post("/{agent_id}/eval-suites/from-run", status_code=status.HTTP_201_CREATED,
             summary="Add a run as a test case (to a suite, or a new one)")
async def case_from_run(
    agent_id: str,
    body: CaseFromRun,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _require_paid(current_user)
    await check_rate_limit(f"rl:eval_case_from_run:{current_user.id}", limit=60, window_seconds=60)
    agent = await get_owned_agent(agent_id, current_user.id, db)
    # Only a run of this agent the user made themselves, that answered, and is
    # a real one (not a step, not an eval's own case run).
    run = (await db.execute(select(Run).where(
        Run.id == body.run_id, Run.user_id == current_user.id, Run.agent_id == agent.id))).scalar_one_or_none()
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "RUN_NOT_FOUND", "message": "Run not found"})
    if run.status != RunStatus.SUCCESS or not (run.result or "").strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "RUN_HAS_NO_ANSWER",
                            "message": "Only a run that finished with an answer can become a test case"})
    if run.parent_run_id or run.origin == "eval" or run.mode == "research":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "RUN_NOT_A_CASE",
                            "message": "Only a run started directly (not a step, an eval or Deep Research) can become a test case"})
    case = EvalCaseDef(input=run.task[:10_000], assertions=[{
        "type": "judge", "criteria": _FROM_RUN_CRITERIA.format(reference=(run.result or "")[:_REFERENCE_CHARS])[:2000],
    }]).model_dump()
    case["id"] = secrets.token_hex(4)

    if body.suite_name:
        suite = EvalSuite(agent_id=agent.id, user_id=current_user.id, name=body.suite_name.strip(), cases=[case])
        db.add(suite)
    else:
        suite = await _get_owned_suite(body.suite_id, current_user.id, db)
        if suite.agent_id != agent.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "SUITE_NOT_FOUND", "message": "Suite not found"})
        # One writer per suite: two runs added at once can't both pass the limit.
        await db.execute(select(EvalSuite.id).where(EvalSuite.id == suite.id).with_for_update())
        await db.refresh(suite)
        if len(suite.cases or []) >= MAX_EVAL_CASES:
            raise HTTPException(status.HTTP_409_CONFLICT, {"code": "SUITE_FULL",
                                "message": f"A suite can have up to {MAX_EVAL_CASES} cases"})
        suite.cases = [*(suite.cases or []), case]
        suite.revision = (suite.revision or 1) + 1
    await db.commit()
    await db.refresh(suite)
    return {"status": "success", "data": EvalSuiteOut.model_validate(suite).model_dump()}


@router.get("/{agent_id}/eval-suites", summary="List eval suites for an agent")
async def list_suites(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)
    rows = (
        await db.execute(
            select(EvalSuite)
            .where(and_(EvalSuite.agent_id == agent_id, EvalSuite.user_id == current_user.id))
            .order_by(EvalSuite.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return {"status": "success", "data": [EvalSuiteOut.model_validate(s).model_dump() for s in rows]}


@router.get("/{agent_id}/eval-suites/{suite_id}/estimate", summary="Estimate credit cost of running this eval")
async def estimate_eval(
    agent_id: str,
    suite_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Approximate credits a full eval run would use = cases × per-case agent cost.

    Model-judged checks add one credit per JUDGE_CALLS_PER_CREDIT (an upper bound:
    a verdict reused from the cache is free). Per-case cost can vary slightly with the auto model heuristic, hence 'estimate'.
    """
    suite = await _get_owned_suite(suite_id, current_user.id, db)
    agent = (
        await db.execute(select(Agent).where(Agent.id == suite.agent_id))
    ).scalar_one_or_none()
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"},
        )
    data, _ = await _estimate(db, suite, agent, current_user)
    return {"status": "success", "data": data}


async def _estimate(db: AsyncSession, suite: EvalSuite, agent: Agent, user: User) -> tuple[dict, Organization | None]:
    """What a full run of *suite* is expected to cost, and whose credits pay
    (the agent's organization's, or the user's)."""
    from app.core.llm_router import get_credit_cost, get_models, get_provider, select_model

    # Effective tier mirrors execution (org pool overrides personal).
    tier = user.tier
    org = None
    if agent.org_id:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == agent.org_id, Organization.is_active == True)  # noqa: E712
            )
        ).scalar_one_or_none()
        if org:
            tier = org.tier

    db_models = await get_models(db)
    sample = str(suite.cases[0].get("input", "")) if suite.cases else ""
    cases = suite.cases or []

    # Model-judged checks on the platform's keys: one credit per JUDGE_CALLS_PER_CREDIT
    # (at most — verdicts reused from the cache cost nothing).
    from app.schemas.eval import JUDGE_CALLS_PER_CREDIT
    judged = sum(1 for c in cases for a in c.get("assertions") or [] if a.get("type") in ("judge", "faithfulness"))
    judge_credits = -(-judged // JUDGE_CALLS_PER_CREDIT)

    if agent.pipeline:
        # A case is a run of the steps: what that costs is worked out in one place.
        cost = await run_cost.estimate(
            db, agent, user_id=user.id, tier=tier, sample_task=sample, db_models=db_models)
        return {
            "cases": len(cases),
            "research_cases": 0,
            "model": cost.model,
            "credit_per_case": cost.credits,
            "judge_credits": judge_credits,
            "estimated_credits": cost.credits * len(cases) + judge_credits,
            "byok": cost.byok,
        }, org

    model = select_model(tier, agent.model_preference, sample, db_models=db_models)
    provider = get_provider(model, db_models)

    # BYOK for this provider → the run is free of credits.
    has_byok = (
        await db.execute(
            select(UserApiKey.id).where(
                UserApiKey.user_id == user.id,
                UserApiKey.provider == provider,
                UserApiKey.is_active == True,  # noqa: E712
            )
        )
    ).scalar_one_or_none() is not None

    from app.core import research as deep_research
    per_case = 0 if has_byok else get_credit_cost(model, db_models=db_models)
    research_cases = [c for c in cases if c.get("research")]
    estimated = sum(
        deep_research.credit_cost(per_case, c["research"].get("depth")) if per_case and c.get("research") else per_case
        for c in cases
    )
    return {
        "cases": len(cases),
        "research_cases": len(research_cases),
        "model": model,
        "credit_per_case": per_case,
        "judge_credits": judge_credits,
        "estimated_credits": estimated + judge_credits,
        "byok": has_byok,
    }, org


@router.get("/{agent_id}/eval-suites/{suite_id}", summary="Get an eval suite")
async def get_suite(
    agent_id: str,
    suite_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    suite = await _get_owned_suite(suite_id, current_user.id, db)
    return {"status": "success", "data": EvalSuiteOut.model_validate(suite).model_dump()}


@router.patch("/{agent_id}/eval-suites/{suite_id}", summary="Update an eval suite")
async def update_suite(
    agent_id: str,
    suite_id: str,
    body: EvalSuiteUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    suite = await _get_owned_suite(suite_id, current_user.id, db)
    updates = body.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is not None:
        suite.name = updates["name"]
    if "description" in updates:
        suite.description = updates["description"]
    if "cases" in updates and updates["cases"] is not None:
        agent = (await db.execute(select(Agent).where(Agent.id == suite.agent_id))).scalar_one_or_none()
        if agent:
            _check_cases_fit(agent, updates["cases"])
        if updates["cases"] != suite.cases:
            # Evals record the revision they ran: results of another revision
            # are compared case by case (by id), never position by position.
            suite.revision = (suite.revision or 1) + 1
        suite.cases = updates["cases"]
    await db.commit()
    await db.refresh(suite)
    return {"status": "success", "data": EvalSuiteOut.model_validate(suite).model_dump()}


@router.delete("/{agent_id}/eval-suites/{suite_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an eval suite")
async def delete_suite(
    agent_id: str,
    suite_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    suite = await _get_owned_suite(suite_id, current_user.id, db)
    await db.delete(suite)
    await db.commit()


# ── Eval runs ────────────────────────────────────────────────


def _case_key(row: EvalCaseResult) -> str:
    """Which case a result is of: its id, or (results from before case ids) its position."""
    return (row.case_def or {}).get("id") or f"#{row.case_index}"


async def _get_owned_eval_run(run_id: str, user_id: str, db: AsyncSession) -> EvalRun:
    run = (
        await db.execute(
            select(EvalRun).where(and_(EvalRun.id == run_id, EvalRun.user_id == user_id))
        )
    ).scalar_one_or_none()
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EVAL_RUN_NOT_FOUND", "message": "Eval run not found"},
        )
    return run


@router.post("/{agent_id}/eval-suites/{suite_id}/run", status_code=status.HTTP_201_CREATED, summary="Start an eval run")
async def start_eval_run(
    agent_id: str,
    suite_id: str,
    body: EvalRunCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _require_paid(current_user)
    suite = await _get_owned_suite(suite_id, current_user.id, db)
    if not suite.cases:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CASES", "message": "Suite has no cases"},
        )

    agent = (await db.execute(select(Agent).where(Agent.id == suite.agent_id))).scalar_one_or_none()
    if not agent:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "AGENT_NOT_FOUND", "message": "Agent not found"})
    _require_unattended(agent)

    # How often, how many at once, and whether it can be paid for — checked
    # before anything is created. Every case is a paid run, and a run of the
    # whole suite holds a worker while it lasts.
    await check_rate_limit(f"rl:eval_start:{current_user.id}", limit=EVAL_STARTS_PER_HOUR, window_seconds=3600)
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"eval_user:{current_user.id}"})
    running = (await db.execute(select(func.count()).select_from(EvalRun).where(
        EvalRun.user_id == current_user.id, EvalRun.status.in_(EvalStatus.ACTIVE)))).scalar() or 0
    at_once = EVALS_AT_ONCE.get(current_user.tier, 1)
    if running >= at_once:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {
            "code": "EVAL_CONCURRENT_LIMIT",
            "message": f"Up to {at_once} evals can run at once on your plan. Wait for one to finish, or cancel it."})
    cost, org = await _estimate(db, suite, agent, current_user)
    needed = cost["estimated_credits"] * body.repeats
    balance = org.credits if org else current_user.credits
    if needed > (balance or 0):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, {
            "code": "INSUFFICIENT_CREDITS",
            "message": f"This eval needs about {needed} credits; {balance or 0} are left."})

    # One active eval run per suite at a time. Serialize concurrent starts on
    # the same suite with a txn-scoped advisory lock so the check+insert below
    # is atomic (two parallel POSTs can't both pass the count and double-create).
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"eval_run:{suite_id}"},
    )
    active = (
        await db.execute(
            select(func.count()).select_from(EvalRun).where(
                EvalRun.suite_id == suite_id, EvalRun.status.in_(EvalStatus.ACTIVE)
            )
        )
    ).scalar() or 0
    if active > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EVAL_ALREADY_RUNNING", "message": "This suite already has a running eval"},
        )

    baseline_id = body.baseline_run_id
    if not baseline_id:
        # Compare with the latest finished eval of this suite on another version
        # of the agent (what changed is the agent) — or, failing that, the latest.
        finished = (EvalStatus.COMPLETED, EvalStatus.PARTIAL)
        base = select(EvalRun.id).where(EvalRun.suite_id == suite_id, EvalRun.status.in_(finished)) \
            .order_by(EvalRun.created_at.desc()).limit(1)
        baseline_id = (await db.execute(
            base.where(EvalRun.agent_version.is_distinct_from(agent.version)))).scalar_one_or_none() \
            or (await db.execute(base)).scalar_one_or_none()
    # Validate baseline belongs to the same suite (if provided).
    if body.baseline_run_id:
        ok = (
            await db.execute(
                select(EvalRun.id).where(
                    EvalRun.id == body.baseline_run_id,
                    EvalRun.suite_id == suite_id,
                    EvalRun.user_id == current_user.id,
                )
            )
        ).scalar_one_or_none()
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_BASELINE", "message": "Baseline run not found for this suite"},
            )

    from app.workers import eval_runner
    eval_run = EvalRun(
        suite_id=suite_id,
        agent_id=suite.agent_id,
        user_id=current_user.id,
        baseline_run_id=baseline_id,
        status=EvalStatus.RUNNING,
        total_cases=len(suite.cases) * body.repeats,
        repeats=body.repeats,
        agent_version=agent.version,
        suite_revision=suite.revision,
        concurrency=min(body.concurrency, eval_runner.max_concurrency(current_user.tier)),
    )
    db.add(eval_run)
    await db.flush()
    # The cases, as they are now, are the eval's queue (workers/eval_runner.py).
    eval_runner.add_cases(db, eval_run, list(suite.cases), repeats=body.repeats)
    await db.commit()
    await db.refresh(eval_run)

    from app.workers.tasks import run_eval_task
    await asyncio.to_thread(run_eval_task.delay, eval_run.id)

    return {"status": "success", "data": EvalRunOut.model_validate(eval_run).model_dump()}


@router.get("/{agent_id}/eval-suites/{suite_id}/eval-runs", summary="List eval runs for a suite")
async def list_eval_runs(
    agent_id: str,
    suite_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, ge=1, le=100),
) -> dict:
    await _get_owned_suite(suite_id, current_user.id, db)
    rows = (
        await db.execute(
            select(EvalRun)
            .where(and_(EvalRun.suite_id == suite_id, EvalRun.user_id == current_user.id))
            .order_by(EvalRun.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return {"status": "success", "data": [EvalRunOut.model_validate(r).model_dump() for r in rows]}


@router.get("/{agent_id}/eval-runs/{run_id}", summary="Get eval run detail with case results + regression")
async def get_eval_run(
    agent_id: str,
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    eval_run = await _get_owned_eval_run(run_id, current_user.id, db)

    results = (
        await db.execute(
            select(EvalCaseResult)
            .where(EvalCaseResult.eval_run_id == run_id)
            .order_by(EvalCaseResult.case_index.asc(), EvalCaseResult.attempt.asc())
        )
    ).scalars().all()

    # Regression vs baseline, case by case — matched by the case's id (its
    # position may have changed), each case judged over all its runs:
    # passed (every run passed), failed (none), flaky (they disagree).
    scored = ("success", "error", "timeout")  # a case that never ran says nothing

    def verdicts(rows) -> dict[str, str]:
        runs: dict[str, list[bool]] = {}
        for r in rows:
            if r.status in scored:
                runs.setdefault(_case_key(r), []).append(bool(r.passed))
        return {k: "pass" if all(v) else "fail" if not any(v) else "flaky" for k, v in runs.items()}

    regressions: dict[int, str] = {}
    baseline_outputs: dict[int, str] = {}
    baseline = None
    if eval_run.baseline_run_id:
        base = await db.get(EvalRun, eval_run.baseline_run_id)
        if base is not None:
            baseline = {"id": base.id, "agent_version": base.agent_version, "suite_revision": base.suite_revision,
                        "created_at": base.created_at}
            base_rows = (await db.execute(
                select(EvalCaseResult).where(EvalCaseResult.eval_run_id == base.id))).scalars().all()
            was, now = verdicts(base_rows), verdicts(results)
            first_output: dict[str, str] = {}
            for b in sorted(base_rows, key=lambda r: r.attempt or 0):
                if b.status in scored:
                    first_output.setdefault(_case_key(b), (b.output or "")[:4000])
            for r in results:
                key = _case_key(r)
                if key not in was or key not in now or r.case_index in regressions:
                    continue
                before, after = was[key], now[key]
                if key in first_output:
                    baseline_outputs[r.case_index] = first_output[key]
                regressions[r.case_index] = (
                    "flaky" if after == "flaky"
                    else "regressed" if before == "pass" and after == "fail"
                    else "fixed" if before != "pass" and after == "pass"
                    else "same")

    data = EvalRunDetailOut.model_validate(eval_run).model_dump()
    data["case_results"] = [{**EvalCaseResultOut.model_validate(r).model_dump(), "case_id": (r.case_def or {}).get("id")}
                            for r in results]
    data["regressions"] = regressions
    data["baseline"] = baseline
    data["baseline_outputs"] = baseline_outputs
    return {"status": "success", "data": data}


@router.post("/{agent_id}/eval-runs/{run_id}/cancel", summary="Cancel a running eval")
async def cancel_eval_run(
    agent_id: str,
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    eval_run = await _get_owned_eval_run(run_id, current_user.id, db)
    if eval_run.status not in EvalStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NOT_ACTIVE", "message": "Eval run is not active"},
        )
    eval_run.status = EvalStatus.CANCELLED
    await db.commit()
    # Nothing more is handed out; the cases under way finish and are scored,
    # then the eval is closed (workers/eval_runner.py).
    from app.workers.tasks import run_eval_task
    await asyncio.to_thread(run_eval_task.delay, eval_run.id)
    return {"status": "success", "data": EvalRunOut.model_validate(eval_run).model_dump()}
