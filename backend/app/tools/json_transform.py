import json
from typing import Any

from app.tools.base import Tool

_MAX_INPUT_BYTES = 200_000  # 200KB


class JsonTransformTool(Tool):
    name = "json_transform"
    parallel_safe = True  # reads only
    description = "Transform JSON: extract value by dot-path, filter arrays, list keys, or pretty-print."
    input_schema = {
        "type": "object",
        "properties": {
            "data": {
                "type": "string",
            },
            "operation": {
                "type": "string",
                "enum": ["extract", "filter", "keys", "pretty"],
            },
            "path": {
                "type": "string",
                "description": "Dot-path for extract",
            },
            "filter_key": {
                "type": "string",
            },
            "filter_value": {
                "type": "string",
            },
        },
        "required": ["data", "operation"],
    }

    async def _run(
        self,
        data: str,
        operation: str,
        path: str | None = None,
        filter_key: str | None = None,
        filter_value: str | None = None,
        **kwargs: Any,
    ) -> str:
        if len(data.encode("utf-8", errors="replace")) > _MAX_INPUT_BYTES:
            raise ValueError(f"Input JSON exceeds {_MAX_INPUT_BYTES // 1024}KB limit")

        try:
            obj = json.loads(data)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON: {exc}") from exc

        # Pretty stays indented (it's the explicit "make readable" op).
        # All others use compact JSON to save tokens.
        if operation == "pretty":
            return json.dumps(obj, indent=2, ensure_ascii=False)

        if operation == "keys":
            if not isinstance(obj, dict):
                raise ValueError("'keys' requires a JSON object, got " + type(obj).__name__)
            return ", ".join(str(k) for k in obj.keys())

        if operation == "extract":
            if not path:
                raise ValueError("'extract' requires a 'path' parameter")
            current: Any = obj
            for part in path.split("."):
                if isinstance(current, list):
                    try:
                        current = current[int(part)]
                    except (ValueError, IndexError) as exc:
                        raise ValueError(f"Path '{path}' — invalid array index '{part}': {exc}") from exc
                elif isinstance(current, dict):
                    if part not in current:
                        raise ValueError(f"Path '{path}' — key '{part}' not found. Available: {', '.join(current.keys())}")
                    current = current[part]
                else:
                    raise ValueError(f"Path '{path}' — cannot traverse into {type(current).__name__} at '{part}'")
            if isinstance(current, (dict, list)):
                return json.dumps(current, separators=(",", ":"), ensure_ascii=False)
            return str(current)

        if operation == "filter":
            if not isinstance(obj, list):
                raise ValueError("'filter' requires a JSON array at root")
            if not filter_key:
                raise ValueError("'filter' requires 'filter_key' parameter")
            matched = [
                item for item in obj
                if isinstance(item, dict) and str(item.get(filter_key, "")) == str(filter_value or "")
            ]
            return f"{len(matched)}/{len(obj)}:\n{json.dumps(matched, separators=(',', ':'), ensure_ascii=False)}"

        raise ValueError(f"Unknown operation: '{operation}'")
