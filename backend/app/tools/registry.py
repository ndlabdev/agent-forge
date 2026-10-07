import asyncio
import logging
import time

from app.tools.artifacts import CreateArtifactTool, UpdateArtifactTool
from app.tools.base import Tool
from app.tools.browser import BrowserTool
from app.tools.calculator import CalculatorTool
from app.tools.code_execute import CodeExecuteTool
from app.tools.database_query import DatabaseQueryTool
from app.tools.email_send import EmailSendTool
from app.tools.file_create import FileCreateTool
from app.tools.github_tool import GitHubTool
from app.tools.google_sheets import GoogleSheetsTool
from app.tools.http_request import HttpRequestTool
from app.tools.deep_research import DeepResearchTool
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
    "deep_research": DeepResearchTool,
    "create_artifact": CreateArtifactTool,
    "update_artifact": UpdateArtifactTool,
    "browser": BrowserTool,
}

ALL_TOOL_NAMES: list[str] = list(_FACTORIES.keys())

# ── In-memory cache for DB tool metadata ─────────────────────

_CACHE_TTL = 60  # seconds
_cache: dict[str, dict] = {}  # name -> {description, input_schema}
_cache_ts: float = 0.0
_cache_lock = asyncio.Lock()


def _clear_tool_cache_local() -> None:
    """Drop in-memory cache only — no pubsub. Called by invalidation listener."""
    global _cache, _cache_ts
    _cache = {}
    _cache_ts = 0.0


async def invalidate_tool_cache() -> None:
    """Clear local cache AND notify other workers via Redis pubsub.

    See PRODUCTION_AUDIT CRIT-REL-3.
    """
    from app.core.cache_invalidation import publish_invalidation
    _clear_tool_cache_local()
    await publish_invalidation("tools")


def _register_handler() -> None:
    from app.core.cache_invalidation import register_cache_handler
    register_cache_handler("tools", _clear_tool_cache_local)


_register_handler()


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


async def get_active_tool_names(user_id: str | None = None) -> set[str]:
    """Return names of all active tools from DB, optionally including user's custom/MCP tools."""
    metadata = await _load_tool_metadata()
    names = {name for name in _FACTORIES if name in metadata}

    if user_id:
        active_org_id = await _get_user_org_id(user_id)
        custom_names, mcp_names = await asyncio.gather(
            _get_custom_tool_names(user_id, active_org_id),
            _get_mcp_tool_names(user_id, active_org_id),
        )
        names.update(custom_names)
        names.update(mcp_names)

    return names


async def _get_user_org_id(user_id: str) -> str | None:
    """Fetch user's active_org_id from DB."""
    from app.core.database import AsyncSessionFactory
    from app.models.user import User
    from sqlalchemy import select

    async with AsyncSessionFactory() as session:
        result = await session.execute(
            select(User.active_org_id).where(User.id == user_id)
        )
        return result.scalar_one_or_none()


async def _get_custom_tool_names(user_id: str, active_org_id: str | None = None) -> set[str]:
    """Return names of active custom tools for a user (personal + org)."""
    try:
        from app.core.database import AsyncSessionFactory
        from app.models.custom_tool import CustomTool as CustomToolModel
        from app.utils.query_helpers import custom_tool_visibility_filter
        from sqlalchemy import select

        if active_org_id is None:
            active_org_id = await _get_user_org_id(user_id)
        tool_filter = custom_tool_visibility_filter(
            CustomToolModel, user_id=user_id, org_id=active_org_id,
        )

        async with AsyncSessionFactory() as session:
            result = await session.execute(
                select(CustomToolModel.name).where(tool_filter)
            )
            return {row[0] for row in result.all()}
    except Exception:
        logger.warning("Failed to load custom tool names for user=%s", user_id, exc_info=True)
        return set()


async def _load_custom_tools(user_id: str, names: list[str], active_org_id: str | None = None) -> list[Tool]:
    """Load custom tool executors from DB for the given names."""
    if not names:
        return []

    try:
        from app.core.database import AsyncSessionFactory
        from app.models.custom_tool import CustomTool as CustomToolModel
        from app.tools.custom_tool_executor import CustomToolExecutor
        from app.utils.query_helpers import custom_tool_visibility_filter
        from sqlalchemy import select

        if active_org_id is None:
            active_org_id = await _get_user_org_id(user_id)
        tool_filter = custom_tool_visibility_filter(
            CustomToolModel, user_id=user_id, org_id=active_org_id,
        )

        async with AsyncSessionFactory() as session:
            result = await session.execute(
                select(CustomToolModel).where(
                    CustomToolModel.name.in_(names),
                    tool_filter,
                )
            )
            rows = result.scalars().all()

        return [CustomToolExecutor.from_model(row) for row in rows]
    except Exception:
        logger.warning("Failed to load custom tools for user=%s", user_id, exc_info=True)
        return []


async def _get_mcp_tool_names(user_id: str, active_org_id: str | None = None) -> set[str]:
    """Return names of enabled MCP tools for a user (personal + org servers).

    MCP tool names are formatted as: mcp_{server_name}_{tool_name}
    """
    try:
        from app.core.database import AsyncSessionFactory
        from app.models.mcp_server import McpServer, McpServerTool
        from sqlalchemy import and_, or_, select

        if active_org_id is None:
            active_org_id = await _get_user_org_id(user_id)
        conditions = [and_(McpServer.user_id == user_id, McpServer.is_active.is_(True))]
        if active_org_id:
            conditions.append(and_(McpServer.org_id == active_org_id, McpServer.is_active.is_(True)))

        async with AsyncSessionFactory() as session:
            result = await session.execute(
                select(McpServer.name, McpServerTool.name)
                .join(McpServerTool, McpServerTool.server_id == McpServer.id)
                .where(or_(*conditions), McpServerTool.is_enabled.is_(True))
                .limit(200)
            )
            return {f"mcp_{row[0]}_{row[1]}" for row in result.all()}
    except Exception:
        logger.warning("Failed to load MCP tool names for user=%s", user_id, exc_info=True)
        return set()


async def _load_mcp_tools(user_id: str, names: list[str], active_org_id: str | None = None) -> list[Tool]:
    """Load MCP tool executors from DB for the given tool names."""
    if not names:
        return []

    try:
        import json as _json
        from app.core.database import AsyncSessionFactory
        from app.models.mcp_server import McpServer, McpServerTool
        from app.tools.mcp_tool_executor import McpToolExecutor
        from app.utils.crypto import decrypt_api_key
        from sqlalchemy import and_, or_, select

        if active_org_id is None:
            active_org_id = await _get_user_org_id(user_id)
        conditions = [and_(McpServer.user_id == user_id, McpServer.is_active.is_(True))]
        if active_org_id:
            conditions.append(and_(McpServer.org_id == active_org_id, McpServer.is_active.is_(True)))

        async with AsyncSessionFactory() as session:
            result = await session.execute(
                select(McpServer, McpServerTool)
                .join(McpServerTool, McpServerTool.server_id == McpServer.id)
                .where(or_(*conditions), McpServerTool.is_enabled.is_(True))
                .limit(200)
            )
            rows = result.all()

        tools: list[Tool] = []
        requested = set(names)
        decrypted_by_server: dict[str, str] = {}  # one PBKDF2 per server, not per tool

        for server, tool_row in rows:
            tool_name = f"mcp_{server.name}_{tool_row.name}"
            if tool_name not in requested:
                continue

            # Build auth headers
            auth_headers = dict(server.headers or {})
            if server.auth_config_encrypted and server.auth_type and server.auth_type != "none":
                try:
                    # decrypt_api_key uses PBKDF2 key derivation — CPU-bound
                    decrypted = decrypted_by_server.get(server.id)
                    if decrypted is None:
                        decrypted = await asyncio.to_thread(decrypt_api_key, server.auth_config_encrypted)
                        decrypted_by_server[server.id] = decrypted
                    auth_config = _json.loads(decrypted)
                    if server.auth_type == "bearer":
                        token = auth_config.get("token", "")
                        if token:
                            auth_headers["Authorization"] = f"Bearer {token}"
                    elif server.auth_type == "api_key":
                        header_name = auth_config.get("header_name", "X-API-Key")
                        key_value = auth_config.get("key", "")
                        if key_value:
                            auth_headers[header_name] = key_value
                except Exception:
                    logger.warning("Failed to decrypt auth_config for mcp_server=%s", server.id, exc_info=True)

            tools.append(McpToolExecutor.from_db(server, tool_row, auth_headers))

        return tools
    except Exception:
        logger.warning("Failed to load MCP tools for user=%s", user_id, exc_info=True)
        return []


async def get_tools_async(names: list[str], user_id: str | None = None) -> list[Tool]:
    """Return fresh Tool instances with DB metadata overrides for active tools.

    If user_id is provided, also loads custom tools and MCP tools for names
    not found in built-in factories.
    """
    metadata = await _load_tool_metadata()
    tools = []
    custom_names = []
    mcp_names = []

    for name in names:
        if name in _FACTORIES:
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
        elif name.startswith("mcp_"):
            mcp_names.append(name)
        else:
            # Not a built-in tool — could be a custom tool
            custom_names.append(name)

    # Load custom + MCP tools concurrently if user_id provided
    if user_id and (custom_names or mcp_names):
        active_org_id = await _get_user_org_id(user_id)
        load_tasks = []
        if custom_names:
            load_tasks.append(_load_custom_tools(user_id, custom_names, active_org_id))
        if mcp_names:
            load_tasks.append(_load_mcp_tools(user_id, mcp_names, active_org_id))
        results = await asyncio.gather(*load_tasks)
        for result in results:
            tools.extend(result)

    return tools


# ── Synchronous fallback (used where async is not available) ──


def get_tools(names: list[str]) -> list[Tool]:
    """Return fresh Tool instances for the given names, silently skip unknown ones."""
    return [_FACTORIES[name]() for name in names if name in _FACTORIES]


def get_tool(name: str) -> Tool | None:
    factory = _FACTORIES.get(name)
    return factory() if factory else None
