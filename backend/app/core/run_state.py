"""Engine snapshots for runs paused on a human approval.

When a tool call needs approval and the run is allowed to suspend, the engine
raises EngineSuspended carrying a JSON-safe snapshot of everything needed to
continue: the conversation sent to the model, accounting totals, the step in
progress (with the tool calls already executed) and the call awaiting the
decision. The worker stores it in Run.resume_state and frees itself; a later
task resumes from it.

Fidelity matters: the resumed request must be byte-identical to what the
provider saw before the pause — otherwise the prompt cache misses and, on
Claude 5.x models, replayed thinking blocks are rejected ("preserved
thinking"). So SDK objects are dumped exactly the way each SDK serializes them
on the wire, and the system prompt / tool set are frozen in the snapshot.
"""

from __future__ import annotations

import json
from typing import Any

SNAPSHOT_VERSION = 1

# Upper bound for a stored snapshot. Image attachments travel base64-encoded
# inside the conversation, so a few large images can make it big; above this
# the run falls back to waiting inline (the pre-snapshot behaviour) instead of
# writing an oversized JSONB row.
MAX_SNAPSHOT_BYTES = 20 * 1024 * 1024

_GEMINI_PART_KEY = "__gemini_part__"


class SnapshotError(Exception):
    """The conversation can't be captured faithfully (or is too large)."""


class EngineSuspended(Exception):
    """Raised by AgentEngine.run to pause the run on an approval.

    The caller must persist ``state`` and create the ApprovalRequest described
    by ``approval`` (with ``approval["id"]`` as its primary key) in the same
    transaction that marks the run WAITING_APPROVAL.
    """

    def __init__(self, state: dict[str, Any], approval: dict[str, Any]) -> None:
        super().__init__(f"run suspended awaiting approval {approval.get('id')}")
        self.state = state
        self.approval = approval


def _dump_sdk_block(block: Any) -> dict:
    """Serialize an SDK content object the way its SDK puts it on the wire."""
    from google.genai import types as gtypes

    if isinstance(block, gtypes.Part):
        # google-genai: exclude_none; JSON mode base64-encodes thought_signature
        # bytes, which model_validate restores exactly.
        return {_GEMINI_PART_KEY: block.model_dump(mode="json", exclude_none=True)}
    if hasattr(block, "model_dump"):
        # anthropic SDK 1.x (_utils/_json.openapi_model_dump): model_dump(
        # exclude_unset=True, mode="json", by_alias=True, exclude=__api_exclude__)
        # — mirror it so the replayed block (incl. thinking signatures) is
        # identical to what the SDK sent originally.
        return block.model_dump(
            mode="json", exclude_unset=True, by_alias=True,
            exclude=getattr(block, "__api_exclude__", None),
        )
    raise SnapshotError(f"unsupported content object: {type(block).__name__}")


def _dump_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _dump_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_dump_value(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return _dump_sdk_block(value)


def _load_value(value: Any) -> Any:
    if isinstance(value, dict):
        if _GEMINI_PART_KEY in value and len(value) == 1:
            from google.genai import types as gtypes
            return gtypes.Part.model_validate(value[_GEMINI_PART_KEY])
        return {k: _load_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_load_value(v) for v in value]
    return value


def dump_messages(messages: list[dict]) -> list[dict]:
    """Return a JSON-safe copy of an engine conversation. Raises SnapshotError."""
    return _dump_value(messages)


def load_messages(data: list[dict]) -> list[dict]:
    """Inverse of dump_messages. Anthropic blocks come back as plain dicts,
    which the SDK sends unchanged; Gemini parts come back as types.Part."""
    return _load_value(data)


def check_size(state: dict[str, Any]) -> None:
    """Raise SnapshotError if the state isn't JSON-serializable or is too big."""
    try:
        encoded = json.dumps(state, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise SnapshotError(f"snapshot not JSON-serializable: {exc}") from exc
    if len(encoded.encode("utf-8")) > MAX_SNAPSHOT_BYTES:
        raise SnapshotError("snapshot exceeds MAX_SNAPSHOT_BYTES")
    # PostgreSQL JSONB rejects the NUL character; a tool result scraped from
    # binary content can contain one.
    if "\\u0000" in encoded:
        raise SnapshotError("snapshot contains a NUL character (not storable in JSONB)")
