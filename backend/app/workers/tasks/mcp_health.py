"""Checking the MCP servers people connected still answer.
"""
import logging

from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra

logger = logging.getLogger(__name__)


@celery_app.task(name="check_mcp_servers", soft_time_limit=1800, time_limit=1900)
def check_mcp_servers_task() -> None:
    """The MCP servers agents use, checked every few hours: their tools, and
    whether they work — their managers hear when one breaks (tools/mcp/health)."""
    run_async(_check_mcp_servers())


async def _check_mcp_servers() -> None:
    from app.tools.mcp import health
    redis_conn = await infra._get_redis()
    if not await redis_conn.set("lock:check_mcp_servers", "1", nx=True, ex=1900):
        return
    try:
        checked = await health.check_due()
    finally:
        await redis_conn.delete("lock:check_mcp_servers")
    if checked:
        logger.info("check_mcp_servers checked=%d", checked)
