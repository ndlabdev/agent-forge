import asyncio
import logging
import time

from app.tools.base import Tool
from app.tools.calculator import CalculatorTool
from app.tools.code_execute import CodeExecuteTool
from app.tools.database_query import DatabaseQueryTool
from app.tools.email_send import EmailSendTool
from app.tools.file_create import FileCreateTool
from app.tools.github_tool import GitHubTool
from app.tools.google_sheets import GoogleSheetsTool
from app.tools.http_request import HttpRequestTool
from app.tools.image_generate import ImageGenerateTool
from app.tools.json_transform import JsonTransformTool
from app.tools.pdf_read import PdfReadTool
from app.tools.regex_tool import RegexTool
from app.tools.s3_upload import S3UploadTool
from app.tools.slack_notify import SlackNotifyTool
from app.tools.text_to_speech import TextToSpeechTool
from app.tools.web_scrape import WebScrapeTool
from app.tools.web_search import WebSearchTool

logger = logging.getLogger(__name__)

# Tool factories — fresh instance per run to avoid shared state (e.g. EmailSendTool._send_count)
_FACTORIES: dict[str, type[Tool]] = {
    "web_search": WebSearchTool,
    "web_scrape": WebScrapeTool,
    "http_request": HttpRequestTool,
    "email_send": EmailSendTool,
    "file_create": FileCreateTool,
    "calculator": CalculatorTool,
    "json_transform": JsonTransformTool,
    "regex_tool": RegexTool,
    "slack_notify": SlackNotifyTool,
    "code_execute": CodeExecuteTool,
    "database_query": DatabaseQueryTool,
    "pdf_read": PdfReadTool,
    "image_generate": ImageGenerateTool,
    "google_sheets": GoogleSheetsTool,
    "github": GitHubTool,
    "s3_upload": S3UploadTool,
    "text_to_speech": TextToSpeechTool,
}

ALL_TOOL_NAMES: list[str] = list(_FACTORIES.keys())

# ── In-memory cache for DB tool metadata ─────────────────────

_CACHE_TTL = 60  # seconds
_cache: dict[str, dict] = {}  # name -> {description, input_schema}
_cache_ts: float = 0.0
_cache_lock = asyncio.Lock()


def invalidate_tool_cache() -> None:
    """Clear the in-memory tool metadata cache (called after admin updates)."""
    global _cache, _cache_ts
    _cache = {}
    _cache_ts = 0.0


async def _load_tool_metadata() -> dict[str, dict]:
    """Load active tool metadata from DB with TTL caching."""
    global _cache, _cache_ts

    if _cache and (time.monotonic() - _cache_ts) < _CACHE_TTL:
        return _cache

    async with _cache_lock:
        # Double-check after acquiring lock (another coroutine may have refreshed)
        if _cache and (time.monotonic() - _cache_ts) < _CACHE_TTL:
            return _cache

        try:
            from app.core.database import AsyncSessionFactory
            from app.models.tool import Tool as ToolModel
            from sqlalchemy import select

            async with AsyncSessionFactory() as session:
                result = await session.execute(
                    select(
                        ToolModel.name,
                        ToolModel.description,
                        ToolModel.input_schema,
                    ).where(ToolModel.is_active.is_(True))
                )
                rows = result.all()

            _cache = {
                row.name: {
                    "description": row.description,
                    "input_schema": row.input_schema,
                }
                for row in rows
            }
            _cache_ts = time.monotonic()
            logger.debug("tool_cache_refreshed count=%d", len(_cache))
        except Exception:
            logger.warning("Failed to load tool metadata from DB, using hardcoded defaults", exc_info=True)
            # Fallback: allow all tools with their hardcoded metadata
            if not _cache:
                _cache = {name: {} for name in _FACTORIES}
                _cache_ts = time.monotonic()

    return _cache


async def get_active_tool_names() -> set[str]:
    """Return names of all active tools from DB."""
    metadata = await _load_tool_metadata()
    return {name for name in _FACTORIES if name in metadata}


async def get_tools_async(names: list[str]) -> list[Tool]:
    """Return fresh Tool instances with DB metadata overrides for active tools."""
    metadata = await _load_tool_metadata()
    tools = []

    for name in names:
        if name not in _FACTORIES:
            continue
        # Skip tools disabled in DB
        if name not in metadata:
            logger.debug("tool_skipped name=%s reason=inactive_in_db", name)
            continue

        tool = _FACTORIES[name]()

        # Override description and input_schema from DB if available
        meta = metadata[name]
        if meta.get("description"):
            tool.description = meta["description"]
        if meta.get("input_schema"):
            tool.input_schema = meta["input_schema"]

        tools.append(tool)

    return tools


# ── Synchronous fallback (used where async is not available) ──


def get_tools(names: list[str]) -> list[Tool]:
    """Return fresh Tool instances for the given names, silently skip unknown ones."""
    return [_FACTORIES[name]() for name in names if name in _FACTORIES]


def get_tool(name: str) -> Tool | None:
    factory = _FACTORIES.get(name)
    return factory() if factory else None
