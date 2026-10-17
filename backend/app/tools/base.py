import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

MAX_OUTPUT_BYTES = 10 * 1024  # 10KB per tool result
TOOL_TIMEOUT_SECONDS = 30


@dataclass
class ToolResult:
    content: str
    is_error: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


class Tool(ABC):
    name: str
    description: str
    input_schema: dict

    # Per-tool wall-clock budget. Most tools use the default; a tool that wraps a
    # heavier operation (e.g. delegating to a full agent run) overrides this.
    timeout_seconds: int = TOOL_TIMEOUT_SECONDS

    # Run context — set by engine before execution. _org_id: the organization
    # whose resources (secrets…) the run may use — its agent's, or None for a
    # personal agent (core/org_scope).
    _run_id: str | None = None
    _user_id: str | None = None
    _org_id: str | None = None

    def set_run_context(self, run_id: str, user_id: str, org_id: str | None = None) -> None:
        self._run_id = run_id
        self._user_id = user_id
        self._org_id = org_id

    async def execute(self, **kwargs: Any) -> ToolResult:
        """Run tool with timeout + output size limit. Never raises."""
        try:
            raw = await asyncio.wait_for(self._run(**kwargs), timeout=self.timeout_seconds)

            # Tools may return a full ToolResult (with metadata) or a plain string
            if isinstance(raw, ToolResult):
                return raw

            # Truncate oversized string output
            encoded = raw.encode("utf-8")
            if len(encoded) > MAX_OUTPUT_BYTES:
                raw = encoded[:MAX_OUTPUT_BYTES].decode("utf-8", errors="ignore")
                raw += f"\n\n[output truncated — exceeded {MAX_OUTPUT_BYTES // 1024}KB limit]"

            return ToolResult(content=raw)

        except TimeoutError:
            return ToolResult(
                content=f"Tool '{self.name}' timed out after {self.timeout_seconds}s",
                is_error=True,
            )
        except Exception as exc:
            return ToolResult(content=f"Tool '{self.name}' error: {exc!s}"[:500], is_error=True)

    @abstractmethod
    async def _run(self, **kwargs: Any) -> str | ToolResult:
        pass

    def to_anthropic_schema(self) -> dict:
        """Format tool definition for Anthropic API."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }
