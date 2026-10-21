"""Safe variable substitution for prompt-library templates.

Design constraints:
- NEVER use a Turing-complete template engine (Jinja2, Mako, etc.). Public
  templates from the marketplace would otherwise allow SSTI → RCE. We accept
  ONLY ``{{name}}`` lookups against a declared schema.
- Substitution is single-pass: a variable value is treated as opaque text and
  any ``{{...}}`` it contains is left as-is. Recursive expansion would let a
  malicious caller smuggle injection past the SECRET_ reserved-name check.
- Render is pure, synchronous, and dependency-free — safe to call from any
  context (engine hot path, API preview, tests).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")
_MAX_VAR_VALUE_LEN = 5000
_CHARS_PER_TOKEN = 4


class PromptRenderError(Exception):
    """Raised when render input fails validation."""

    def __init__(self, code: str, message: str, variable: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        # The variable it is about, when one (missing, too long).
        self.variable = variable


def render_prompt(
    content: str,
    variables: list[dict[str, Any]] | None,
    values: Mapping[str, str] | None,
) -> str:
    """Substitute ``{{name}}`` placeholders in *content* using *values*.

    The variable schema in *variables* drives required/default handling.
    Unknown supplied keys, undeclared placeholders, and missing required
    values all raise :class:`PromptRenderError` (HTTP 422).
    """
    variables = variables or []
    values = values or {}

    declared: dict[str, dict[str, Any]] = {}
    for spec in variables:
        name = spec.get("name")
        if not name:
            raise PromptRenderError("INVALID_VARIABLE_SCHEMA", "Variable schema missing 'name'")
        declared[name] = spec

    unknown = set(values) - set(declared)
    if unknown:
        raise PromptRenderError(
            "UNKNOWN_VARIABLES",
            f"Unknown variables: {sorted(unknown)}",
        )

    resolved: dict[str, str] = {}
    for name, spec in declared.items():
        if name in values:
            val = str(values[name])
        elif spec.get("default") is not None:
            val = str(spec["default"])
        elif spec.get("required"):
            raise PromptRenderError(
                "MISSING_REQUIRED_VARIABLE",
                f"Missing required variable: {name}",
                variable=name,
            )
        else:
            val = ""
        options = spec.get("options") if spec.get("type") == "choice" else None
        if options and name in values and val not in options:
            raise PromptRenderError(
                "VALUE_NOT_AN_OPTION",
                f"'{name}' must be one of: {', '.join(options)}",
                variable=name,
            )
        if len(val) > _MAX_VAR_VALUE_LEN:
            raise PromptRenderError(
                "VALUE_TOO_LONG",
                f"Variable '{name}' value exceeds {_MAX_VAR_VALUE_LEN} chars",
                variable=name,
            )
        resolved[name] = val

    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in resolved:
            raise PromptRenderError(
                "UNDECLARED_PLACEHOLDER",
                f"Placeholder {{{{ {name} }}}} is not declared in variables",
            )
        return resolved[name]

    return _VAR_RE.sub(_replace, content)


def extract_placeholders(content: str) -> list[str]:
    """Return the ordered, de-duplicated list of ``{{name}}`` references."""
    seen: dict[str, None] = {}
    for match in _VAR_RE.finditer(content):
        seen.setdefault(match.group(1), None)
    return list(seen)


def estimate_tokens(content: str) -> int:
    """Conservative ~4-chars/token estimate, matching engine._estimate_tokens."""
    return len(content) // _CHARS_PER_TOKEN + 1


def content_hash(content: str, variables: list[dict[str, Any]] | None = None) -> str:
    """SHA-256 of a version: its text and its variables — so a change to the
    variables alone (a new default, a field made required) is a new version."""
    import hashlib
    import json
    # The same variables hash the same however they were saved: a version from
    # before variable types (no "type", "options", "example") equals one saved
    # now with those at their defaults.
    norm = [{k: v for k, v in var.items() if v is not None and not (k == "type" and v == "text")}
            for var in variables or []]
    payload = content if not norm else content + "\x00" + json.dumps(
        norm, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def contains_secret_reference(content: str) -> bool:
    """True if *content* references any ``{{SECRET_*}}`` placeholder.

    Used as a guardrail before publishing a prompt to the public marketplace:
    a secret reference makes sense only inside the author's own org and would
    silently fail (or worse, expose intent) once shared.
    """
    return any(name.upper().startswith("SECRET_") for name in extract_placeholders(content))
