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
