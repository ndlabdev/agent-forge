import base64
from datetime import datetime

from fastapi import HTTPException, status


def encode_cursor(created_at: datetime, record_id: str) -> str:
    raw = f"{created_at.isoformat()}|{record_id}"
    return base64.b64encode(raw.encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        raw = base64.b64decode(cursor.encode()).decode()
        ts_str, record_id = raw.split("|", 1)
        return datetime.fromisoformat(ts_str), record_id
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_CURSOR", "message": "Invalid pagination cursor"},
        )


# Hard cap on offset-based pagination — prevents `page=10000&limit=100` from
# scanning a million rows on admin tables. Callers that need deeper reach
# should switch to keyset cursor pagination. See PRODUCTION_AUDIT DB-6.
ADMIN_MAX_OFFSET = 100_000


def enforce_offset_cap(page: int, limit: int) -> None:
    """Raise 400 if (page-1)*limit exceeds the hard cap."""
    if (page - 1) * limit > ADMIN_MAX_OFFSET:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "PAGE_TOO_DEEP",
                "message": (
                    f"Offset pagination capped at {ADMIN_MAX_OFFSET} rows. "
                    "Narrow your filters or use cursor pagination."
                ),
            },
        )
