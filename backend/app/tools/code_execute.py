import asyncio
import logging
import os
import resource
import signal
import tempfile
from typing import Any

from app.tools.base import Tool

logger = logging.getLogger(__name__)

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
                await asyncio.to_thread(os.unlink, tmp_path)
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
    def _preexec() -> None:
        """Set up sandboxed child process with resource limits."""
        os.setsid()
        # 256MB memory limit
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
        # 15s CPU time limit
        resource.setrlimit(resource.RLIMIT_CPU, (15, 15))
        # Max 50 child processes (prevent fork bomb)
        resource.setrlimit(resource.RLIMIT_NPROC, (50, 50))
        # 10MB max file write size
        resource.setrlimit(resource.RLIMIT_FSIZE, (10 * 1024 * 1024, 10 * 1024 * 1024))

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd="/tmp",
        env={
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": "/tmp",
            "LANG": "en_US.UTF-8",
            "TMPDIR": "/tmp",
        },
        preexec_fn=_preexec,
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
        logger.warning("code_execute_timeout cmd=%s timeout=%ds", cmd[0], _EXECUTION_TIMEOUT)
        return "", f"Error: execution timed out after {_EXECUTION_TIMEOUT}s", 1

    return (
        stdout_bytes.decode("utf-8", errors="replace"),
        stderr_bytes.decode("utf-8", errors="replace"),
        proc.returncode or 0,
    )
