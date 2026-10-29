import json
import time
from typing import Any
from urllib.parse import quote

import httpx
import jwt

from app.tools.base import Tool


def _seg(value: str) -> str:
    """URL-encode a path segment (strict — no slashes pass through)."""
    return quote(str(value or ""), safe="")

_MAX_ROWS = 500
_MAX_WRITE_ROWS = 100
_REQUEST_TIMEOUT = 20
_MAX_OPERATIONS_PER_RUN = 10


DEFAULT_SECRET = "GOOGLE_SERVICE_ACCOUNT_KEY"


class GoogleSheetsTool(Tool):
    name = "google_sheets"
    description = (
        "Read from or write to a Google Spreadsheet, with the service-account key saved as the secret "
        "GOOGLE_SERVICE_ACCOUNT_KEY (or the secret named in key_secret). Never ask for or write the key."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["read", "write"],
            },
            "spreadsheet_id": {
                "type": "string",
            },
            "range": {
                "type": "string",
                "description": "A1 notation",
            },
            "key_secret": {
                "type": "string",
                "maxLength": 100,
                "description": "Name of the saved secret holding the service-account JSON key "
                               "(default GOOGLE_SERVICE_ACCOUNT_KEY)",
            },
            "values": {
                "type": "array",
                "description": "2D array for write",
                "items": {"type": "array", "items": {}},
            },
        },
        "required": ["operation", "spreadsheet_id", "range"],
    }

    def __init__(self) -> None:
        super().__init__()
        self._op_count = 0

    async def _run(
        self,
        operation: str,
        spreadsheet_id: str,
        range: str,
        values: list[list] | None = None,
        key_secret: str | None = None,
        service_account_key: str | None = None,
        **kwargs: Any,
    ) -> str:
        self._op_count += 1
        if self._op_count > _MAX_OPERATIONS_PER_RUN:
            return f"Error: operation limit reached ({_MAX_OPERATIONS_PER_RUN} per run)"

        if operation not in ("read", "write"):
            return "Error: operation must be 'read' or 'write'"

        # The saved key; a key in the call is honoured for agents made before.
        if not service_account_key:
            name = (key_secret or DEFAULT_SECRET).strip()
            service_account_key = await self._saved_secret(name)
            if not service_account_key:
                return (f"Error: no service-account key saved as the secret {name}. Ask the user to add it in "
                        "Settings → Secrets under that name — don't ask for the key itself.")
        try:
            key_data = json.loads(service_account_key)
        except (json.JSONDecodeError, TypeError):
            return "Error: invalid service account key JSON"

        if "client_email" not in key_data or "private_key" not in key_data:
            return "Error: service account key must contain 'client_email' and 'private_key'"

        base_url = f"https://sheets.googleapis.com/v4/spreadsheets/{_seg(spreadsheet_id)}"

        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT) as client:
            try:
                token = await _get_access_token(key_data, client)
            except Exception as exc:
                return f"Error authenticating with Google: {exc!s}"[:500]

            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }

            if operation == "read":
                return await _read_sheet(base_url, range, headers, client)

            if not values:
                return "Error: 'values' is required for write operation"

            if len(values) > _MAX_WRITE_ROWS:
                return f"Error: too many rows ({len(values)}). Maximum is {_MAX_WRITE_ROWS} per write."

            return await _write_sheet(base_url, range, values, headers, client)


async def _get_access_token(key_data: dict, client: httpx.AsyncClient) -> str:
    """Get OAuth2 access token from service account credentials."""
    now = int(time.time())
    payload = {
        "iss": key_data["client_email"],
        "scope": "https://www.googleapis.com/auth/spreadsheets",
        "aud": "https://oauth2.googleapis.com/token",
        "iat": now,
        "exp": now + 3600,
    }

    signed_jwt = jwt.encode(payload, key_data["private_key"], algorithm="RS256")

    resp = await client.post(
        "https://oauth2.googleapis.com/token",
        data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": signed_jwt,
        },
    )

    if resp.status_code != 200:
        raise ValueError(f"Token request failed: {resp.text[:200]}")

    return resp.json()["access_token"]


async def _read_sheet(base_url: str, range: str, headers: dict, client: httpx.AsyncClient) -> str:
    """Read values from a Google Sheet."""
    resp = await client.get(f"{base_url}/values/{_seg(range)}", headers=headers)

    if resp.status_code != 200:
        return f"Error reading sheet: HTTP {resp.status_code} — {resp.text[:200]}"

    data = resp.json()
    values = data.get("values", [])

    if not values:
        return f"Range '{range}' returned 0 rows."

    # Truncate if needed
    truncated = len(values) > _MAX_ROWS
    values = values[:_MAX_ROWS]

    lines = [
        f"Range: {range}",
        f"Rows: {len(values)}{' (truncated)' if truncated else ''}",
        "",
    ]

    # Format as table — first row as header
    if len(values) > 1:
        header = values[0]
        lines.append(" | ".join(str(h) for h in header))
        lines.append("-" * (len(lines[-1])))
        for row in values[1:]:
            lines.append(" | ".join(str(v) for v in row))
    else:
        for row in values:
            lines.append(" | ".join(str(v) for v in row))

    return "\n".join(lines)


async def _write_sheet(
    base_url: str, range: str, values: list[list], headers: dict, client: httpx.AsyncClient
) -> str:
    """Write values to a Google Sheet."""
    resp = await client.put(
        f"{base_url}/values/{_seg(range)}",
        headers=headers,
        params={"valueInputOption": "USER_ENTERED"},
        json={"values": values},
    )

    if resp.status_code != 200:
        return f"Error writing to sheet: HTTP {resp.status_code} — {resp.text[:200]}"

    data = resp.json()
    return (
        f"Successfully wrote to {data.get('updatedRange', range)}. "
        f"Updated {data.get('updatedRows', 0)} rows, "
        f"{data.get('updatedColumns', 0)} columns, "
        f"{data.get('updatedCells', 0)} cells."
    )
