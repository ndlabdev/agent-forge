import json
import time
from typing import Any

import httpx
import jwt

from app.tools.base import Tool

_MAX_ROWS = 500
_MAX_WRITE_ROWS = 100
_REQUEST_TIMEOUT = 20
_MAX_OPERATIONS_PER_RUN = 10


class GoogleSheetsTool(Tool):
    name = "google_sheets"
    description = (
        "Read from or write to a Google Spreadsheet. "
        "Requires a Google service account JSON key (as a string) and the spreadsheet ID. "
        "Supports read and write operations. "
        f"Read returns up to {_MAX_ROWS} rows. Write limited to {_MAX_WRITE_ROWS} rows per call. "
        f"Max {_MAX_OPERATIONS_PER_RUN} operations per run."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["read", "write"],
                "description": "Operation to perform: read or write",
            },
            "spreadsheet_id": {
                "type": "string",
                "description": "Google Spreadsheet ID (from the URL)",
            },
            "range": {
                "type": "string",
                "description": "Cell range in A1 notation (e.g. 'Sheet1!A1:D10', 'Sheet1!A:D')",
            },
            "service_account_key": {
                "type": "string",
                "description": "Google service account JSON key as a string",
            },
            "values": {
                "type": "array",
                "description": "For write: 2D array of values to write (e.g. [['Name', 'Age'], ['Alice', 30]])",
                "items": {"type": "array", "items": {}},
            },
        },
        "required": ["operation", "spreadsheet_id", "range", "service_account_key"],
    }

    def __init__(self) -> None:
        super().__init__()
        self._op_count = 0
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Reuse a single httpx client across operations."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=_REQUEST_TIMEOUT)
        return self._client

    async def _run(
        self,
        operation: str,
        spreadsheet_id: str,
        range: str,
        service_account_key: str,
        values: list[list] | None = None,
        **kwargs: Any,
    ) -> str:
        self._op_count += 1
        if self._op_count > _MAX_OPERATIONS_PER_RUN:
            return f"Error: operation limit reached ({_MAX_OPERATIONS_PER_RUN} per run)"

        if operation not in ("read", "write"):
            return "Error: operation must be 'read' or 'write'"

        # Parse service account key
        try:
            key_data = json.loads(service_account_key)
        except (json.JSONDecodeError, TypeError):
            return "Error: invalid service account key JSON"

        # Validate required fields
        if "client_email" not in key_data or "private_key" not in key_data:
            return "Error: service account key must contain 'client_email' and 'private_key'"

        # Get access token from service account
        try:
            client = await self._get_client()
            token = await _get_access_token(key_data, client)
        except Exception as exc:
            return f"Error authenticating with Google: {exc!s}"[:500]

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        base_url = f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}"

        if operation == "read":
            return await _read_sheet(base_url, range, headers, client)

        # Write operation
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
    resp = await client.get(f"{base_url}/values/{range}", headers=headers)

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
        f"{base_url}/values/{range}",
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
