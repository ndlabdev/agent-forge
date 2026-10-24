"""Runtime executor for user-defined custom HTTP tools (docs/CUSTOM_TOOLS_PLAN.md CT0).

One call (``call``), used by a run and by the Test button alike:

1. the model's arguments are checked against the tool's input schema —
   a missing or wrong one is an error the model reads, nothing is sent;
2. its secrets (``{{NAME}}`` placeholders that aren't parameters, in the
   templates or the auth settings) come from Secrets of the run's scope —
   one missing or turned off stops the call;
3. the request is built: parameters URL-encoded in the URL, a body value
   that is one ``{{param}}`` keeps its type, an optional parameter left out
   drops its query item / header / body key; the host is fixed text;
4. it is sent pinned to a checked IP (SSRF), following redirects — one to
   another origin carries no credentials and no body;
5. what goes back to the model has every secret and credential masked.
"""

from __future__ import annotations

import base64
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

from app.tools import custom_templates as tpl
from app.tools._http_helpers import format_http_response
from app.tools._ssrf import resolve_pinned, safe_async_client
from app.tools.base import MAX_OUTPUT_BYTES, Tool, ToolResult

logger = logging.getLogger(__name__)

_ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
_ALLOWED_SCHEMES = {"http", "https"}
_MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB
_MAX_REDIRECTS = 5
# Headers that carry credentials: never sent on to another origin.
_CREDENTIAL_HEADERS = {"authorization", "proxy-authorization", "cookie"}
MASK = "•••"
_MISSING = object()


class CallError(Exception):
    """A call that can't be made; ``message`` is safe to show the model and the person."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass
class HttpResult:
    status: int
    reason: str
    url: str
    headers: dict[str, str]
    body: bytes
    latency_ms: int
    # The request as sent (credentials masked): for the Test panel.
    method: str = "GET"
    request_url: str = ""
    request_headers: list[str] = field(default_factory=list)
    sensitive: list[str] = field(default_factory=list)

    def mask(self, text: str) -> str:
        return mask(text, self.sensitive)


def mask(text: str, sensitive: list[str]) -> str:
    """*text* with every sensitive value (and its URL-encoded form) hidden."""
    for value in sensitive:
        text = text.replace(value, MASK)
        encoded = quote(value, safe="")
        if encoded != value:
            text = text.replace(encoded, MASK)
    return text


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict | list):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _origin(url: str) -> tuple[str, str, int | None]:
    p = urlsplit(url)
    return p.scheme, (p.hostname or "").lower(), p.port or (443 if p.scheme == "https" else 80)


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
        body_template: Any,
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
        self._headers_template = headers_template or {}
        self._body_template = body_template
        self._query_params_template = query_params_template or {}
        self._auth_type = auth_type
        self._auth_config = auth_config or {}
        # Decrypted on first use (a run loads every custom tool of the agent,
        # most of which are never called).
        self._auth_config_encrypted = auth_config_encrypted if auth_config is None else None
        self._timeout = min(timeout_seconds, 30)
        # The whole call (redirects included) may take a little longer than one answer.
        self.timeout_seconds = self._timeout + 10
        self._params = tpl.params_of(tool_input_schema)

    @classmethod
    def from_model(cls, model: Any) -> CustomToolExecutor:
        """Create executor from a CustomTool ORM model (auth decrypted on first call)."""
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

    # ── 1. arguments ──────────────────────────────────────────

    def _check_args(self, kwargs: dict[str, Any]) -> dict[str, Any]:
        from jsonschema import Draft202012Validator
        args = {k: v for k, v in kwargs.items() if k in self._params}
        try:
            errors = sorted(Draft202012Validator(self.input_schema or {}).iter_errors(args), key=lambda e: list(e.path))
        except Exception as exc:  # a schema that slipped past saving
            raise CallError("This tool's parameters are set up wrongly — fix them on its page") from exc
        if errors:
            said = "; ".join(f"{'.'.join(map(str, e.path)) or 'arguments'}: {e.message}"[:200] for e in errors[:3])
            raise CallError(f"Wrong arguments — {said}")
        return args

    # ── 2. secrets and auth ───────────────────────────────────

    async def _load_auth(self) -> None:
        if self._auth_config_encrypted:
            from app.utils.crypto import decrypt_api_key_async
            try:
                self._auth_config = json.loads(await decrypt_api_key_async(self._auth_config_encrypted))
            except Exception:
                logger.warning("custom_tool_auth_decrypt_failed tool=%s", self.name)
                self._auth_config = {}
            self._auth_config_encrypted = None

    def _secret_names(self) -> set[str]:
        return tpl.placeholders(self._url_template, self._headers_template, self._query_params_template,
                                self._body_template, self._auth_config) - self._params

    async def _secrets(self, names: set[str]) -> dict[str, str]:
        """The secrets *names* of the run's scope (core/org_scope): an
        organization's agent its organization's, a personal agent its owner's
        — never the organization selected in the app (docs/ORG_PLAN.md F10)."""
        if not names:
            return {}
        if not self._user_id:
            raise CallError("This tool uses secrets, and can only run for an agent or from its page")
        from sqlalchemy import select

        from app.core.database import AsyncSessionFactory
        from app.core.org_scope import Scope, usable
        from app.models.secret import Secret
        from app.utils.crypto import decrypt_api_key_async

        found: dict[str, str] = {}
        async with AsyncSessionFactory() as db:
            rows = (await db.execute(select(Secret.name, Secret.encrypted_value).where(
                Secret.name.in_(names), Secret.is_active.is_(True),
                usable(Secret, Scope(self._user_id, self._org_id))))).all()
        for name, blob in rows:
            try:
                found[name] = await decrypt_api_key_async(blob)
            except Exception:
                logger.warning("custom_tool_secret_decrypt_failed tool=%s", self.name)
        missing = sorted(names - set(found))
        if missing:
            raise CallError(f"The secret {', '.join(missing)} is missing or turned off (Settings → Secrets)")
        return found

    # ── 3. the request ────────────────────────────────────────

    def _fill(self, text: str, args: dict[str, Any], secrets: dict[str, str], *, encode: bool = False) -> str:
        def rep(m: Any) -> str:
            name = m.group(1)
            value = _text(secrets[name]) if name in secrets else _text(args.get(name))
            return quote(value, safe="") if encode else value
        return tpl.PLACEHOLDER.sub(rep, text)

    def _fill_value(self, value: str, args: dict[str, Any], secrets: dict[str, str]) -> Any:
        """A query / header value: an optional parameter left out drops it."""
        whole = tpl.WHOLE.match(value)
        if whole and whole.group(1) in self._params and whole.group(1) not in args:
            return _MISSING
        return self._fill(value, args, secrets)

    def _fill_json(self, node: Any, args: dict[str, Any], secrets: dict[str, str]) -> Any:
        if isinstance(node, str):
            whole = tpl.WHOLE.match(node)
            if whole and whole.group(1) in self._params:
                return args.get(whole.group(1), _MISSING)  # its own type: a number stays a number
            return self._fill(node, args, secrets)
        if isinstance(node, dict):
            filled = {k: self._fill_json(v, args, secrets) for k, v in node.items()}
            return {k: v for k, v in filled.items() if v is not _MISSING}
        if isinstance(node, list):
            return [v for v in (self._fill_json(x, args, secrets) for x in node) if v is not _MISSING]
        return node

    def _auth_headers(self, secrets: dict[str, str]) -> tuple[dict[str, str], list[str]]:
        """Its auth as headers, and the values to mask."""
        cfg = {k: self._fill(v, {}, secrets) if isinstance(v, str) else v for k, v in self._auth_config.items()}
        if self._auth_type == "bearer" and cfg.get("token"):
            return {"Authorization": f"Bearer {cfg['token']}"}, [cfg["token"]]
        if self._auth_type == "api_key" and cfg.get("key"):
            return {cfg.get("header_name") or "X-API-Key": cfg["key"]}, [cfg["key"]]
        if self._auth_type == "basic" and (cfg.get("username") or cfg.get("password")):
            raw = base64.b64encode(f"{cfg.get('username', '')}:{cfg.get('password', '')}".encode()).decode()
            return {"Authorization": f"Basic {raw}"}, [raw, *([cfg["password"]] if cfg.get("password") else [])]
        return {}, []

    # ── 4. the call ───────────────────────────────────────────

    async def call(self, kwargs: dict[str, Any]) -> HttpResult:
        """Make the request. Raises CallError when it can't be made."""
        args = self._check_args(kwargs)
        if self._http_method not in _ALLOWED_METHODS:
            raise CallError(f"Method {self._http_method} isn't allowed")
        problem = tpl.host_problem(self._url_template)
        if problem:
            raise CallError(problem)
        await self._load_auth()
        secrets = await self._secrets(self._secret_names())
        auth, auth_values = self._auth_headers(secrets)
        sensitive = sorted({v for v in [*secrets.values(), *auth_values] if isinstance(v, str) and len(v) >= 4},
                           key=len, reverse=True)

        url = self._fill(self._url_template, args, secrets, encode=True)
        if urlsplit(url).scheme not in _ALLOWED_SCHEMES:
            raise CallError("The URL must use http or https")

        headers: dict[str, str] = {}
        secret_headers = {k.lower() for k in auth}
        for key, value in self._headers_template.items():
            if key.lower() in tpl.BLOCKED_HEADERS:
                continue
            filled = self._fill_value(value if isinstance(value, str) else _text(value), args, secrets)
            if filled is _MISSING:
                continue
            if "\r" in filled or "\n" in filled:
                raise CallError(f"The header {key} can't have a line break")
            headers[key] = filled
            if set(tpl.PLACEHOLDER.findall(str(value))) & set(secrets):
                secret_headers.add(key.lower())
        headers.update(auth)

        params = {}
        for key, value in self._query_params_template.items():
            filled = self._fill_value(value if isinstance(value, str) else _text(value), args, secrets)
            if filled is not _MISSING:
                params[key] = filled

        body = None
        if self._body_template is not None and self._http_method in {"POST", "PUT", "PATCH", "DELETE"}:
            body = self._fill_json(self._body_template, args, secrets)

        method, current = self._http_method, url
        origin = _origin(url)
        started = time.monotonic()
        try:
            pinned, host, ext = await resolve_pinned(current)
        except ValueError as exc:
            raise CallError(mask(str(exc), sensitive)) from exc
        async with safe_async_client(timeout=self._timeout) as client:
            for _ in range(_MAX_REDIRECTS + 1):
                try:
                    async with client.stream(method, pinned, headers={**headers, "Host": host},
                                             json=body, params=params or None, extensions=ext) as resp:
                        if 300 <= resp.status_code < 400 and resp.headers.get("location"):
                            nxt = urljoin(current, resp.headers["location"])
                            if urlsplit(nxt).scheme not in _ALLOWED_SCHEMES:
                                raise CallError("It redirected to an address that isn't http or https")
                            keep = resp.status_code in (307, 308) and _origin(nxt) == origin
                            if _origin(nxt) != origin:
                                # Another origin: no credentials, no secrets, no body.
                                headers = {k: v for k, v in headers.items()
                                           if k.lower() not in _CREDENTIAL_HEADERS | secret_headers}
                                origin = _origin(nxt)
                            if not keep:
                                method, body = "GET", None
                            params = {}
                            current = nxt
                            try:
                                pinned, host, ext = await resolve_pinned(current)
                            except ValueError as exc:
                                raise CallError(mask(str(exc), sensitive)) from exc
                            continue
                        length = resp.headers.get("content-length")
                        if length and length.isdigit() and int(length) > _MAX_RESPONSE_BYTES:
                            raise CallError(f"The answer is too large ({int(length):,} bytes)")
                        chunks, total = [], 0
                        async for chunk in resp.aiter_bytes():
                            total += len(chunk)
                            if total > _MAX_RESPONSE_BYTES:
                                raise CallError(f"The answer is over {_MAX_RESPONSE_BYTES // 1024 // 1024} MB")
                            chunks.append(chunk)
                        return HttpResult(
                            status=resp.status_code, reason=resp.reason_phrase, url=current,
                            headers=dict(resp.headers), body=b"".join(chunks),
                            latency_ms=round((time.monotonic() - started) * 1000),
                            method=self._http_method, request_url=mask(url, sensitive),
                            request_headers=sorted(headers), sensitive=sensitive)
                except CallError:
                    raise
                except Exception as exc:
                    import httpx
                    if isinstance(exc, httpx.TimeoutException):
                        raise CallError(f"It didn't answer within {self._timeout} s") from exc
                    if isinstance(exc, httpx.HTTPError):
                        raise CallError(mask(f"Couldn't reach it: {type(exc).__name__}", sensitive)) from exc
                    raise
        raise CallError(f"Too many redirects (over {_MAX_REDIRECTS})")

    async def _run(self, **kwargs: Any) -> ToolResult:
        try:
            result = await self.call(kwargs)
        except CallError as exc:
            return ToolResult(content=f"Tool '{self.name}' error: {exc.message}", is_error=True)
        text = result.mask(format_http_response(result.status, result.reason, result.url, result.headers, result.body))
        # Masked first, then cut (a cut can't leave part of a secret showing).
        encoded = text.encode("utf-8")
        if len(encoded) > MAX_OUTPUT_BYTES:
            text = encoded[:MAX_OUTPUT_BYTES].decode("utf-8", errors="ignore") + (
                f"\n\n[output truncated — exceeded {MAX_OUTPUT_BYTES // 1024}KB limit]")
        # A 4xx / 5xx answer is a failed call (the model reads why from the body).
        return ToolResult(content=text, is_error=result.status >= 400)
