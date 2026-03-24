"""Shared pagination, sorting, and counting utilities for admin list endpoints."""

import math
from typing import Any, Sequence

from sqlalchemy import Select, asc, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.admin import SortOrder


async def paginated_list(
    db: AsyncSession,
    *,
    data_query: Select,
    count_base: Select,
    filters: list,
    sort_column: Any,
    sort_order: SortOrder,
    tiebreaker: Any,
    page: int,
    limit: int,
) -> tuple[Sequence[Any], int]:
    """Execute a paginated admin list query.

    Returns (rows, total).
    """
    # Apply filters
    if filters:
        data_query = data_query.where(*filters)
        count_base = count_base.where(*filters)

    # Count
    count_query = select(func.count()).select_from(count_base.subquery())
    total = await db.scalar(count_query) or 0

    # Sort
    order_fn = asc if sort_order == SortOrder.ASC else desc
    data_query = data_query.order_by(
        order_fn(sort_column).nullslast(),
        tiebreaker.desc(),
    )

    # Paginate
    offset = (page - 1) * limit
    data_query = data_query.offset(offset).limit(limit)

    result = await db.execute(data_query)
    return result.all(), total


def paginated_response(
    data: list,
    *,
    page: int,
    limit: int,
    total: int,
) -> dict:
    """Wrap list data in the standard admin paginated response envelope."""
    total_pages = math.ceil(total / limit) if total > 0 else 1
    return {
        "status": "success",
        "data": data,
        "meta": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
    }
