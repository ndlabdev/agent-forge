"""Agent webhooks: sending a callback, and whose webhook a run belongs to.

A webhook belongs to (agent, person). A run's callback goes to the webhook of
the person who ran it — on an organization's agent, each member gets their own
runs only.

Every request goes to the IP that passed the SSRF check (no DNS rebinding in
between), with SNI and certificate verification on the real hostname
(`tools/_ssrf.resolve_pinned`), and never follows a redirect.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_webhook import AgentWebhook
from app.models.run import Run

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10
RESPONSE_CHARS = 500


@dataclass(frozen=True)
class Sent:
    """What became of one POST."""
    status_code: int | None
    ok: bool
    error: str | None
    duration_ms: int
    response_text: str | None = None


def encode(payload: dict[str, Any]) -> bytes:
    """The exact bytes that are signed and sent (stable key order, UTF-8)."""
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def signature(secret: str, body: bytes) -> str:
    """X-Webhook-Signature: HMAC-SHA256 of the exact body sent, hex."""
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


async def post(url: str, body: bytes, headers: dict[str, str]) -> Sent:
    """POST *body* to *url*, pinned to its checked IP. Never raises."""
    from app.tools._ssrf import resolve_pinned, safe_async_client
    started = time.monotonic()
    try:
        pinned_url, host, extensions = await resolve_pinned(url)
    except ValueError:
        return Sent(None, False, "The URL is blocked by the security policy", 0)
    try:
        async with safe_async_client(timeout=TIMEOUT_SECONDS) as client:
            resp = await client.post(pinned_url, content=body, extensions=extensions,
                                     headers={"Content-Type": "application/json", **headers, "Host": host})
    except httpx.TimeoutException:
        return Sent(None, False, "Timed out", int((time.monotonic() - started) * 1000))
    except httpx.HTTPError as exc:
        return Sent(None, False, f"Connection failed: {type(exc).__name__}", int((time.monotonic() - started) * 1000))
    return Sent(resp.status_code, 200 <= resp.status_code < 300, None if resp.status_code < 400 else f"HTTP {resp.status_code}",
                int((time.monotonic() - started) * 1000), (resp.text or "")[:RESPONSE_CHARS] or None)


async def webhook_for_run(db: AsyncSession, run: Run) -> AgentWebhook | None:
    """The active webhook with a callback that a run's end goes to: its agent's,
    of the person who ran it."""
    return (await db.execute(select(AgentWebhook).where(
        AgentWebhook.agent_id == run.agent_id, AgentWebhook.user_id == run.user_id,
        AgentWebhook.is_active.is_(True), AgentWebhook.callback_url.is_not(None),
    ))).scalar_one_or_none()


async def disable_for_org_exit(db: AsyncSession, org_id: str, user_id: str) -> int:
    """Someone left an organization: their webhooks on its agents stop (the
    trigger URL no longer starts runs, no callbacks). The caller commits."""
    off = (await db.execute(
        update(AgentWebhook).where(
            AgentWebhook.user_id == user_id, AgentWebhook.is_active.is_(True),
            AgentWebhook.agent_id.in_(select(Agent.id).where(Agent.org_id == org_id)),
        ).values(is_active=False).returning(AgentWebhook.id))).scalars().all()
    if off:
        logger.info("webhooks_disabled_org_exit org=%s user=%s count=%d", org_id, user_id, len(off))
    return len(off)
