import logging
from typing import Any

import httpx

from app.config import get_settings
from app.tools.base import Tool, ToolResult

logger = logging.getLogger(__name__)
settings = get_settings()

_MAX_CODE_LENGTH = 50_000  # 50KB
_MAX_OUTPUT_LENGTH = 20_000  # 20KB
_ALLOWED_LANGUAGES = ("python", "javascript")
# The sandbox stops a run after 15 s; this leaves room for the round trip.
_REQUEST_TIMEOUT = 25.0
_UNAVAILABLE = "Code execution is unavailable right now. Do the calculation another way, or say it couldn't be run."


class CodeExecuteTool(Tool):
    """Runs the code in the sandbox container (infra/sandbox/server.py) — never
    in this process: agent code here could read the worker's environment and
    reach the network (docs/CORE_CAPABILITIES_ANALYSIS.md C1). No sandbox, no
    run."""

    name = "code_execute"

    parallel_safe = True  # reads only
    description = (
        "Run Python or JavaScript code in a sandbox (standard library only, no network access). "
        "Use for calculations or data processing; print what you need."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "language": {
                "type": "string",
                "enum": list(_ALLOWED_LANGUAGES),
            },
            "code": {
                "type": "string",
                "maxLength": _MAX_CODE_LENGTH,
            },
        },
        "required": ["language", "code"],
    }

    async def _run(
        self,
        language: str,
        code: str,
        **kwargs: Any,
    ) -> str | ToolResult:
        if language not in _ALLOWED_LANGUAGES:
            return f"Error: unsupported language '{language}'. Allowed: {', '.join(_ALLOWED_LANGUAGES)}"

        if len(code) > _MAX_CODE_LENGTH:
            return f"Error: code exceeds {_MAX_CODE_LENGTH // 1000}KB limit"

        try:
            async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT) as client:
                response = await client.post(
                    f"{settings.SANDBOX_URL.rstrip('/')}/run",
                    json={"language": language, "code": code},
                    headers={"Authorization": f"Bearer {settings.SANDBOX_TOKEN}"},
                )
        except httpx.HTTPError as exc:
            logger.warning("code_sandbox_unreachable err=%s", type(exc).__name__)
            return ToolResult(content=_UNAVAILABLE, is_error=True)
        if response.status_code == 503:
            return ToolResult(content="The code sandbox is busy. Try again in a moment.", is_error=True)
        if response.status_code != 200:
            logger.warning("code_sandbox_refused status=%s", response.status_code)
            return ToolResult(content=_UNAVAILABLE, is_error=True)
        try:
            result = response.json()
        except ValueError:
            return ToolResult(content=_UNAVAILABLE, is_error=True)
        return _format(result)


def _format(result: dict) -> str:
    stdout = str(result.get("stdout") or "")
    stderr = str(result.get("stderr") or "")
    lines = []
    if stdout:
        output = stdout[:_MAX_OUTPUT_LENGTH]
        if len(stdout) > _MAX_OUTPUT_LENGTH:
            output += "\n[truncated]"
        lines.append(output)
    if stderr:
        lines.append(f"stderr: {stderr[:_MAX_OUTPUT_LENGTH]}")
    if result.get("timed_out"):
        lines.append("Timed out after 15 seconds")
    elif result.get("exit_code"):
        lines.append(f"exit={result['exit_code']}")
    if not lines:
        return "(no output)"
    return "\n".join(lines)
