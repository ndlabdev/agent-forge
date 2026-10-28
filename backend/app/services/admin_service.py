"""Service layer for admin operations."""

import json
import logging

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_audit_log import AdminAuditLog

logger = logging.getLogger(__name__)


async def record_admin_action(
    db: AsyncSession,
    admin_id: str,
    action: str,
    target_type: str,
    target_id: str,
    request: Request | None = None,
    changes: dict | None = None,
) -> None:
    """Record an action performed by an admin for audit trail.

    Args:
        db: Database session.
        admin_id: The admin user performing the action.
        action: Action type (e.g. 'update_user', 'adjust_credits').
        target_type: Entity type (e.g. 'user', 'agent', 'org').
        target_id: ID of the target entity.
        request: Optional FastAPI request for IP extraction.
        changes: Optional dict of changes made (before/after).
    """
    ip_address = None
    if request:
        from app.core.rate_limit import client_ip
        ip_address = client_ip(request)

    entry = AdminAuditLog(
        admin_id=admin_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        changes=json.dumps(changes) if changes else None,
        ip_address=ip_address,
    )
    db.add(entry)
    await db.commit()
    logger.info(
        "admin_action admin=%s action=%s target=%s/%s",
        admin_id, action, target_type, target_id,
    )
