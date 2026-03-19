import json
import logging
import sys
from datetime import datetime, timezone

_EXTRA_FIELDS = ("user_id", "agent_id", "run_id", "model", "credits", "duration_ms")


class _JSONFormatter(logging.Formatter):
    """Structured JSON log formatter for production."""

    def format(self, record: logging.LogRecord) -> str:
        log: dict = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info and record.exc_info[0] is not None:
            log["exc"] = self.formatException(record.exc_info)
        for key in _EXTRA_FIELDS:
            val = getattr(record, key, None)
            if val is not None:
                log[key] = val
        return json.dumps(log, default=str)


def setup_logging() -> None:
    """Configure root logger: JSON in production, readable in dev."""
    from app.config import get_settings

    settings = get_settings()
    level = logging.DEBUG if settings.DEBUG else logging.INFO

    handler = logging.StreamHandler(sys.stdout)
    if settings.APP_ENV == "production":
        handler.setFormatter(_JSONFormatter())
    else:
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)-8s %(name)s | %(message)s",
            datefmt="%H:%M:%S",
        ))

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers = [handler]

    # Quiet noisy third-party loggers
    for name in ("httpx", "httpcore", "uvicorn.access", "chromadb", "celery"):
        logging.getLogger(name).setLevel(logging.WARNING)
    # Suppress ChromaDB internal telemetry errors (posthog version mismatch)
    logging.getLogger("chromadb.telemetry").setLevel(logging.CRITICAL)
