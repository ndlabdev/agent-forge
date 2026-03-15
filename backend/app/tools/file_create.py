import asyncio
import csv
import io
import logging
import os
import re
import uuid
from pathlib import Path
from typing import Any

import aiofiles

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

        # Build response text
        if format == "csv":
            summary = (
                f"File '{safe_name}' created ({len(rows)} rows, "
                f"{len(rows[0]) if rows else 0} columns)."
            )
        else:
            lines = content.count("\n") + 1
            summary = f"File '{safe_name}' created ({lines} lines)."

        if attachment:
            summary += " File is available for download."

        # Preview first 500 chars for the LLM
        preview = content[:500]
        if len(content) > 500:
            preview += "\n...(truncated)"

        result_text = f"{summary}\n\n```{format}\n{preview}\n```"

        return ToolResult(
            content=result_text,
            metadata={"attachment": attachment} if attachment else {},
        )

    async def _save_to_disk(self, filename: str, content: str, format: str) -> dict[str, Any] | None:
        """Save file to disk and return attachment metadata dict."""
        try:
            from app.config import get_settings
            settings = get_settings()

            file_id = uuid.uuid4().hex[:12]
            storage_name = f"{file_id}_{filename}"

            dir_path = Path(settings.UPLOAD_DIR) / self._user_id / self._run_id
            await asyncio.to_thread(dir_path.mkdir, parents=True, exist_ok=True)
            file_path = dir_path / storage_name

            encoded = content.encode("utf-8")
            async with aiofiles.open(file_path, "wb") as f:
                await f.write(encoded)

            content_type = _FORMAT_CONTENT_TYPES.get(format, "text/plain")
            relative_path = f"{self._user_id}/{self._run_id}/{storage_name}"

            return {
                "id": file_id,
                "filename": filename,
                "content_type": content_type,
                "size": len(encoded),
                "storage_path": relative_path,
                "source": "tool",
            }
        except Exception:
            logger.warning("file_create_save_failed run=%s", self._run_id, exc_info=True)
            return None
