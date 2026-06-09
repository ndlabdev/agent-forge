"""Filtered OpenAPI spec for the Developer / REST API."""

import copy
import json
import re

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_current_user
from app.models.user import User

router = APIRouter()

# Tags that are part of the public Developer API
_DEVELOPER_TAGS = {
    "agents", "runs", "chat", "workflows", "workflow-runs",
    "knowledge-bases", "schedules", "platform-keys",
}

# Cached filtered spec — computed once on first request, invalidated never
# (the full spec is also cached by FastAPI and only changes on restart).
_cached_developer_spec: dict | None = None

# Regex to find all $ref schema references in the spec
_REF_PATTERN = re.compile(r'"\$ref"\s*:\s*"#/components/schemas/([^"]+)"')


def _collect_referenced_schemas(spec: dict) -> set[str]:
    """Walk the spec JSON and collect all schema names referenced by $ref."""
    # Serialize to JSON and regex-match all $ref pointers — faster and more
    # reliable than recursive dict walking for deeply nested OpenAPI specs.
    raw = json.dumps(spec)
    referenced: set[str] = set()
    for match in _REF_PATTERN.finditer(raw):
        referenced.add(match.group(1))

    # Schemas can reference other schemas, so resolve transitively
    schemas = spec.get("components", {}).get("schemas", {})
    queue = list(referenced)
    while queue:
        name = queue.pop()
        schema_json = json.dumps(schemas.get(name, {}))
        for match in _REF_PATTERN.finditer(schema_json):
            child = match.group(1)
            if child not in referenced:
                referenced.add(child)
                queue.append(child)

    return referenced


def _build_developer_spec(app) -> dict:
    """Build the filtered developer OpenAPI spec from the full app spec."""
    full_spec = copy.deepcopy(app.openapi())

    # Filter paths: keep only routes that have at least one developer tag
    filtered_paths: dict = {}
    for path, methods in full_spec.get("paths", {}).items():
        for method, operation in methods.items():
            if not isinstance(operation, dict):
                continue
            tags = set(operation.get("tags", []))
            if tags & _DEVELOPER_TAGS:
                if path not in filtered_paths:
                    filtered_paths[path] = {}
                filtered_paths[path][method] = operation

    full_spec["paths"] = filtered_paths

    # Filter tags list
    full_spec["tags"] = [t for t in full_spec.get("tags", []) if t.get("name") in _DEVELOPER_TAGS]

    # Strip components/schemas to only those referenced by filtered paths
    referenced = _collect_referenced_schemas({"paths": filtered_paths})
    original_schemas = full_spec.get("components", {}).get("schemas", {})
    full_spec.setdefault("components", {})["schemas"] = {
        name: schema for name, schema in original_schemas.items() if name in referenced
    }

    # Remove securitySchemes to avoid leaking internal auth details
    full_spec.get("components", {}).pop("securitySchemes", None)

    # Remove top-level servers to avoid leaking internal URLs
    full_spec.pop("servers", None)

    # Update info
    full_spec["info"] = {
        "title": "AgentForge Developer API",
        "version": "1.0.0",
        "description": "REST API for programmatic access to AgentForge. Authenticate with X-API-Key header.",
    }

    return full_spec


@router.get("/openapi.json", summary="Developer API OpenAPI spec", include_in_schema=False)
async def developer_openapi(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict:
    global _cached_developer_spec
    if _cached_developer_spec is None:
        _cached_developer_spec = _build_developer_spec(request.app)
    return _cached_developer_spec
