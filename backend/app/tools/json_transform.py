import json
from typing import Any

from app.tools.base import Tool

_MAX_INPUT_BYTES = 200_000  # 200KB


class JsonTransformTool(Tool):
    name = "json_transform"
    description = (
        "Parse and transform JSON data. Supports extracting values by dot-notation path "
        "(e.g. 'user.address.city' or 'results.0.title'), filtering arrays by field value, "
        "listing top-level keys, or pretty-printing. "
        "Use to process JSON responses from http_request or web APIs."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "data": {
                "type": "string",
                "description": "JSON string to process",
            },
            "operation": {
                "type": "string",
                "enum": ["extract", "filter", "keys", "pretty"],
                "description": (
                    "'extract' gets a value by dot-path, "
                    "'filter' selects array items where a field matches a value, "
                    "'keys' lists top-level keys, "
                    "'pretty' formats JSON for readability"
                ),
            },
            "path": {
                "type": "string",
                "description": "For 'extract': dot-notation path like 'user.address.city' or 'results.0.title'",
            },
            "filter_key": {
                "type": "string",
                "description": "For 'filter': the field name to match on, e.g. 'status'",
            },
            "filter_value": {
                "type": "string",
                "description": "For 'filter': the value to match, e.g. 'active'",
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

        if operation == "pretty":
            return json.dumps(obj, indent=2, ensure_ascii=False)

        if operation == "keys":
            if not isinstance(obj, dict):
                raise ValueError("'keys' requires a JSON object, got " + type(obj).__name__)
            keys = list(obj.keys())
            return f"Top-level keys ({len(keys)}): {', '.join(str(k) for k in keys)}"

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
                return json.dumps(current, indent=2, ensure_ascii=False)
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
            return f"Filtered {len(matched)}/{len(obj)} items:\n{json.dumps(matched, indent=2, ensure_ascii=False)}"

        raise ValueError(f"Unknown operation: '{operation}'")
