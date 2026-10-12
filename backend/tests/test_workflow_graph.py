"""The workflow graph module (LangGraph): what importing it must guarantee."""

import os
import subprocess
import sys
from pathlib import Path


def test_langgraph_never_reports_to_langsmith_on_its_own():
    """LANGSMITH_TRACING in the worker's environment must not make LangGraph
    send workflow state (users' step results) through the LangSmith SDK."""
    backend = Path(__file__).resolve().parents[1]
    code = (
        "from langsmith import utils\n"
        "assert utils.tracing_is_enabled() is True  # what the environment asks for\n"
        "import app.workers.workflow_runner\n"
        "assert utils.tracing_is_enabled() is False, 'LangSmith SDK tracing is on'\n"
    )
    asked = dict.fromkeys(
        ("LANGSMITH_TRACING_V2", "LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING"), "true")
    env = {**os.environ, **asked, "LANGSMITH_API_KEY": "lsv2_test", "LANGGRAPH_LANGSMITH_TRACING": "false",
           "SENTRY_DSN": ""}
    done = subprocess.run([sys.executable, "-c", code], cwd=backend, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-800:]
