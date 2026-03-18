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
    description = "Run Python or JavaScript code in a sandbox. Use for calculations or data processing."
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
        def _write_temp() -> str:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=ext, delete=False, dir="/tmp"
            ) as tmp:
                tmp.write(code)
                tmp.flush()
                return tmp.name

        tmp_path = await asyncio.to_thread(_write_temp)
        try:
            stdout, stderr, returncode = await _run_subprocess(
                cmd_prefix + [tmp_path]
            )
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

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
