"""Scheduled runs: starting the ones that are due, delivering their results.
"""



from app.workers.celery_app import celery_app
from app.workers.loop import run_async


@celery_app.task(
    name="process_due_schedules",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def process_due_schedules() -> None:
    run_async(_process_due_schedules())


@celery_app.task(
    name="deliver_schedule_result",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
    soft_time_limit=60,
    time_limit=90,
)
def deliver_schedule_result_task(run_id: str) -> None:
    """Email a schedule's run result to its maker (workers/schedule_runner.py)."""
    from app.workers import schedule_runner
    run_async(schedule_runner.deliver_result(run_id))


async def _process_due_schedules() -> None:
    """Poll for due schedules and enqueue agent runs (workers/schedule_runner.py)."""
    from app.workers import schedule_runner
    await schedule_runner.process_due()
