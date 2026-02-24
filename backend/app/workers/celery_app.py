from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "agentforge",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    # Ack after task completes — ensures retry on worker crash
    task_acks_late=True,
    # Process one task at a time per worker (long-running tasks)
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)
