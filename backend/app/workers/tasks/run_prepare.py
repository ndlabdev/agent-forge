"""Before a run's engine starts: claiming a paused run to resume it, and the
preflight of a new run (model, credits reserved, the user's own key).
"""
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.engine import TIMEOUT_SECONDS, has_image_attachments
from app.models.agent import Agent
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.credit_transaction import CreditTransaction
from app.models.notification import Notification
from app.models.organization import Organization
from app.models.run import Run, RunStatus
from app.models.usage_alert import UsageAlert
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.utils.crypto import decrypt_api_key_async
from app.workers.tasks import infra
from app.workers.tasks.run_finish import _abort_paused_run, _fail

logger = logging.getLogger(__name__)


async def _claim_paused_run(db: AsyncSession, run: Run) -> str | None:
    """Take ownership of a paused run whose approval has been decided.

    Returns the decision (approved / rejected / expired), or None when there is
    nothing to resume: not paused (already resumed by a duplicate task, or
    finished), still awaiting a decision, or claimed concurrently.
    """
    state = run.resume_state
    if run.status != RunStatus.WAITING_APPROVAL or not state:
        logger.info("resume_skipped run=%s status=%s", run.id, run.status)
        return None

    approval_id = (state.get("pending") or {}).get("approval_id")
    approval = (
        await db.execute(select(ApprovalRequest).where(ApprovalRequest.id == approval_id))
    ).scalar_one_or_none() if approval_id else None
    if approval is None:
        # Nothing can ever decide this run.
        await _abort_paused_run(db, run, "RESUME_ERROR: approval request no longer exists")
        return None
    if approval.status == ApprovalStatus.PENDING:
        logger.info("resume_skipped run=%s reason=approval_pending", run.id)
        return None

    # Atomic WAITING → RUNNING transition: of two concurrent resume tasks only
    # one gets the row; the other is a no-op.
    claimed = await db.execute(
        update(Run)
        .where(Run.id == run.id, Run.status == RunStatus.WAITING_APPROVAL)
        .values(
            status=RunStatus.RUNNING,
            timeout_at=datetime.now(timezone.utc) + timedelta(seconds=TIMEOUT_SECONDS),
        )
        .returning(Run.id)
    )
    if claimed.fetchone() is None:
        await db.rollback()
        logger.info("resume_skipped run=%s reason=claimed_elsewhere", run.id)
        return None
    await db.commit()
    await db.refresh(run)
    return approval.status


async def _prepare_resumed_run(
    db: AsyncSession,
    run: Run,
    user: User,
    org: Organization | None,
    emit: Callable[[str, dict], Awaitable[None]],
) -> tuple[str, int, CreditTransaction | None, str | None, None] | None:
    """Restore model, BYOK key and the credit reservation of a resumed run.
    Returns None if the run was failed (with its reservation refunded)."""
    from app.core.llm_router import get_models, get_provider

    state = run.resume_state or {}
    model = state.get("model")
    await get_models(db)  # warm the catalog cache (provider + pricing)
    try:
        provider = get_provider(model)
    except ValueError:
        await _abort_paused_run(db, run, f"RESUME_ERROR: model {model} is no longer available")
        await emit("done", {"status": "error", "result": "RESUME_ERROR: model unavailable"})
        return None

    # The paused run keeps the billing mode it started with: a BYOK run needs
    # the key again; a platform run keeps its reserved credits even if the user
    # has added a key since.
    user_api_key: str | None = None
    if state.get("byok"):
        byok_key = (
            await db.execute(
                select(UserApiKey).where(
                    UserApiKey.user_id == user.id,
                    UserApiKey.provider == provider,
                    UserApiKey.is_active == True,  # noqa: E712
                ).limit(1)
            )
        ).scalar_one_or_none()
        try:
            user_api_key = await decrypt_api_key_async(byok_key.encrypted_key) if byok_key else None
        except Exception:
            logger.warning("byok_decrypt_failed user=%s run=%s", user.id, run.id, exc_info=True)
            user_api_key = None
        if not user_api_key:
            await _abort_paused_run(
                db, run, "BYOK_ERROR: Your API key for this provider was removed or can't be read.",
            )
            await emit("done", {"status": "error", "result": "BYOK_ERROR: API key unavailable"})
            return None
        byok_key.last_used_at = datetime.now(timezone.utc)
        credit_txn = None
        credit_cost = 0
    else:
        credit_txn = (
            await db.execute(
                select(CreditTransaction).where(
                    CreditTransaction.run_id == run.id,
                    CreditTransaction.type == "reservation",
                )
            )
        ).scalar_one_or_none()
        if credit_txn is None:
            # Platform-billed run without a live reservation — never run it
            # unpaid.
            await _abort_paused_run(db, run, "RESUME_ERROR: credit reservation not found")
            await emit("done", {"status": "error", "result": "RESUME_ERROR: credit reservation not found"})
            return None
        credit_cost = abs(int(credit_txn.amount))

    await db.commit()
    await emit("status_change", {"status": "running"})
    logger.info("run_resumed run=%s model=%s user=%s", run.id, model, user.id)
    return model, credit_cost, credit_txn, user_api_key, None


async def _prepare_new_run(
    db: AsyncSession,
    run: Run,
    agent: Agent,
    user: User,
    org: Organization | None,
    effective_tier: str,
    emit: Callable[[str, dict], Awaitable[None]],
) -> tuple[str, int, CreditTransaction | None, str | None, UsageAlert | None] | None:
    """Select the model, resolve BYOK, enforce the monthly budget, reserve
    credits and mark the run RUNNING. Returns None if the run was failed."""
    # Load AI models from DB into cache
    from app.core import provider_health, run_billing
    from app.core.llm_router import (
        get_credit_cost,
        get_models,
        get_provider,
        select_model,
    )
    db_models = await get_models(db)
    # A provider whose platform quota is used up is skipped — unless this user
    # brings their own key for it (docs/CORE_CAPABILITIES_ANALYSIS.md C3).
    redis = await infra._get_redis()
    unavailable = await provider_health.out_providers(redis)
    # …and a model whose own quota is (Google counts quota per model).
    out_models = await provider_health.out_models(redis, list(db_models))
    if unavailable or out_models:
        own = set((await db.execute(select(UserApiKey.provider).where(
            UserApiKey.user_id == user.id, UserApiKey.is_active.is_(True)))).scalars())
        unavailable = unavailable - own
        out_models = frozenset(m for m in out_models if db_models[m].provider not in own)
    model = select_model(effective_tier, agent.model_preference, run.task, db_models=db_models,
                         has_images=has_image_attachments(run.attachments), unavailable=unavailable,
                         unavailable_models=out_models)
    credit_cost = get_credit_cost(model, db_models=db_models)
    if run.mode == "research":
        # Enforced here — not only at the API — because research runs are also
        # created by the deep_research tool, steps of multi-step agents and evals.
        from app.core import research
        depth = (run.research or {}).get("depth") or "quick"
        allowed = research.allowed_depths(effective_tier)
        if depth not in allowed:
            await _fail(db, run, "RESEARCH_DEPTH_NOT_ALLOWED",
                        f"'{depth}' research isn't available on the {effective_tier} plan "
                        f"(available: {', '.join(allowed) or 'none'})")
            await emit("done", {"status": "error", "result": "RESEARCH_DEPTH_NOT_ALLOWED"})
            return None
        credit_cost = research.credit_cost(credit_cost, depth)
    elif run.batch_id:
        # A row of a list is charged by its model use when it ends
        # (run_billing.settle_list_row); it holds one credit meanwhile.
        credit_cost = run_billing.LIST_ROW_HOLD
    provider = get_provider(model)

    # Check for BYOK (Bring Your Own Key) matching the model's provider
    user_api_key: str | None = None
    byok_key_row = await db.execute(
        select(UserApiKey).where(
            UserApiKey.user_id == user.id,
            UserApiKey.provider == provider,
            UserApiKey.is_active == True,  # noqa: E712
        ).limit(1)
    )
    byok_key = byok_key_row.scalar_one_or_none()
    if byok_key:
        try:
            user_api_key = await decrypt_api_key_async(byok_key.encrypted_key)
        except Exception:
            logger.warning("byok_decrypt_failed user=%s run=%s", user.id, run.id, exc_info=True)
            await _fail(db, run, "BYOK_ERROR", "Failed to decrypt your API key. Please re-add it.")
            await emit("done", {"status": "error", "result": "BYOK_ERROR: Failed to decrypt API key"})
            return
        byok_key.last_used_at = datetime.now(timezone.utc)

    # Monthly budget cap check (personal runs only, not BYOK, not org)
    usage_alert: UsageAlert | None = None
    if not user_api_key and not org:
        alert_result = await db.execute(
            select(UsageAlert).where(UsageAlert.user_id == user.id)
        )
        usage_alert = alert_result.scalar_one_or_none()
        if usage_alert and usage_alert.monthly_budget_enabled and usage_alert.monthly_budget_limit > 0:
            from app.api.v1.usage_alerts import _get_monthly_spending
            monthly = await _get_monthly_spending(db, user.id)
            if monthly + credit_cost > usage_alert.monthly_budget_limit:
                logger.warning("budget_exceeded user=%s monthly=%d limit=%d run=%s",
                               user.id, monthly, usage_alert.monthly_budget_limit, run.id)
                await _fail(db, run, "BUDGET_EXCEEDED",
                            f"Monthly budget limit of {usage_alert.monthly_budget_limit} credits exceeded "
                            f"({monthly} used). Adjust in Settings > Usage Alerts.")
                await emit("done", {"status": "error", "result": "BUDGET_EXCEEDED"})
                return

    # Credit reservation — reserve credits atomically before execution.
    # On success: confirm (keep deducted). On failure: release (refund).
    credit_txn: CreditTransaction | None = None
    if user_api_key:
        pass  # BYOK — no credit deduction needed
    elif org:
        # Org agent: reserve from org credit pool
        updated = await db.execute(
            update(Organization)
            .where(Organization.id == org.id, Organization.credits >= credit_cost)
            .values(credits=Organization.credits - credit_cost)
            .returning(Organization.credits)
        )
        row = updated.fetchone()
        if row is None:
            logger.warning("insufficient_credits user=%s org=%s needed=%d run=%s", user.id, org.id, credit_cost, run.id)
            await _fail(db, run, "INSUFFICIENT_CREDITS", f"Org needs {credit_cost} credits for {model}")
            await emit("done", {"status": "error", "result": "INSUFFICIENT_CREDITS"})
            return

        logger.info("credits_reserved user=%s org=%s amount=%d balance=%d run=%s", user.id, org.id, credit_cost, row[0], run.id)
        credit_txn = CreditTransaction(
            user_id=user.id,
            org_id=org.id,
            type="reservation",
            amount=-credit_cost,
            balance_after=row[0],
            description=f"Org agent run: {agent.name} ({model})",
            run_id=run.id,
            reference_id=run.id,
        )
        db.add(credit_txn)
    else:
        # Personal agent: reserve from user credits
        updated = await db.execute(
            update(User)
            .where(User.id == user.id, User.credits >= credit_cost)
            .values(credits=User.credits - credit_cost)
            .returning(User.credits)
        )
        row = updated.fetchone()
        if row is None:
            logger.warning("insufficient_credits user=%s needed=%d run=%s", user.id, credit_cost, run.id)
            await _fail(db, run, "INSUFFICIENT_CREDITS", f"Need {credit_cost} credits for {model}")
            await emit("done", {"status": "error", "result": "INSUFFICIENT_CREDITS"})
            return

        logger.info("credits_reserved user=%s amount=%d balance=%d run=%s", user.id, credit_cost, row[0], run.id)
        credit_txn = CreditTransaction(
            user_id=user.id,
            type="reservation",
            amount=-credit_cost,
            balance_after=row[0],
            description=f"Agent run: {agent.name} ({model})",
            run_id=run.id,
            reference_id=run.id,
        )
        db.add(credit_txn)

    # Mark run as running — commit credit reservation + status together. Only
    # one still to run: stopped while it was set up (POST /runs/{id}/cancel),
    # the reservation is rolled back with it and it doesn't start.
    now = datetime.now(timezone.utc)
    started = (await db.execute(
        update(Run).where(Run.id == run.id, Run.status.in_(RunStatus.IN_PROGRESS))
        .values(status=RunStatus.RUNNING, started_at=now, timeout_at=now + timedelta(seconds=TIMEOUT_SECONDS))
        .returning(Run.id)
    )).first()
    if started is None:
        run_id = run.id
        await db.rollback()
        logger.info("execute_skipped run=%s reason=stopped_before_start", run_id)
        return None
    run.status, run.started_at, run.timeout_at = RunStatus.RUNNING, now, now + timedelta(seconds=TIMEOUT_SECONDS)
    await db.commit()
    await emit("status_change", {"status": "running"})
    logger.info("run_started run=%s agent=%s model=%s user=%s", run.id, agent.id, model, user.id)
    return model, credit_cost, credit_txn, user_api_key, usage_alert


async def _prompt_unavailable(db: AsyncSession, run: Run, agent: Agent, exc) -> None:
    """Fail *run*: its agent's Prompt Library prompt can't be used. Who manages
    the agent hears of it — once a day per agent, however many runs fail."""
    from datetime import timedelta
    from html import escape

    from app.core.agent_access import managers_of
    logger.warning("prompt_unavailable run=%s agent=%s reason=%s", run.id, agent.id, exc.reason)
    told = (await db.execute(select(Notification.id).where(
        Notification.agent_id == agent.id, Notification.event == "prompt_unavailable",
        Notification.created_at > datetime.now(timezone.utc) - timedelta(days=1)).limit(1))).scalar_one_or_none()
    if told is None:
        for user_id in await managers_of(db, agent):
            db.add(Notification(
                user_id=user_id, agent_id=agent.id, run_id=run.id, event="prompt_unavailable",
                title=f"{escape(agent.name[:80])} can't run: its prompt isn't available"[:200],
                body=(f"{escape(exc.message)}. Its runs stop until you link another prompt or detach it "
                      "(the agent's Config tab).")[:500]))
    await _fail(db, run, "PROMPT_UNAVAILABLE", exc.message)
