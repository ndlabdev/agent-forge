"""Auto-Optimize: improving an agent's instructions from its past runs (core/optimize).
"""



from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra


@celery_app.task(
    name="app.workers.tasks.optimize_agent",
    bind=True,
    # A pass replays up to ~70 tasks; runner.WALL_BUDGET_SECONDS (45 min)
    # ends it cleanly before these limits.
    soft_time_limit=3000,
    time_limit=3300,
)
def optimize_agent_task(self, optimization_id: str) -> None:
    from app.core.metrics import task_duration_seconds
    with task_duration_seconds.labels("optimize_agent").time():
        run_async(_optimize_agent(optimization_id))


async def _optimize_agent(optimization_id: str) -> None:
    from app.core.optimize import runner
    await runner.execute(optimization_id, infra._get_session_factory())
