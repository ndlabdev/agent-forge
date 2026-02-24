import asyncio
from datetime import datetime, timezone, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.config import get_settings
from app.core.engine import AgentEngine, TIMEOUT_SECONDS
from app.models.agent import Agent
from app.models.run import Run
from app.models.user import User
from app.workers.celery_app import celery_app

settings = get_settings()

_engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
_session_factory = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)


@celery_app.task(name="run_agent", bind=True, max_retries=0)
def run_agent_task(self, run_id: str) -> None:
    asyncio.run(_execute(run_id))


async def _execute(run_id: str) -> None:
    async with _session_factory() as db:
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
            return

        # Check + deduct credits atomically (prevent race conditions)
        updated = await db.execute(
            update(User)
            .where(User.id == user.id, User.credits >= 1)
            .values(credits=User.credits - 1)
        )
        await db.commit()
        if updated.rowcount == 0:
            await _fail(db, run, "INSUFFICIENT_CREDITS", "Not enough credits")
            return

        # Mark run as running
        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        run.timeout_at = datetime.now(timezone.utc) + timedelta(seconds=TIMEOUT_SECONDS)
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
            )

            credits_used = max(1, round(total_cost * 100))  # 1 credit ≈ $0.01

            run.status = "success"
            run.result = result_text
            run.steps = steps
            run.total_tokens = total_tokens
            run.total_cost = total_cost
            run.credits_used = credits_used
            run.model_used = model_used
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)

            # Update agent stats
            agent.total_runs += 1
            current_successes = round(agent.success_rate * (agent.total_runs - 1) / 100)
            agent.success_rate = round((current_successes + 1) / agent.total_runs * 100, 2)

        except TimeoutError:
            run.status = "timeout"
            run.error_message = "Task exceeded time limit"
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            if agent:
                agent.total_runs += 1
                # success_rate stays the same (timeout not counted as success)
                current_successes = round(agent.success_rate * (agent.total_runs - 1) / 100)
                agent.success_rate = round(current_successes / agent.total_runs * 100, 2)

        except Exception as exc:
            run.status = "error"
            run.error_message = str(exc)[:500]
            run.duration_ms = _now_ms() - start_ms
            run.completed_at = datetime.now(timezone.utc)
            if agent:
                agent.total_runs += 1
                current_successes = round(agent.success_rate * (agent.total_runs - 1) / 100)
                agent.success_rate = round(current_successes / agent.total_runs * 100, 2)

        await db.commit()


async def _fail(db: AsyncSession, run: Run, code: str, message: str) -> None:
    run.status = "error"
    run.error_message = f"{code}: {message}"
    run.completed_at = datetime.now(timezone.utc)
    await db.commit()


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)
