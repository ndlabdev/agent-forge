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

    async def execute(self, **kwargs: Any) -> ToolResult:
        """Run tool with timeout + output size limit. Never raises."""
        try:
            result = await asyncio.wait_for(self._run(**kwargs), timeout=TOOL_TIMEOUT_SECONDS)

            # Truncate oversized output
            encoded = result.encode("utf-8")
            if len(encoded) > MAX_OUTPUT_BYTES:
                result = encoded[:MAX_OUTPUT_BYTES].decode("utf-8", errors="ignore")
                result += f"\n\n[output truncated — exceeded {MAX_OUTPUT_BYTES // 1024}KB limit]"

            return ToolResult(content=result)

        except TimeoutError:
            return ToolResult(
                content=f"Tool '{self.name}' timed out after {TOOL_TIMEOUT_SECONDS}s",
                is_error=True,
            )
        except Exception as exc:
            return ToolResult(content=f"Tool '{self.name}' error: {exc!s}"[:500], is_error=True)

    @abstractmethod
    async def _run(self, **kwargs: Any) -> str:
        pass

    def to_anthropic_schema(self) -> dict:
        """Format tool definition for Anthropic API."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }
