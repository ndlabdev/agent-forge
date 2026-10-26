"""The Developer API's OpenAPI spec (docs/DEVELOPERS_PLAN.md G7).

Exactly the routes an API key may call — found from their dependencies
(``require_scope`` / ``get_current_user_or_api_key``), not from a list kept by
hand — each with the scopes it needs as ``x-scopes``; plus the webhook trigger
(``x-auth: trigger-url``), which its URL's token authorises. The Developers
page is built from it, so what it shows can't drift from what the API does.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any, Iterator

from fastapi import APIRouter, Depends, Request
from fastapi.routing import APIRoute

from app.api.deps import get_current_user
from app.models.user import User

router = APIRouter()

API_PREFIX = "/api/v1"
# Routes a request without a session or key may call, authorised another way.
_TOKEN_ROUTES = {("POST", f"{API_PREFIX}/webhooks/{{token}}/trigger"): "trigger-url"}

_cached_developer_spec: dict | None = None
_REF_PATTERN = re.compile(r'"\$ref"\s*:\s*"#/components/schemas/([^"]+)"')


def _scopes_of(dependant: Any) -> set[str] | None:
    """The scopes a route needs; an empty set when any key will do; None when
    it doesn't take API keys at all."""
    from app.api import deps
    found: set[str] = set()
    any_key = False

    def walk(dep: Any) -> None:
        nonlocal any_key
        call = dep.call
        if call is not None:
            if getattr(call, "__qualname__", "").startswith("require_scope.") and call.__closure__:
                found.update(c.cell_contents for c in call.__closure__ if isinstance(c.cell_contents, str))
            elif call is deps.get_current_user_or_api_key:
                any_key = True
        for d in dep.dependencies:
            walk(d)

    walk(dependant)
    if found:
        return found
    return set() if any_key else None


def _routes(router: Any, prefix: str = "") -> Iterator[tuple[str, APIRoute]]:
    """Every APIRoute under *router*, with its full path (included routers nest)."""
    for route in router.routes:
        if isinstance(route, APIRoute):
            yield prefix, route
        elif hasattr(route, "original_router"):
            ctx = getattr(route, "include_context", None)
            yield from _routes(route.original_router, prefix + (getattr(ctx, "prefix", "") or ""))


def key_routes(app: Any) -> dict[tuple[str, str], list[str]]:
    """{(METHOD, full path): scopes} of every route an API key may call."""
    out: dict[tuple[str, str], list[str]] = {}
    for prefix, route in _routes(app.router):
        path = prefix + route.path
        # The admin pages are never the Developer API (a rate limiter there takes keys).
        if not path.startswith(API_PREFIX) or path.startswith(f"{API_PREFIX}/admin"):
            continue
        scopes = _scopes_of(route.dependant)
        if scopes is None:
            continue
        for method in route.methods - {"HEAD", "OPTIONS"}:
            out[(method, path)] = sorted(scopes)
    return out


def _referenced_schemas(paths: dict, schemas: dict) -> set[str]:
    referenced = set(_REF_PATTERN.findall(json.dumps(paths)))
    queue = list(referenced)
    while queue:
        for child in _REF_PATTERN.findall(json.dumps(schemas.get(queue.pop(), {}))):
            if child not in referenced:
                referenced.add(child)
                queue.append(child)
    return referenced


def build_developer_spec(app: Any) -> dict:
    full = copy.deepcopy(app.openapi())
    allowed = key_routes(app)
    paths: dict[str, dict] = {}
    for path, methods in full.get("paths", {}).items():
        for method, operation in methods.items():
            if not isinstance(operation, dict):
                continue
            key = (method.upper(), path)
            if key in allowed:
                operation["x-scopes"] = allowed[key]
                operation["security"] = [{"ApiKey": []}]
            elif key in _TOKEN_ROUTES:
                operation["x-auth"] = _TOKEN_ROUTES[key]
                operation["security"] = []
            else:
                continue
            paths.setdefault(path, {})[method] = operation
    schemas = full.get("components", {}).get("schemas", {})
    keep = _referenced_schemas(paths, schemas)
    used_tags = {t for ops in paths.values() for op in ops.values() for t in op.get("tags", [])}
    return {
        "openapi": full.get("openapi", "3.1.0"),
        "info": {
            "title": "Heedpilot API",
            "version": "1.0.0",
            "description": "Call your agents from your own code. Send your key in the X-API-Key header; "
                           "each operation lists the scopes it needs in x-scopes.",
        },
        "paths": paths,
        "tags": [t for t in full.get("tags", []) if t.get("name") in used_tags],
        "components": {
            "schemas": {name: s for name, s in schemas.items() if name in keep},
            "securitySchemes": {"ApiKey": {"type": "apiKey", "in": "header", "name": "X-API-Key"}},
        },
    }


@router.get("/openapi.json", summary="Developer API OpenAPI spec", include_in_schema=False)
async def developer_openapi(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict:
    global _cached_developer_spec
    if _cached_developer_spec is None:  # the routes change only with a restart
        _cached_developer_spec = build_developer_spec(request.app)
    return _cached_developer_spec
