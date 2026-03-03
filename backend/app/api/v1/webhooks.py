import hashlib
import hmac
import json
import logging
import secrets
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.config import get_settings
from app.core.database import get_db
from app.models.agent import Agent
from app.models.agent_webhook import AgentWebhook
from app.models.run import Run
from app.models.user import User
from app.schemas.responses import RunResponse, WebhookResponse
from app.schemas.run import RunOut
from app.schemas.webhook import WebhookOut, WebhookTriggerRequest, WebhookUpdate
from app.utils.crypto import decrypt_api_key, encrypt_api_key
from app.workers.tasks import run_agent_task

logger = logging.getLogger(__name__)
settings = get_settings()

# ── Management router (authenticated, under /agents) ──────────

management_router = APIRouter()


async def _get_owned_agent(agent_id: str, user_id: str, db: AsyncSession) -> Agent:
    result = await db.execute(
        select(Agent).where(
            and_(Agent.id == agent_id, Agent.user_id == user_id, Agent.is_active == True)  # noqa: E712
        )
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"},
        )
    return agent


def _webhook_out(webhook: AgentWebhook) -> dict:
    return {
        "id": webhook.id,
        "agent_id": webhook.agent_id,
        "trigger_token": webhook.trigger_token,
        "trigger_url": f"/api/v1/webhooks/{webhook.trigger_token}/trigger",
        "callback_url": webhook.callback_url,
        "callback_secret_hint": (
            f"...{decrypt_api_key(webhook.callback_secret)[-8:]}"
            if webhook.callback_secret
            else None
        ),
        "events": webhook.events,
        "is_active": webhook.is_active,
        "last_triggered_at": webhook.last_triggered_at,
        "last_callback_at": webhook.last_callback_at,
        "total_triggers": webhook.total_triggers,
        "created_at": webhook.created_at,
        "updated_at": webhook.updated_at,
    }


@management_router.get(
    "/{agent_id}/webhooks",
    summary="Get webhook config for an agent",
    response_model=WebhookResponse,
)
async def get_webhook(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentWebhook).where(
            and_(
                AgentWebhook.agent_id == agent_id,
                AgentWebhook.user_id == current_user.id,
            )
        )
    )
    webhook = result.scalar_one_or_none()

    if not webhook:
        webhook = AgentWebhook(
            agent_id=agent_id,
            user_id=current_user.id,
            trigger_token=secrets.token_urlsafe(32),
        )
        db.add(webhook)
        await db.commit()
        await db.refresh(webhook)

    return {"status": "success", "data": _webhook_out(webhook)}


@management_router.put(
    "/{agent_id}/webhooks",
    summary="Update webhook config for an agent",
    response_model=WebhookResponse,
)
async def update_webhook(
    agent_id: str,
    body: WebhookUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentWebhook).where(
            and_(
                AgentWebhook.agent_id == agent_id,
                AgentWebhook.user_id == current_user.id,
            )
        )
    )
    webhook = result.scalar_one_or_none()

    if not webhook:
        webhook = AgentWebhook(
            agent_id=agent_id,
            user_id=current_user.id,
            trigger_token=secrets.token_urlsafe(32),
        )
        db.add(webhook)

    updates = body.model_dump(exclude_unset=True)

    if "callback_url" in updates:
        webhook.callback_url = str(updates["callback_url"]) if updates["callback_url"] else None

    if "callback_secret" in updates:
        webhook.callback_secret = (
            encrypt_api_key(updates["callback_secret"]) if updates["callback_secret"] else None
        )

    if "events" in updates:
        webhook.events = updates["events"]

    if "is_active" in updates:
        webhook.is_active = updates["is_active"]

    await db.commit()
    await db.refresh(webhook)

    return {"status": "success", "data": _webhook_out(webhook)}


@management_router.post(
    "/{agent_id}/webhooks/regenerate",
    summary="Regenerate webhook trigger token",
    response_model=WebhookResponse,
)
async def regenerate_token(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentWebhook).where(
            and_(
                AgentWebhook.agent_id == agent_id,
                AgentWebhook.user_id == current_user.id,
            )
        )
    )
    webhook = result.scalar_one_or_none()
    if not webhook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WEBHOOK_NOT_FOUND", "message": "Webhook not found"},
        )

    webhook.trigger_token = secrets.token_urlsafe(32)
    await db.commit()
    await db.refresh(webhook)

    return {"status": "success", "data": _webhook_out(webhook)}


@management_router.post(
    "/{agent_id}/webhooks/test",
    summary="Send test callback to configured URL",
)
async def test_webhook(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentWebhook).where(
            and_(
                AgentWebhook.agent_id == agent_id,
                AgentWebhook.user_id == current_user.id,
            )
        )
    )
    webhook = result.scalar_one_or_none()

    if not webhook or not webhook.callback_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CALLBACK_URL", "message": "No callback URL configured"},
        )

    payload = {
        "event": "test",
        "agent_id": agent_id,
        "run_id": None,
        "task": "This is a test webhook delivery",
        "result": "Test successful",
        "duration_ms": 0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    headers = {"Content-Type": "application/json"}
    if webhook.callback_secret:
        secret = decrypt_api_key(webhook.callback_secret)
        signature = hmac.new(
            secret.encode(), json.dumps(payload, sort_keys=True).encode(), hashlib.sha256
        ).hexdigest()
        headers["X-Webhook-Signature"] = signature

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(webhook.callback_url, json=payload, headers=headers)
        return {
            "status": "success",
            "data": {"status_code": resp.status_code, "delivered": resp.status_code < 400},
        }
    except httpx.RequestError as exc:
        return {
            "status": "success",
            "data": {"status_code": None, "delivered": False, "error": str(exc)},
        }


# ── Trigger router (no auth — token-based, under /webhooks) ──

trigger_router = APIRouter()


@trigger_router.post(
    "/{token}/trigger",
    status_code=status.HTTP_201_CREATED,
    summary="Trigger an agent run via webhook token",
    response_model=RunResponse,
)
async def trigger_run(
    token: str,
    body: WebhookTriggerRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(AgentWebhook).where(
            and_(AgentWebhook.trigger_token == token, AgentWebhook.is_active == True)  # noqa: E712
        )
    )
    webhook = result.scalar_one_or_none()
    if not webhook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WEBHOOK_NOT_FOUND", "message": "Invalid webhook token"},
        )

    # Verify agent still exists and is active
    agent_result = await db.execute(
        select(Agent).where(and_(Agent.id == webhook.agent_id, Agent.is_active == True))  # noqa: E712
    )
    agent = agent_result.scalar_one_or_none()
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found or inactive"},
        )

    run = Run(
        agent_id=webhook.agent_id,
        user_id=webhook.user_id,
        task=body.task,
        status="pending",
    )
    db.add(run)

    webhook.last_triggered_at = datetime.now(timezone.utc)
    webhook.total_triggers += 1

    await db.commit()
    await db.refresh(run)

    run_agent_task.delay(run.id)

    data = RunOut.model_validate(run).model_dump()
    data["agent_name"] = agent.name
    return {"status": "success", "data": data}
