import csv
import io
import logging
import os
import re
from typing import Any

from app.tools.base import Tool, ToolResult

logger = logging.getLogger(__name__)

_SAFE_FILENAME_RE = re.compile(r"[^\w\-. ]")
_ALLOWED_FORMATS = ("text", "markdown", "csv")

_FORMAT_EXTENSIONS = {"text": ".txt", "markdown": ".md", "csv": ".csv"}
_FORMAT_CONTENT_TYPES = {
    "text": "text/plain",
    "markdown": "text/markdown",
    "csv": "text/csv",
}


class FileCreateTool(Tool):
    name = "file_create"
    description = "Create a downloadable text, markdown, or CSV file."
    input_schema = {
        "type": "object",
        "properties": {
            "filename": {
                "type": "string",
            },
            "content": {
                "type": "string",
            },
            "format": {
                "type": "string",
                "enum": list(_ALLOWED_FORMATS),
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
    ) -> ToolResult:
        if format not in _ALLOWED_FORMATS:
            return ToolResult(
                content=f"Error: unsupported format '{format}'. Allowed: {', '.join(_ALLOWED_FORMATS)}",
                is_error=True,
            )

        safe_name = _SAFE_FILENAME_RE.sub("_", filename)
        if not safe_name:
            safe_name = "file"

        # Ensure correct extension
        _, ext = os.path.splitext(safe_name)
        expected_ext = _FORMAT_EXTENSIONS[format]
        if ext.lower() != expected_ext:
            safe_name = f"{safe_name}{expected_ext}"

        # Validate CSV content
        if format == "csv":
            try:
                reader = csv.reader(io.StringIO(content))
                rows = list(reader)
            except Exception as exc:
                return ToolResult(
                    content=f"Error: invalid CSV content — {exc}",
                    is_error=True,
                )

        # Save to disk if run context is available
        attachment = None
        if self._run_id and self._user_id:
            attachment = await self._save_to_disk(safe_name, content, format)

        if format == "csv":
            summary = f"{safe_name}: {len(rows)} rows x {len(rows[0]) if rows else 0} cols"
        else:
            lines = content.count("\n") + 1
            summary = f"{safe_name}: {lines} lines"

        if attachment:
            summary += " (downloadable)"

        # Short preview helps the LLM confirm structure without re-echoing the
        # whole file (which it just generated anyway).
        preview = content[:200]
        if len(content) > 200:
            preview += "…"

        return ToolResult(
            content=f"{summary}\n{preview}",
            metadata={"attachment": attachment} if attachment else {},
        )

    async def _save_to_disk(self, filename: str, content: str, format: str) -> dict[str, Any] | None:
        """Store the file via the configured backend (local / S3) and return
        attachment metadata."""
        try:
            from app.utils.storage import save_generated_file
            return await save_generated_file(
                self._user_id, self._run_id, filename, content.encode("utf-8"),
                _FORMAT_CONTENT_TYPES.get(format, "text/plain"),
            )
        except Exception:
            logger.warning("file_create_save_failed run=%s", self._run_id, exc_info=True)
            return None
