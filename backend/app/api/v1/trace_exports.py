"""Trace destinations: where a user's run traces are sent (OTLP/HTTP).

Header values (API keys of Langfuse, Honeycomb…) are encrypted at rest and
write-only: the API only ever returns their names.
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit
from app.models.trace_export import TraceExport
from app.models.user import User
from app.schemas.trace_export import TraceExportCreate, TraceExportOut, TraceExportUpdate
from app.utils.crypto import encrypt_api_key

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_DESTINATIONS = 3


def _out(row: TraceExport) -> dict:
    return TraceExportOut.model_validate(row).model_dump()


async def _get_or_404(export_id: str, user: User, db: AsyncSession) -> TraceExport:
    row = (await db.execute(
        select(TraceExport).where(TraceExport.id == export_id, TraceExport.user_id == user.id)
    )).scalar_one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "TRACE_EXPORT_NOT_FOUND", "message": "Destination not found"})
    return row


def _set_headers(row: TraceExport, headers: dict[str, str]) -> None:
    row.headers_encrypted = encrypt_api_key(json.dumps(headers)) if headers else None
    row.header_names = sorted(headers)


@router.get("", summary="List trace destinations")
async def list_exports(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = (await db.execute(
        select(TraceExport).where(TraceExport.user_id == current_user.id).order_by(TraceExport.created_at)
    )).scalars().all()
    return {"status": "success", "data": [_out(r) for r in rows]}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Add a trace destination")
async def create_export(
    body: TraceExportCreate, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:trace_export:{current_user.id}", limit=20, window_seconds=3600)
    count = (await db.execute(
        select(func.count()).select_from(TraceExport).where(TraceExport.user_id == current_user.id)
    )).scalar_one()
    if count >= MAX_DESTINATIONS:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"code": "TRACE_EXPORT_LIMIT", "message": f"You can add up to {MAX_DESTINATIONS} destinations"})
    row = TraceExport(user_id=current_user.id, name=body.name.strip(), endpoint=body.endpoint,
                      include_content=body.include_content, enabled=body.enabled)
    _set_headers(row, body.headers or {})
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {"status": "success", "data": _out(row)}


@router.put("/{export_id}", summary="Update a trace destination")
async def update_export(
    export_id: str, body: TraceExportUpdate,
    current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict:
    row = await _get_or_404(export_id, current_user, db)
    data = body.model_dump(exclude_unset=True)
    if "headers" in data:
        _set_headers(row, data.pop("headers") or {})
    elif "endpoint" in data and data["endpoint"] != row.endpoint and row.headers_encrypted:
        # Credentials were given for the old endpoint: don't send them to a new host unasked.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {
            "code": "HEADERS_REQUIRED",
            "message": "Re-enter the headers when changing the endpoint (they're never sent to a new address unasked)",
        })
    for key, value in data.items():
        setattr(row, key, value.strip() if key == "name" else value)
    await db.commit()
    await db.refresh(row)
    return {"status": "success", "data": _out(row)}


@router.delete("/{export_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a trace destination")
async def delete_export(
    export_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> None:
    row = await _get_or_404(export_id, current_user, db)
    await db.delete(row)
    await db.commit()


@router.post("/{export_id}/test", summary="Send a test trace to a destination")
async def test_export(
    export_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict:
    from app.workers.trace_export import deliver
    await check_rate_limit(f"rl:trace_test:{current_user.id}", limit=10, window_seconds=600)
    row = await _get_or_404(export_id, current_user, db)
    now = datetime.now(timezone.utc)
    run_id = str(uuid.uuid4())
    fake_run = SimpleNamespace(
        id=run_id, root_run_id=None, parent_run_id=None, agent_id="test-agent", task="AgentForge test trace",
        result="If you can see this trace, the destination works.", status="success", error_message=None,
        steps=[{"step": 1, "model": "test-model", "stop_reason": "end_turn", "input_tokens": 12, "output_tokens": 9,
                "latency_ms": 250, "started_at": now.timestamp() * 1000 - 300, "cost": 0, "output": "OK",
                "tool_calls": []}],
        started_at=now, created_at=now, completed_at=now, duration_ms=300, model_used="test-model",
        total_cost=0, credits_used=0, mode="standard", origin=None, output=None, guardrail_events=None,
    )
    ok, message = await deliver(db, row, fake_run, SimpleNamespace(id="test-agent", name="Test agent"), provider=None)
    await db.commit()
    return {"status": "success", "data": {"ok": ok, "message": message, "trace_id": run_id.replace("-", "")}}
