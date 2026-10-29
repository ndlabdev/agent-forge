"""Code sandbox for the code_execute tool (docs/CORE_CAPABILITIES_ANALYSIS.md C1).

Runs a snippet of Python or JavaScript and returns what it printed. Agent code
used to run inside the worker, where it could read the worker's environment
(signing keys, the database URL, provider keys) and reach the Internet. Here:

- the container holds no app config or secrets — only SANDBOX_TOKEN, which
  lets a caller run code here and nothing else;
- it sits on an internal docker network with no route out;
- each run gets its own user id and a private directory (0700), so a run
  can't read this server's environment or another run's files;
- CPU, memory, processes, file size and wall time are limited per run;
- the root filesystem is read-only (compose), /tmp is a small tmpfs.

stdlib only. POST /run {"language": "python"|"javascript", "code": "..."}
with "Authorization: Bearer <SANDBOX_TOKEN>" → {"stdout", "stderr",
"exit_code", "timed_out"}. GET /health → 200.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import queue
import shutil
import signal
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

logger = logging.getLogger("sandbox")

TOKEN = os.environ.get("SANDBOX_TOKEN", "")
PORT = int(os.environ.get("SANDBOX_PORT", "8080"))
MAX_BODY = 64 * 1024
MAX_CODE = 50_000
MAX_OUTPUT = 20_000
WALL_SECONDS = 15
CPU_SECONDS = 15
MEMORY_BYTES = 512 * 1024 * 1024  # V8 reserves address space up front; Python needs far less
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_PROCESSES = 32
CONCURRENCY = int(os.environ.get("SANDBOX_CONCURRENCY", "4"))
COMMANDS = {
    # -I: isolated (no user site, no env vars, no script dir on the path); code from stdin.
    "python": ["python3", "-I", "-u", "-"],
    "javascript": ["node", "--max-old-space-size=256", "-"],
}

# A distinct, otherwise unused uid per concurrent run.
_uids: queue.Queue[int] = queue.Queue()
for _n in range(CONCURRENCY):
    _uids.put(20000 + _n)


# Limits set by prlimit(1) after the switch to the run's uid — not in a
# preexec_fn, which isn't safe in this threaded server.
LIMITS = ["prlimit", f"--as={MEMORY_BYTES}", f"--cpu={CPU_SECONDS}", f"--nproc={MAX_PROCESSES}",
          f"--fsize={MAX_FILE_BYTES}", "--core=0", "--"]


def run(language: str, code: str) -> dict:
    uid = _uids.get_nowait()  # the handler admits at most CONCURRENCY runs
    workdir = tempfile.mkdtemp(prefix="run-", dir="/tmp")
    try:
        os.chown(workdir, uid, uid)
        os.chmod(workdir, 0o700)
        proc = subprocess.Popen(
            LIMITS + COMMANDS[language],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=workdir,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": workdir, "TMPDIR": workdir, "LANG": "C.UTF-8"},
            user=uid, group=uid, extra_groups=[], process_group=0,
        )
        timed_out = False
        try:
            out, err = proc.communicate(code.encode("utf-8"), timeout=WALL_SECONDS)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            out, err = proc.communicate()
        # Anything it left running under its uid (a daemonised child) goes too.
        subprocess.run(["pkill", "-KILL", "-u", str(uid)], check=False)
        return {
            "stdout": out.decode("utf-8", "replace")[:MAX_OUTPUT],
            "stderr": err.decode("utf-8", "replace")[:MAX_OUTPUT],
            "exit_code": proc.returncode,
            "timed_out": timed_out,
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        _uids.put(uid)


_slots = threading.BoundedSemaphore(CONCURRENCY)


class Handler(BaseHTTPRequestHandler):
    server_version = "sandbox"

    def _send(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/run":
            return self._send(404, {"error": "not found"})
        auth = self.headers.get("Authorization", "")
        if not TOKEN or not hmac.compare_digest(auth.encode(), f"Bearer {TOKEN}".encode()):
            return self._send(401, {"error": "unauthorized"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            return self._send(413, {"error": "body too large"})
        try:
            body = json.loads(self.rfile.read(length))
            language, code = body["language"], body["code"]
        except (ValueError, KeyError, TypeError):
            return self._send(400, {"error": "bad request"})
        if language not in COMMANDS or not isinstance(code, str) or len(code) > MAX_CODE:
            return self._send(400, {"error": "bad request"})
        if not _slots.acquire(blocking=False):
            return self._send(503, {"error": "busy"})
        try:
            self._send(200, run(language, code))
        except Exception:
            logger.exception("run_failed")
            self._send(500, {"error": "run failed"})
        finally:
            _slots.release()

    def log_message(self, fmt: str, *args) -> None:
        logger.info("%s %s", self.address_string(), fmt % args)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if not TOKEN:
        raise SystemExit("SANDBOX_TOKEN is not set")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
