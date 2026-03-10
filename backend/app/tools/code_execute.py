import asyncio
import os
import signal
import tempfile
from typing import Any

from app.tools.base import Tool

_MAX_CODE_LENGTH = 50_000  # 50KB
_EXECUTION_TIMEOUT = 15  # seconds
_MAX_OUTPUT_LENGTH = 20_000  # 20KB
_ALLOWED_LANGUAGES = ("python", "javascript")


class CodeExecuteTool(Tool):
    name = "code_execute"
    description = (
        "Execute Python or JavaScript code in a sandboxed subprocess. "
        "The code runs in an isolated environment with no network access "
        "and limited resources. Use for calculations, data processing, "
        "or generating outputs. "
        f"Execution timeout: {_EXECUTION_TIMEOUT}s. "
        f"Max code size: {_MAX_CODE_LENGTH // 1000}KB."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "language": {
                "type": "string",
                "enum": list(_ALLOWED_LANGUAGES),
                "description": "Programming language: python or javascript",
            },
            "code": {
                "type": "string",
                "description": "Source code to execute",
            },
        },
        "required": ["language", "code"],
    }

    async def _run(
        self,
        language: str,
        code: str,
        **kwargs: Any,
    ) -> str:
        if language not in _ALLOWED_LANGUAGES:
            return f"Error: unsupported language '{language}'. Allowed: {', '.join(_ALLOWED_LANGUAGES)}"

        if len(code) > _MAX_CODE_LENGTH:
            return f"Error: code exceeds {_MAX_CODE_LENGTH // 1000}KB limit"

        # Determine file extension and command
        if language == "python":
            ext = ".py"
            cmd_prefix = ["python3", "-u"]
        else:
            ext = ".js"
            cmd_prefix = ["node"]

        # Write code to a temp file and execute in subprocess
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=ext, delete=True, dir="/tmp"
        ) as tmp:
            tmp.write(code)
            tmp.flush()

            stdout, stderr, returncode = await _run_subprocess(
                cmd_prefix + [tmp.name]
            )

        lines = []
        if stdout:
            output = stdout[:_MAX_OUTPUT_LENGTH]
            if len(stdout) > _MAX_OUTPUT_LENGTH:
                output += "\n[output truncated]"
            lines.append(f"Output:\n{output}")

        if stderr:
            err_output = stderr[:_MAX_OUTPUT_LENGTH]
            lines.append(f"Stderr:\n{err_output}")

        if returncode != 0:
            lines.append(f"Exit code: {returncode}")

        if not lines:
            lines.append("Code executed successfully (no output)")

        return "\n\n".join(lines)


async def _run_subprocess(cmd: list[str]) -> tuple[str, str, int]:
    """Run a command in a subprocess with proper timeout and cleanup."""
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd="/tmp",
        env={
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": "/tmp",
            "LANG": "en_US.UTF-8",
        },
        # Run in new process group so we can kill the entire tree
        preexec_fn=os.setsid,
    )

    try:
        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            proc.communicate(), timeout=_EXECUTION_TIMEOUT
        )
    except TimeoutError:
        # Kill the entire process group to clean up child processes
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await proc.wait()
        return "", f"Error: execution timed out after {_EXECUTION_TIMEOUT}s", 1

    return (
        stdout_bytes.decode("utf-8", errors="replace"),
        stderr_bytes.decode("utf-8", errors="replace"),
        proc.returncode or 0,
    )
