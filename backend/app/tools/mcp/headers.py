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


def compose(own: dict[str, str], auth_type: str | None, auth_config: dict[str, Any] | None) -> dict[str, str]:
    """A server's own headers, then its auth (auth wins on a clash) — from
    plain values: a server being checked before it is saved."""
    headers = {k: v for k, v in own.items() if not is_reserved(k)}
    if auth_type and auth_type != "none" and auth_config:
        headers.update(_auth(auth_type, auth_config))
    return headers


def build(server: Any) -> dict[str, str]:
    """``compose`` for a saved server, its secrets decrypted.
    Blocking (key derivation): call through ``build_async`` in async code."""
    own: dict[str, str] = {}
    config: dict[str, Any] | None = None
    try:
        own = _decrypt(server.headers_encrypted)
    except Exception:
        logger.warning("mcp_headers_decrypt_failed server=%s", server.id, exc_info=True)
    if server.auth_type and server.auth_type != "none" and server.auth_config_encrypted:
        try:
            config = _decrypt(server.auth_config_encrypted)
        except Exception:
            logger.warning("mcp_auth_decrypt_failed server=%s", server.id, exc_info=True)
    return compose(own, server.auth_type, config)


async def build_async(server: Any) -> dict[str, str]:
    return await asyncio.to_thread(build, server)


def own(server: Any) -> dict[str, str]:
    """The server's own headers, decrypted (blocking: key derivation)."""
    return _decrypt(server.headers_encrypted)


def header_names(server: Any) -> list[str]:
    """The names of the server's own headers (what the API may show)."""
    try:
        return sorted(_decrypt(server.headers_encrypted))
    except Exception:
        return []
