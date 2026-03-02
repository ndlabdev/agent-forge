import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone, timedelta

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)
from sqlalchemy import case, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.config import get_settings
from app.core import memory
from app.core.engine import AgentEngine, TIMEOUT_SECONDS
from app.models.agent import Agent
from app.models.agent_memory import AgentMemory
from app.models.credit_transaction import CreditTransaction
from app.models.run import Run
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.utils.crypto import decrypt_api_key
from app.workers.celery_app import celery_app

settings = get_settings()

# Lazy init — engine created after Celery fork, not in parent process.
# SQLAlchemy async engine must NOT be shared across forked processes.
_engine = None
_session_factory = None


def _get_session_factory() -> async_sessionmaker:
    global _engine, _session_factory
    if _session_factory is None:
        _engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
        _session_factory = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)
    return _session_factory


async def _publish(conn: aioredis.Redis, channel: str, event: str, data: dict) -> None:
    await conn.publish(channel, json.dumps({"event": event, "data": data}))


def _make_emit(conn: aioredis.Redis, run_id: str) -> Callable[[str, dict], Awaitable[None]]:
    async def emit(event: str, data: dict) -> None:
        await _publish(conn, f"run:{run_id}", event, data)
    return emit


@celery_app.task(
    name="run_agent",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def run_agent_task(self, run_id: str) -> None:
    asyncio.run(_execute(run_id))


async def _execute(run_id: str) -> None:
    redis_conn = await aioredis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        await _execute_inner(run_id, redis_conn)
    finally:
        await redis_conn.aclose()


async def _execute_inner(run_id: str, redis_conn: aioredis.Redis) -> None:
    emit = _make_emit(redis_conn, run_id)

    async with _get_session_factory()() as db:
        # Load run
        result = await db.execute(select(Run).where(Run.id == run_id))
        run = result.scalar_one_or_none()
        if not run:
            return

        # Load agent + user
        agent_result = await db.execute(select(Agent).where(Agent.id == run.agent_id))
        agent = agent_result.scalar_one_or_none()

        user_result = await db.execute(select(User).where(User.id == run.user_id))
        user = user_result.scalar_one_or_none()

        if not agent or not user:
            await _fail(db, run, "SETUP_ERROR", "Agent or user not found")
            await emit("done", {"status": "error", "result": "SETUP_ERROR: Agent or user not found"})
            return

        # Check for BYOK (Bring Your Own Key)
        user_api_key: str | None = None
        byok_key_row = await db.execute(
            select(UserApiKey).where(
                UserApiKey.user_id == user.id,
                UserApiKey.provider == "anthropic",
                UserApiKey.is_active == True,  # noqa: E712
            ).limit(1)
        )
        byok_key = byok_key_row.scalar_one_or_none()
        if byok_key:
            try:
                user_api_key = decrypt_api_key(byok_key.encrypted_key)
            except Exception:
                await _fail(db, run, "BYOK_ERROR", "Failed to decrypt your API key. Please re-add it.")
                await emit("done", {"status": "error", "result": "BYOK_ERROR: Failed to decrypt API key"})
                return
            byok_key.last_used_at = datetime.now(timezone.utc)

        # Determine model and credit cost before deducting
        from app.core.llm_router import select_model, get_credit_cost
        model = select_model(user.tier, agent.model_preference, run.task)
        credit_cost = get_credit_cost(model)

        # Skip credit deduction for BYOK users
        if user_api_key:
            await db.commit()
        else:
            # Deduct credits atomically — WHERE credits >= cost prevents race conditions
            updated = await db.execute(
                update(User)
                .where(User.id == user.id, User.credits >= credit_cost)
                .values(credits=User.credits - credit_cost)
                .returning(User.credits)
            )
            await db.commit()

            row = updated.fetchone()
            if row is None:
                await _fail(db, run, "INSUFFICIENT_CREDITS", f"Need {credit_cost} credits for {model}")
                await emit("done", {"status": "error", "result": "INSUFFICIENT_CREDITS"})
                return

            balance_after = row[0]

            # Audit trail
            db.add(CreditTransaction(
                user_id=user.id,
                type="deduction",
                amount=-credit_cost,
                balance_after=balance_after,
                description=f"Agent run: {agent.name} ({model})",
                run_id=run.id,
                reference_id=run.id,
            ))
            await db.commit()

        # Mark run as running
        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        run.timeout_at = datetime.now(timezone.utc) + timedelta(seconds=TIMEOUT_SECONDS)
        await emit("status_change", {"status": "running"})
        await db.commit()

        # Execute engine
        start_ms = _now_ms()
        try:
            engine = AgentEngine()
            result_text, steps, total_tokens, total_cost, model_used = await engine.run(
                agent=agent,
                run=run,
                user_tier=user.tier,
                db=db,
                emit=emit,
                user_api_key=user_api_key,
            )

            credits_used = 0 if user_api_key else credit_cost

            run.status = "success"
            run.result = result_text
            run.steps = steps
            run.total_tokens = total_tokens
            run.total_cost = total_cost
            run.credits_used = credits_used
            run.model_used = model_used
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)

            await _update_agent_stats(db, agent.id, success=True)

            # Store run as long-term memory (ChromaDB + PostgreSQL audit)
            embedding_id = await memory.store(agent.id, run.id, run.task, result_text)
            db.add(AgentMemory(
                agent_id=agent.id,
                run_id=run.id,
                content=f"Task: {run.task[:300]}\n\nResult: {result_text[:500]}",
                memory_type="run",
                embedding_id=embedding_id,
            ))

            await emit("done", {"status": "success", "result": result_text})

        except TimeoutError:
            run.status = "timeout"
            run.error_message = "Task exceeded time limit"
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            await _update_agent_stats(db, agent.id, success=False)
            await emit("done", {"status": "timeout", "result": "Task exceeded time limit"})

        except Exception as exc:
            run.status = "error"
            run.error_message = str(exc)[:500]
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            await _update_agent_stats(db, agent.id, success=False)
            await emit("done", {"status": "error", "result": str(exc)[:500]})

        await db.commit()


async def _update_agent_stats(db: AsyncSession, agent_id: str, success: bool) -> None:
    """Atomically update total_runs and success_rate using SQL expressions."""
    success_increment = 1 if success else 0
    await db.execute(
        update(Agent)
        .where(Agent.id == agent_id)
        .values(
            total_runs=Agent.total_runs + 1,
            success_rate=case(
                (Agent.total_runs == 0, 100.0 * success_increment),
                else_=(
                    (Agent.success_rate * Agent.total_runs / 100 + success_increment)
                    / (Agent.total_runs + 1) * 100
                ),
            ),
        )
    )


async def _fail(db: AsyncSession, run: Run, code: str, message: str) -> None:
    run.status = "error"
    run.error_message = f"{code}: {message}"
    run.completed_at = datetime.now(timezone.utc)
    await db.commit()


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)
