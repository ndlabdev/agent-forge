import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

# Context variable for per-request correlation ID
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_EXTRA_FIELDS = ("user_id", "agent_id", "run_id", "model", "credits", "duration_ms")


class _CorrelationFilter(logging.Filter):
    """Inject request_id from contextvars into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get(None)  # type: ignore[attr-defined]
        return True


class _JSONFormatter(logging.Formatter):
    """Structured JSON log formatter for production."""

    def format(self, record: logging.LogRecord) -> str:
        log: dict = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        req_id = getattr(record, "request_id", None)
        if req_id:
            log["request_id"] = req_id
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
            "%(asctime)s %(levelname)-8s %(name)s [%(request_id)s] | %(message)s",
            datefmt="%H:%M:%S",
            defaults={"request_id": "-"},
        ))

    # Add correlation filter to inject request_id
    handler.addFilter(_CorrelationFilter())

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers = [handler]

    # Quiet noisy third-party loggers
    # (pdfminer, under pdfplumber, logs every token of a PDF at DEBUG: megabytes per document.)
    for name in ("httpx", "httpcore", "httpx2", "httpcore2", "uvicorn.access", "celery", "pdfminer", "PIL"):
        logging.getLogger(name).setLevel(logging.WARNING)
    # …but what beat sends, and when, stays visible ("Sending due task …"):
    # the only trace that periodic jobs (schedules, sweeps) are being fired.
    logging.getLogger("celery.beat").setLevel(logging.INFO)
