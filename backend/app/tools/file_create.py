import csv
import io
import re
from typing import Any

from app.tools.base import Tool

_SAFE_FILENAME_RE = re.compile(r"[^\w\-. ]")
_ALLOWED_FORMATS = ("text", "markdown", "csv")


class FileCreateTool(Tool):
    name = "file_create"
    description = (
        "Create a text, markdown, or CSV file. "
        "Returns the file content so it can be included in the run result or passed to other tools."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "filename": {
                "type": "string",
                "description": "File name (e.g. 'report.md', 'data.csv')",
            },
            "content": {
                "type": "string",
                "description": "File content",
            },
            "format": {
                "type": "string",
                "enum": list(_ALLOWED_FORMATS),
                "description": "File format: text, markdown, or csv",
            },
        },
        "required": ["filename", "content", "format"],
    }

    async def _run(
        self,
        filename: str,
        content: str,
        format: str = "text",
        **kwargs: Any,
    ) -> str:
        if format not in _ALLOWED_FORMATS:
            return f"Error: unsupported format '{format}'. Allowed: {', '.join(_ALLOWED_FORMATS)}"

        safe_name = _SAFE_FILENAME_RE.sub("_", filename)

        if format == "csv":
            try:
                reader = csv.reader(io.StringIO(content))
                rows = list(reader)
            except Exception as exc:
                return f"Error: invalid CSV content — {exc}"
            return (
                f"File '{safe_name}' ({format}) — {len(rows)} rows, "
                f"{len(rows[0]) if rows else 0} columns.\n\n"
                f"```csv\n{content}\n```"
            )

        return f"File '{safe_name}' ({format}).\n\n```{format}\n{content}\n```"
