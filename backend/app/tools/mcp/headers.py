"""The headers an MCP server gets — one place for every caller (test,
discovery, a run), so an auth type can't work in one and not another.

A server's own headers are stored encrypted, like its auth settings: they
often carry a key. They are decrypted only here, on the way out; the API
shows their names, never their values. A value (or a token, key, password)
may instead name a secret, ``{{LINEAR_TOKEN}}``: it is taken from Secrets of
the server's own scope at each use, and a missing or turned-off secret stops
the call (nothing is sent with a blank credential). OAuth servers get their
token from tools/mcp/oauth.py. docs/MCP_SERVERS_PLAN.md §7.4.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
from typing import Any

from app.utils.crypto import decrypt_api_key, encrypt_api_key

logger = logging.getLogger(__name__)

# Headers a server can't be given by its own settings: they belong to the
# protocol or the connection, and changing them would break or spoof requests.
RESERVED = frozenset({
    "host", "content-length", "content-type", "accept", "connection", "transfer-encoding",
    "mcp-protocol-version", "mcp-session-id", "mcp-method", "mcp-name", "last-event-id",
})


# A secret named in a value: {{NAME}} (as custom tools do).
SECRET_REF = re.compile(r"\{\{(\w{1,100})\}\}")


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


def _stored(server: Any) -> tuple[dict[str, str], dict[str, Any] | None]:
    """A saved server's own headers and auth settings, decrypted (blocking:
    key derivation). Unreadable ones are left out, and logged."""
    own: dict[str, str] = {}
    config: dict[str, Any] | None = None
    try:
        own = _decrypt(server.headers_encrypted)
    except Exception:
        logger.warning("mcp_headers_decrypt_failed server=%s", server.id, exc_info=True)
    if server.auth_type and server.auth_type not in ("none", "oauth") and server.auth_config_encrypted:
        try:
            config = _decrypt(server.auth_config_encrypted)
        except Exception:
            logger.warning("mcp_auth_decrypt_failed server=%s", server.id, exc_info=True)
    return own, config


def secret_names(values: list[Any]) -> set[str]:
    return {name for v in values if isinstance(v, str) for name in SECRET_REF.findall(v)}


async def secrets_of(server: Any, names: set[str]) -> dict[str, str]:
    """The secrets *names* of the server's scope: an organization's server
    its organization's, a personal one its owner's. Raises if one is missing
    or turned off."""
    from sqlalchemy import select

    from app.core.database import AsyncSessionFactory
    from app.core.org_scope import Scope, usable
    from app.models.secret import Secret
    from app.tools.mcp.connection import McpConnectError
    from app.utils.crypto import decrypt_api_key_async

    found: dict[str, str] = {}
    async with AsyncSessionFactory() as db:
        rows = (await db.execute(select(Secret.name, Secret.encrypted_value).where(
            Secret.name.in_(names), Secret.is_active.is_(True),
            usable(Secret, Scope(server.user_id, server.org_id))))).all()
    for name, blob in rows:
        try:
            found[name] = await decrypt_api_key_async(blob)
        except Exception:
            logger.warning("mcp_secret_decrypt_failed server=%s", server.id, exc_info=True)
    missing = sorted(names - set(found))
    if missing:
        raise McpConnectError("secret", f"The secret {', '.join(missing)} is missing or turned off "
                                        "(Settings → Secrets)")
    return found


def fill(value: str, secrets: dict[str, str]) -> str:
    return SECRET_REF.sub(lambda m: secrets[m.group(1)], value)


async def build_async(server: Any) -> dict[str, str]:
    """The headers a saved server gets: its own and its auth, secrets filled
    in, an OAuth token fresh. Raises McpConnectError (reason "secret" or
    "sign_in") when one can't be had."""
    own, config = await asyncio.to_thread(_stored, server)
    names = secret_names([*own.values(), *(config or {}).values()])
    if names:
        secrets = await secrets_of(server, names)
        own = {k: fill(v, secrets) for k, v in own.items()}
        config = {k: fill(v, secrets) if isinstance(v, str) else v for k, v in (config or {}).items()}
    headers = compose(own, server.auth_type, config)
    if any("\r" in v or "\n" in v for v in headers.values()):
        from app.tools.mcp.connection import McpConnectError
        raise McpConnectError("secret", "A header's value (or a secret it uses) has a line break")
    if server.auth_type == "oauth":
        from app.tools.mcp import oauth
        headers["Authorization"] = await oauth.authorization(server)
    return headers


def saved_headers(server: Any) -> dict[str, str]:
    """The server's own headers, decrypted (blocking: key derivation)."""
    return _decrypt(server.headers_encrypted)


def header_names(server: Any) -> list[str]:
    """The names of the server's own headers (what the API may show)."""
    try:
        return sorted(_decrypt(server.headers_encrypted))
    except Exception:
        return []


def references(server: Any) -> dict[str, str]:
    """Which secret each of its headers, and its auth ("auth"), takes its
    value from — names only, what the API may show."""
    out: dict[str, str] = {}
    try:
        for k, v in _decrypt(server.headers_encrypted).items():
            if isinstance(v, str) and (m := SECRET_REF.fullmatch(v.strip())):
                out[k] = m.group(1)
        if server.auth_type and server.auth_type not in ("none", "oauth") and server.auth_config_encrypted:
            config = _decrypt(server.auth_config_encrypted)
            names = sorted(secret_names(list(config.values())))
            if names:
                out["auth"] = ", ".join(names)
    except Exception:
        pass
    return out
