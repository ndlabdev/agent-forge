"""Structured output: an agent's final answer as a JSON object matching the
owner's JSON Schema.

Only a subset of JSON Schema is accepted — what the three providers can
enforce natively, plus a few constraints this module checks itself. Two
things are refused on purpose:
- `$ref` / `$defs` (recursion, and resolving remote schemas would be a
  fetch of an owner-chosen URL);
- `pattern` / `patternProperties` (an owner-written regex run over
  model-written text is a ReDoS that hangs the worker).

The validator below is iterative over a bounded tree and never runs a
user-supplied regex.
"""

from __future__ import annotations

import copy
import json
import re
from datetime import date, datetime
from typing import Any
from uuid import UUID

MAX_DEPTH = 6
MAX_NODES = 200
MAX_BYTES = 32_000
MAX_ENUM = 500
MAX_TEXT = 1_000
MAX_ERRORS = 10
REPAIR_ATTEMPTS = 2

_TYPES = {"object", "array", "string", "number", "integer", "boolean", "null"}
_FORMATS = {"date", "date-time", "email", "uri", "uuid"}
_ANNOTATIONS = {"description", "title", "examples", "default"}
_KEYWORDS = {
    "type", "properties", "required", "items", "enum", "const", "additionalProperties", "anyOf", "format",
    "minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems",
} | _ANNOTATIONS
# Checked here, but not every provider accepts them natively.
_LOCAL_ONLY = {"minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems", "examples", "default"}
_REFUSED = {
    "$ref": "references ($ref) aren't supported — write the sub-schema inline",
    "$defs": "definitions ($defs) aren't supported — write the sub-schema inline",
    "definitions": "definitions aren't supported — write the sub-schema inline",
    "pattern": "regular expressions (pattern) aren't supported",
    "patternProperties": "regular expressions (patternProperties) aren't supported",
}


class SchemaError(ValueError):
    pass


def _types_of(node: dict) -> list[str]:
    t = node.get("type")
    if t is None:
        return []
    return [t] if isinstance(t, str) else list(t)


def check_schema(schema: Any) -> dict:
    """Validate an owner-written schema; returns it unchanged or raises
    SchemaError with a message fit for the API response."""
    if not isinstance(schema, dict):
        raise SchemaError("The output schema must be a JSON object")
    try:
        size = len(json.dumps(schema))
    except (TypeError, ValueError) as exc:
        raise SchemaError("The output schema isn't valid JSON") from exc
    if size > MAX_BYTES:
        raise SchemaError(f"The output schema is too large (max {MAX_BYTES // 1000} KB)")
    if _types_of(schema) != ["object"]:
        raise SchemaError('The top level of the output schema must be {"type": "object", ...}')

    nodes = 0
    stack: list[tuple[Any, str, int]] = [(schema, "$", 1)]
    while stack:
        node, path, depth = stack.pop()
        nodes += 1
        if nodes > MAX_NODES:
            raise SchemaError(f"The output schema has too many fields (max {MAX_NODES})")
        if depth > MAX_DEPTH:
            raise SchemaError(f"The output schema is nested too deeply at {path} (max {MAX_DEPTH} levels)")
        if not isinstance(node, dict):
            raise SchemaError(f"{path}: expected a schema object")
        for key in node:
            if key in _REFUSED:
                raise SchemaError(f"{path}: {_REFUSED[key]}")
            if key not in _KEYWORDS and not key.startswith("x-"):
                raise SchemaError(f"{path}: '{key}' isn't supported in output schemas")
        for key in ("description", "title"):
            if key in node and (not isinstance(node[key], str) or len(node[key]) > MAX_TEXT):
                raise SchemaError(f"{path}.{key}: must be text of at most {MAX_TEXT} characters")

        types = _types_of(node)
        if not types and "enum" not in node and "const" not in node and "anyOf" not in node:
            raise SchemaError(f"{path}: needs a 'type'")
        for t in types:
            if t not in _TYPES:
                raise SchemaError(f"{path}: unknown type '{t}'")
        if "enum" in node:
            enum = node["enum"]
            if not isinstance(enum, list) or not enum or len(enum) > MAX_ENUM:
                raise SchemaError(f"{path}.enum: must be a list of 1–{MAX_ENUM} values")
            if any(isinstance(v, (dict, list)) for v in enum):
                raise SchemaError(f"{path}.enum: values must be plain (text, number, true/false, null)")
        if "format" in node and node["format"] not in _FORMATS:
            raise SchemaError(f"{path}.format: use one of {', '.join(sorted(_FORMATS))}")
        for key in ("minimum", "maximum"):
            if key in node and (isinstance(node[key], bool) or not isinstance(node[key], (int, float))):
                raise SchemaError(f"{path}.{key}: must be a number")
        for key in ("minLength", "maxLength", "minItems", "maxItems"):
            if key in node and (isinstance(node[key], bool) or not isinstance(node[key], int) or node[key] < 0):
                raise SchemaError(f"{path}.{key}: must be a whole number ≥ 0")

        if "additionalProperties" in node and node["additionalProperties"] is not False:
            raise SchemaError(f"{path}.additionalProperties: only false is supported")
        if "properties" in node:
            props = node["properties"]
            if not isinstance(props, dict):
                raise SchemaError(f"{path}.properties: must be an object")
            for name, sub in props.items():
                if not isinstance(name, str) or not name or len(name) > 100:
                    raise SchemaError(f"{path}.properties: field names must be 1–100 characters")
                stack.append((sub, f"{path}.{name}", depth + 1))
        if "required" in node:
            req = node["required"]
            if not isinstance(req, list) or not all(isinstance(r, str) for r in req):
                raise SchemaError(f"{path}.required: must be a list of field names")
            unknown = [r for r in req if r not in (node.get("properties") or {})]
            if unknown:
                raise SchemaError(f"{path}.required: '{unknown[0]}' isn't in properties")
        if "items" in node:
            stack.append((node["items"], f"{path}[]", depth + 1))
        elif "array" in types:
            raise SchemaError(f"{path}: an array needs 'items'")
        if "anyOf" in node:
            options = node["anyOf"]
            if not isinstance(options, list) or not 1 <= len(options) <= 10:
                raise SchemaError(f"{path}.anyOf: must be a list of 1–10 schemas")
            for i, sub in enumerate(options):
                stack.append((sub, f"{path}.anyOf[{i}]", depth + 1))
    return schema


# ── Native forms ─────────────────────────────────────────────────────────

def _walk(node: dict, fn) -> dict:
    """Copy of the schema with fn(node) applied to every sub-schema (the
    caller's schema is never modified)."""
    return _walk_copy(copy.deepcopy(node), fn)


def _walk_copy(node: dict, fn) -> dict:
    node = fn(node)
    if isinstance(node.get("properties"), dict):
        node["properties"] = {k: _walk_copy(v, fn) for k, v in node["properties"].items()}
    if isinstance(node.get("items"), dict):
        node["items"] = _walk_copy(node["items"], fn)
    if isinstance(node.get("anyOf"), list):
        node["anyOf"] = [_walk_copy(s, fn) for s in node["anyOf"]]
    return node


def _strip_local(node: dict) -> dict:
    for key in _LOCAL_ONLY:
        node.pop(key, None)
    for key in [k for k in node if k.startswith("x-")]:
        node.pop(key)
    return node


def _close_objects(node: dict) -> dict:
    if "object" in _types_of(node) or "properties" in node:
        node["additionalProperties"] = False
        node.setdefault("properties", {})
    return node


def for_anthropic(schema: dict) -> dict:
    """output_config.format schema: every object closed, no numeric/length
    constraints (Claude rejects them; checked here instead)."""
    return _walk(schema, lambda n: _close_objects(_strip_local(n)))


def for_gemini(schema: dict) -> dict:
    return _walk(schema, _strip_local)


def for_openai(schema: dict) -> tuple[dict, bool]:
    """(schema, strict). Strict mode needs every property required: optional
    ones become nullable here, and nulls of optional fields are dropped again
    after parsing (strip_optional_nulls)."""
    def strict_node(n: dict) -> dict:
        n = _close_objects(_strip_local(n))
        props = n.get("properties")
        if isinstance(props, dict):
            required = set(n.get("required") or [])
            for name, sub in list(props.items()):
                if name not in required:
                    props[name] = _nullable(sub)
            n["required"] = list(props)
        return n
    return _walk(schema, strict_node), True


def _nullable(node: dict) -> dict:
    node = dict(node)
    types = _types_of(node)
    if types:
        if "null" not in types:
            node["type"] = [*types, "null"]
        if "enum" in node and None not in node["enum"]:
            node["enum"] = [*node["enum"], None]
        return node
    return {"anyOf": [node, {"type": "null"}]}


def strip_optional_nulls(value: Any, schema: dict) -> Any:
    """Undo for_openai's nullable optionals: drop null values of fields the
    owner's schema doesn't require and doesn't allow to be null."""
    if isinstance(value, dict) and isinstance(schema.get("properties"), dict):
        required = set(schema.get("required") or [])
        out = {}
        for k, v in value.items():
            sub = schema["properties"].get(k)
            if v is None and k not in required and sub is not None and not _allows_null(sub):
                continue
            out[k] = strip_optional_nulls(v, sub) if isinstance(sub, dict) else v
        return out
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        return [strip_optional_nulls(v, schema["items"]) for v in value]
    return value


def _allows_null(node: dict) -> bool:
    if "null" in _types_of(node):
        return True
    if "enum" in node and None in node["enum"]:
        return True
    return any(_allows_null(s) for s in node.get("anyOf") or [] if isinstance(s, dict))


def instruction(schema: dict) -> str:
    """Added to the system prompt (all providers, native or not)."""
    return (
        "\n\n## Output format\n"
        "Your final answer must be ONLY one JSON object that matches this JSON Schema — no text before or after it, "
        "no Markdown code fence. Use tools first if you need them; only the final answer has to be JSON.\n"
        f"```json\n{json.dumps(schema, ensure_ascii=False)}\n```"
    )


# ── Parsing & validation ─────────────────────────────────────────────────

_FENCE = re.compile(r"^\s*```(?:json|JSON)?\s*\n?(.*?)\n?\s*```\s*$", re.S)


def parse(text: str) -> Any:
    """The model's answer as JSON: tolerates a code fence and text around a
    single top-level object. Raises ValueError."""
    text = (text or "").strip()
    m = _FENCE.match(text)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass
    raise ValueError("the answer isn't valid JSON")


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_URI = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:[^\s]+$")


def _format_ok(fmt: str, value: str) -> bool:
    try:
        if fmt == "date":
            date.fromisoformat(value)
        elif fmt == "date-time":
            datetime.fromisoformat(value.replace("Z", "+00:00"))
            if "T" not in value and " " not in value:
                return False
        elif fmt == "uuid":
            UUID(value)
        elif fmt == "email":
            return bool(_EMAIL.match(value))
        elif fmt == "uri":
            return bool(_URI.match(value))
    except ValueError:
        return False
    return True


def _type_ok(t: str, v: Any) -> bool:
    if t == "object":
        return isinstance(v, dict)
    if t == "array":
        return isinstance(v, list)
    if t == "string":
        return isinstance(v, str)
    if t == "boolean":
        return isinstance(v, bool)
    if t == "null":
        return v is None
    if t == "integer":
        return (isinstance(v, int) and not isinstance(v, bool)) or (isinstance(v, float) and v.is_integer())
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return False


def _kind(v: Any) -> str:
    return {dict: "object", list: "array", str: "text", bool: "true/false", type(None): "null"}.get(
        type(v), "number" if isinstance(v, (int, float)) else type(v).__name__)


def validate(value: Any, schema: dict, path: str = "$") -> list[str]:
    """Errors (≤ MAX_ERRORS) as 'path: problem' — never the offending value,
    so feeding them back to the model doesn't repeat answer content."""
    errors: list[str] = []
    _check(value, schema, path, errors)
    return errors[:MAX_ERRORS]


def _check(v: Any, s: dict, path: str, errors: list[str]) -> None:
    if len(errors) >= MAX_ERRORS:
        return
    if "anyOf" in s:
        if not any(not validate(v, sub, path) for sub in s["anyOf"] if isinstance(sub, dict)):
            errors.append(f"{path}: doesn't match any of the allowed shapes")
            return
    types = _types_of(s)
    if types and not any(_type_ok(t, v) for t in types):
        errors.append(f"{path}: expected {' or '.join(types)}, got {_kind(v)}")
        return
    if "const" in s and v != s["const"]:
        errors.append(f"{path}: must be the fixed value given in the schema")
    if "enum" in s and v not in s["enum"]:
        errors.append(f"{path}: must be one of the allowed values ({', '.join(json.dumps(e) for e in s['enum'][:20])})")
    if isinstance(v, str):
        if "minLength" in s and len(v) < s["minLength"]:
            errors.append(f"{path}: text shorter than {s['minLength']} characters")
        if "maxLength" in s and len(v) > s["maxLength"]:
            errors.append(f"{path}: text longer than {s['maxLength']} characters")
        if "format" in s and not _format_ok(s["format"], v):
            errors.append(f"{path}: not a valid {s['format']}")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if "minimum" in s and v < s["minimum"]:
            errors.append(f"{path}: less than the minimum {s['minimum']}")
        if "maximum" in s and v > s["maximum"]:
            errors.append(f"{path}: more than the maximum {s['maximum']}")
    if isinstance(v, list):
        if "minItems" in s and len(v) < s["minItems"]:
            errors.append(f"{path}: fewer than {s['minItems']} items")
        if "maxItems" in s and len(v) > s["maxItems"]:
            errors.append(f"{path}: more than {s['maxItems']} items")
        if isinstance(s.get("items"), dict):
            for i, item in enumerate(v):
                _check(item, s["items"], f"{path}[{i}]", errors)
    if isinstance(v, dict):
        props = s.get("properties") or {}
        for name in s.get("required") or []:
            if name not in v:
                errors.append(f"{path}.{name}: required field is missing")
        if s.get("additionalProperties") is False:
            for name in v:
                if name not in props:
                    errors.append(f"{path}: unexpected field '{name[:50]}'")
        for name, sub in props.items():
            if name in v and isinstance(sub, dict):
                _check(v[name], sub, f"{path}.{name}", errors)


def repair_message(errors: list[str]) -> str:
    return (
        "Your answer didn't match the required output schema:\n"
        + "\n".join(f"- {e}" for e in errors)
        + "\nReply again with ONLY the corrected JSON object — no other text."
    )


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def native_ok(provider: str, model: str, *, has_tools: bool, has_kb: bool) -> bool:
    """Whether to ask the provider to enforce the schema itself."""
    if provider == "anthropic":
        return not has_kb  # structured outputs + citations → 400
    if provider == "google":
        # Function calling together with JSON mode needs Gemini 3+.
        return not has_tools or not model.startswith(("gemini-1", "gemini-2"))
    return provider == "openai"


def native_param(provider: str, schema: dict) -> dict:
    """The provider-specific request fragment (adapters read it)."""
    if provider == "anthropic":
        return {"anthropic": for_anthropic(schema)}
    if provider == "openai":
        s, strict = for_openai(schema)
        return {"openai": s, "strict": strict}
    if provider == "google":
        return {"google": for_gemini(schema)}
    return {}


def copy_schema(schema: dict | None) -> dict | None:
    return copy.deepcopy(schema) if schema else None
