"""Dry-run stand-ins for tools with side effects.

Auto-Optimize re-runs an agent's past tasks several times to compare prompts.
Only tools that just read run for real there; every other tool keeps its name,
description and schema (the model sees the same tool set, so the comparison
is fair) but returns a stub instead of sending, writing or paying. An
allowlist, not a denylist: a new built-in, MCP or custom tool is a dry run
until it's listed here.
"""

from __future__ import annotations

from typing import Any

from app.tools.base import Tool, ToolResult

READ_ONLY_TOOLS = frozenset({
    "web_search", "web_scrape", "calculator", "json_transform", "regex_tool", "pdf_read",
    "code_execute",  # sandboxed, no side effects outside the sandbox
    "search_knowledge", "read_document",
    # Notes shared inside the run's own delegation tree: nothing leaves it.
    "read_shared_state", "write_shared_state",
})


class DryRunTool(Tool):
    def __init__(self, tool: Tool) -> None:
        self.name = tool.name
        self.description = tool.description
        self.input_schema = tool.input_schema
        self._wrapped = tool

    def __getattr__(self, item: str) -> Any:
        # Provider schema helpers and context setters of the real tool.
        return getattr(self._wrapped, item)

    async def _run(self, **kwargs: Any) -> ToolResult:
        return ToolResult(
            content=(f"[dry run] '{self.name}' was not executed (test run). "
                     "Assume it succeeded and continue as you normally would."),
            metadata={"dry_run": True},
        )


def dry_run(tools: list[Tool]) -> list[Tool]:
    return [t if t.name in READ_ONLY_TOOLS else DryRunTool(t) for t in tools]
