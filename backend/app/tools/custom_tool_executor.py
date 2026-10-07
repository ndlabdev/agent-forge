"""Runtime executor for user-defined custom HTTP tools."""

from __future__ import annotations

import base64
import re
from typing import Any
from urllib.parse import quote, urljoin, urlparse

from app.tools._http_helpers import format_http_response
from app.tools._ssrf import resolve_pinned, safe_async_client
from app.tools.base import Tool

_ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
_ALLOWED_SCHEMES = {"http", "https"}
_MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB
_MAX_REDIRECTS = 5

# Headers that must not be set by templates (security-sensitive)
_BLOCKED_HEADERS = {
    "host", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto",
    "x-real-ip", "forwarded", "cf-connecting-ip",
}

# Pattern for {{param}} placeholders
_PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\}\}")


def _resolve_placeholders(template: str, params: dict[str, Any], *, url_encode: bool = False) -> str:
    """Replace {{param}} placeholders with actual values.

    If url_encode=True, values are percent-encoded for safe URL insertion.
    """
    def replacer(match: re.Match) -> str:
        key = match.group(1)
        value = str(params.get(key, ""))
        return quote(value, safe="") if url_encode else value
    return _PLACEHOLDER_RE.sub(replacer, template)


def _resolve_dict_placeholders(template: dict, params: dict[str, Any]) -> dict:
    """Recursively resolve {{param}} placeholders in a dict."""
    resolved = {}
    for k, v in template.items():
        if isinstance(v, str):
            resolved[k] = _resolve_placeholders(v, params)
        elif isinstance(v, dict):
            resolved[k] = _resolve_dict_placeholders(v, params)
        elif isinstance(v, list):
            resolved[k] = [
                _resolve_placeholders(item, params) if isinstance(item, str) else item
                for item in v
            ]
        else:
            resolved[k] = v
    return resolved


class CustomToolExecutor(Tool):
    """Executes a user-defined HTTP tool at runtime."""

    def __init__(
        self,
        *,
        tool_name: str,
        tool_description: str,
        tool_input_schema: dict,
        http_method: str,
        url_template: str,
        headers_template: dict[str, str],
        body_template: dict | None,
        query_params_template: dict[str, str] | None,
        auth_type: str | None,
        auth_config: dict | None,
        timeout_seconds: int,
        auth_config_encrypted: str | None = None,
    ) -> None:
        self.name = tool_name
        self.description = tool_description
        self.input_schema = tool_input_schema
        self._http_method = http_method.upper()
        self._url_template = url_template
        self._headers_template = headers_template
        self._body_template = body_template
        self._query_params_template = query_params_template
        self._auth_type = auth_type
        self._auth_config = auth_config or {}
        # Decrypted on first use (a run loads every custom tool of the agent,
        # most of which are never called).
        self._auth_config_encrypted = auth_config_encrypted if auth_config is None else None
        self._timeout = min(timeout_seconds, 30)

    @classmethod
    def from_model(cls, model: Any) -> CustomToolExecutor:
        """Create executor from a CustomTool ORM model.

        auth_config_encrypted is decrypted on first execution, not here.
        """
        return cls(
            tool_name=model.name,
            tool_description=model.description,
            tool_input_schema=model.input_schema,
            http_method=model.http_method,
            url_template=model.url_template,
            headers_template=model.headers_template or {},
            body_template=model.body_template,
            query_params_template=model.query_params_template,
            auth_type=model.auth_type,
            auth_config=None,
            auth_config_encrypted=model.auth_config_encrypted,
            timeout_seconds=model.timeout_seconds,
        )

    async def _resolve_secrets(self) -> tuple[dict[str, str], set[str]]:
        """Fetch and decrypt secrets for {{SECRET_NAME}} resolution.

        Returns (resolved_values, revoked_names). *revoked_names* are placeholder
        names that match a secret in scope which has been **deactivated**
        (is_active=False) — the caller fails closed on those instead of silently
        substituting an empty string (which would send a blank credential).

        Scope: the executing user's own secrets, plus any secrets belonging to
        that user's active organization. Previously this filter included
        ``Secret.org_id IS NOT NULL`` which allowed any user to read EVERY
        org's secrets — a cross-tenant leak. See PRODUCTION_AUDIT CRIT-SEC-1.
        """
        if not self._user_id:
            return {}, set()

        # Collect all secret names from templates
        templates = [self._url_template]
        for d in (self._headers_template, self._body_template, self._query_params_template):
            if d:
                for v in d.values():
                    if isinstance(v, str):
                        templates.append(v)

        names = set()
        for t in templates:
            names.update(_PLACEHOLDER_RE.findall(t))
        if not names:
            return {}, set()

        from app.core.database import AsyncSessionFactory
        from app.models.secret import Secret
        from app.models.user import User
        from app.utils.crypto import decrypt_api_key_async
        from sqlalchemy import select, or_

        secrets: dict[str, str] = {}
        async with AsyncSessionFactory() as db:
            # Resolve user's active org so we constrain to "self OR own org"
            org_result = await db.execute(
                select(User.active_org_id).where(User.id == self._user_id)
            )
            active_org_id = org_result.scalar_one_or_none()

            scope_conditions = [Secret.user_id == self._user_id]
            if active_org_id:
                scope_conditions.append(Secret.org_id == active_org_id)

            result = await db.execute(
                select(Secret).where(
                    Secret.name.in_(names),
                    Secret.is_active.is_(True),
                    or_(*scope_conditions),
                )
            )
            for secret in result.scalars():
                try:
                    secrets[secret.name] = await decrypt_api_key_async(secret.encrypted_value)
                except Exception:
                    pass

            # Names that match a secret in scope but is_active=False → revoked.
            # (Excludes any name already satisfied by an active secret.)
            inactive = await db.execute(
                select(Secret.name).where(
                    Secret.name.in_(names),
                    Secret.is_active.is_(False),
                    or_(*scope_conditions),
                )
            )
            revoked = {n for (n,) in inactive.all()} - set(secrets.keys())
        return secrets, revoked

    async def _load_auth(self) -> None:
        if self._auth_config_encrypted:
            import json as _json
            from app.utils.crypto import decrypt_api_key_async
            try:
                self._auth_config = _json.loads(await decrypt_api_key_async(self._auth_config_encrypted))
            except Exception:
                self._auth_config = {}
            self._auth_config_encrypted = None

    async def _run(self, **kwargs: Any) -> str:
        await self._load_auth()
        # Resolve secrets first — {{SECRET_NAME}} replaced with decrypted values.
        # Secrets win over kwargs so an LLM-supplied value cannot shadow a real
        # secret name (e.g. injecting STRIPE_KEY="evil" via tool input).
        secret_values, revoked_secrets = await self._resolve_secrets()
        if revoked_secrets:
            # Fail closed — don't send a request with a blank credential where a
            # now-revoked secret used to be.
            raise ValueError(
                "Secret(s) referenced by this tool are inactive/revoked: "
                f"{', '.join(sorted(revoked_secrets))}. Re-enable them or update the tool."
            )
        merged_params = {**kwargs, **secret_values}

        # Resolve URL placeholders (URL-encode values to prevent injection)
        url = _resolve_placeholders(self._url_template, merged_params, url_encode=True)
        parsed = urlparse(url)
        if parsed.scheme not in _ALLOWED_SCHEMES:
            raise ValueError(f"URL scheme '{parsed.scheme}' not allowed. Use http or https.")
        # Pin the connection to the validated IP (defeats DNS rebinding).
        pinned_url, host_header, extensions = await resolve_pinned(url)

        # Resolve headers
        req_headers: dict[str, str] = {}
        if self._headers_template:
            req_headers = _resolve_dict_placeholders(self._headers_template, merged_params)
        # Filter blocked headers and reject CRLF injection (defense-in-depth;
        # httpx ≥0.27 also rejects, but a clear error beats a generic 400).
        sanitized: dict[str, str] = {}
        for k, v in req_headers.items():
            if k.lower() in _BLOCKED_HEADERS:
                continue
            if not isinstance(v, str):
                v = str(v)
            if "\r" in v or "\n" in v or "\r" in k or "\n" in k:
                raise ValueError(f"Header '{k}' contains illegal CR/LF characters")
            sanitized[k] = v
        req_headers = sanitized

        # Apply authentication
        req_headers = self._apply_auth(req_headers)

        # Resolve query params
        req_params: dict[str, str] | None = None
        if self._query_params_template:
            req_params = _resolve_dict_placeholders(self._query_params_template, merged_params)

        # Resolve body
        req_body: dict | None = None
        if self._body_template and self._http_method in {"POST", "PUT", "PATCH"}:
            req_body = _resolve_dict_placeholders(self._body_template, merged_params)

        # Execute HTTP request with SSRF-safe redirects
        current_url = url
        current_pinned = pinned_url
        current_host = host_header
        current_ext = extensions
        current_method = self._http_method
        current_body = req_body
        current_params = req_params

        async with safe_async_client(timeout=self._timeout) as client:
            for _ in range(_MAX_REDIRECTS):
                hop_headers = {**req_headers, "Host": current_host}
                async with client.stream(
                    current_method, current_pinned,
                    headers=hop_headers, json=current_body, params=current_params,
                    extensions=current_ext,
                ) as resp:
                    if 300 <= resp.status_code < 400:
                        location = resp.headers.get("location")
                        if not location:
                            raise ValueError(f"Redirect with no Location header (HTTP {resp.status_code})")
                        next_url = urljoin(current_url, location)
                        next_parsed = urlparse(next_url)
                        if next_parsed.scheme not in _ALLOWED_SCHEMES:
                            raise ValueError(f"Redirect to disallowed scheme: {next_parsed.scheme}")
                        current_pinned, current_host, current_ext = await resolve_pinned(next_url)
                        current_url = next_url
                        current_method = "GET"
                        current_body = None
                        current_params = None
                        continue

                    # Check size (content-length may be absent or malformed)
                    content_length = resp.headers.get("content-length")
                    if content_length:
                        try:
                            cl = int(content_length)
                        except ValueError:
                            cl = 0
                        if cl > _MAX_RESPONSE_BYTES:
                            raise ValueError(f"Response too large ({cl} bytes).")

                    chunks: list[bytes] = []
                    total_size = 0
                    async for chunk in resp.aiter_bytes():
                        total_size += len(chunk)
                        if total_size > _MAX_RESPONSE_BYTES:
                            raise ValueError(f"Response too large (>{_MAX_RESPONSE_BYTES // 1024 // 1024}MB).")
                        chunks.append(chunk)
                    raw_body = b"".join(chunks)

                    resp_status = resp.status_code
                    resp_reason = resp.reason_phrase
                    resp_headers = dict(resp.headers)
                    break
            else:
                raise ValueError(f"Too many redirects (>{_MAX_REDIRECTS})")

        return format_http_response(resp_status, resp_reason, current_url, resp_headers, raw_body)

    def _apply_auth(self, headers: dict[str, str]) -> dict[str, str]:
        """Apply authentication configuration to request headers."""
        if not self._auth_type or self._auth_type == "none":
            return headers

        if self._auth_type == "bearer":
            token = self._auth_config.get("token", "")
            if token:
                headers["Authorization"] = f"Bearer {token}"

        elif self._auth_type == "api_key":
            header_name = self._auth_config.get("header_name", "X-API-Key")
            key_value = self._auth_config.get("key", "")
            if key_value:
                headers[header_name] = key_value

        elif self._auth_type == "basic":
            username = self._auth_config.get("username", "")
            password = self._auth_config.get("password", "")
            credentials = base64.b64encode(f"{username}:{password}".encode()).decode()
            headers["Authorization"] = f"Basic {credentials}"

        return headers
