"""The headers an MCP server gets — one place for every caller (test,
discovery, a run), so an auth type can't work in one and not another.

A server's own headers are stored encrypted, like its auth settings: they
often carry a key. They are decrypted only here, on the way out; the API
shows their names, never their values. docs/MCP_SERVERS_PLAN.md §7.4.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import Any

from app.utils.crypto import decrypt_api_key, encrypt_api_key

logger = logging.getLogger(__name__)

# Headers a server can't be given by its own settings: they belong to the
# protocol or the connection, and changing them would break or spoof requests.
RESERVED = frozenset({
    "host", "content-length", "content-type", "accept", "connection", "transfer-encoding",
    "mcp-protocol-version", "mcp-session-id", "mcp-method", "mcp-name", "last-event-id",
})


def is_reserved(name: str) -> bool:
    low = name.strip().lower()
    return low in RESERVED or low.startswith("mcp-param-")


def encrypt_headers(headers: dict[str, str]) -> str | None:
    return encrypt_api_key(json.dumps(headers)) if headers else None


def _decrypt(blob: str | None) -> dict[str, Any]:
    return json.loads(decrypt_api_key(blob)) if blob else {}


def _auth(auth_type: str | None, config: dict[str, Any]) -> dict[str, str]:
    if auth_type == "bearer" and config.get("token"):
        return {"Authorization": f"Bearer {config['token']}"}
    if auth_type == "api_key" and config.get("key"):
        return {config.get("header_name") or "X-API-Key": config["key"]}
    if auth_type == "basic" and (config.get("username") or config.get("password")):
        raw = f"{config.get('username', '')}:{config.get('password', '')}".encode()
        return {"Authorization": f"Basic {base64.b64encode(raw).decode()}"}
    return {}


def build(server: Any) -> dict[str, str]:
    """The server's own headers, then its auth (auth wins on a clash).
    Blocking (key derivation): call through ``build_async`` in async code."""
    headers: dict[str, str] = {}
    try:
        headers.update({k: v for k, v in _decrypt(server.headers_encrypted).items() if not is_reserved(k)})
    except Exception:
        logger.warning("mcp_headers_decrypt_failed server=%s", server.id, exc_info=True)
    if server.auth_type and server.auth_type != "none" and server.auth_config_encrypted:
        try:
            headers.update(_auth(server.auth_type, _decrypt(server.auth_config_encrypted)))
        except Exception:
            logger.warning("mcp_auth_decrypt_failed server=%s", server.id, exc_info=True)
    return headers


async def build_async(server: Any) -> dict[str, str]:
    return await asyncio.to_thread(build, server)


def header_names(server: Any) -> list[str]:
    """The names of the server's own headers (what the API may show)."""
    try:
        return sorted(_decrypt(server.headers_encrypted))
    except Exception:
        return []
