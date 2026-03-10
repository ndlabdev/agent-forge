"""Utility for recording audit log entries."""

import logging

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog

logger = logging.getLogger(__name__)


async def record_audit(
    db: AsyncSession,
    user_id: str,
    action: str,
    request: Request | None = None,
    details: str | None = None,
) -> None:
    """Record a security event in the audit log.

    Args:
        db: Database session.
        user_id: The user performing the action.
        action: Event type (e.g. 'login', 'password_changed').
        request: Optional FastAPI request for IP and user-agent extraction.
        details: Optional extra context.
    """
    ip_address = None
    user_agent = None

    if request:
        ip_address = request.client.host if request.client else None
        user_agent = (request.headers.get("user-agent") or "")[:500] or None

    entry = AuditLog(
        user_id=user_id,
        action=action,
        ip_address=ip_address,
        user_agent=user_agent,
        details=details,
    )
    db.add(entry)
    await db.flush()
