"""Batch runs: advancing a batch, and the sweep that catches a batch left behind
(workers/batch_runner.py holds the logic).
"""



from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra

# workers/batch_runner.py: no task watches a batch; these two only nudge it.


@celery_app.task(
    name="advance_batch",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    soft_time_limit=30,
    time_limit=45,
)
def advance_batch_task(batch_id: str) -> None:
    """Hand out the items of a batch that may run now."""
    from app.workers import batch_runner
    run_async(batch_runner.advance(batch_id))


@celery_app.task(name="sweep_batches", soft_time_limit=55, time_limit=70)
def sweep_batches_task() -> None:
    """Record batch items whose run ended unnoticed, and advance batches nobody is advancing."""
    async def _go() -> None:
        redis_conn = await infra._get_redis()
        if not await redis_conn.set("lock:sweep_batches", "1", nx=True, ex=55):
            return
        from app.workers import batch_runner
        await batch_runner.sweep()
    run_async(_go())
