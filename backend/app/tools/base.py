import asyncio
import logging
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

    # May run at the same time as the other calls of the model's turn
    # (engine/tool_executor.py). Only for a tool that just reads — or that, like
    # delegation, guards its own shared limits — and keeps no per-call state
    # on the instance. Off by default: a new tool runs alone, in order.
    parallel_safe: bool = False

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

    async def _saved_secret(self, name: str) -> str | None:
        """A secret saved in Settings → Secrets, of the run's scope (core/org_scope:
        an organization's agent its organization's, a personal agent its
        owner's) — so a credential reaches the tool without passing through
        the model (docs/CORE_CAPABILITIES_ANALYSIS.md C2). None when there's
        no such active secret or no run."""
        if not self._user_id or not name:
            return None
        from sqlalchemy import select

        from app.core.database import AsyncSessionFactory
        from app.core.org_scope import Scope, usable
        from app.models.secret import Secret
        from app.utils.crypto import decrypt_api_key_async

        async with AsyncSessionFactory() as db:
            blob = (await db.execute(select(Secret.encrypted_value).where(
                Secret.name == name, Secret.is_active.is_(True),
                usable(Secret, Scope(self._user_id, self._org_id))).limit(1))).scalar_one_or_none()
        if blob is None:
            return None
        try:
            return await decrypt_api_key_async(blob)
        except Exception:
            logging.getLogger(__name__).warning("tool_secret_decrypt_failed tool=%s", self.name)
            return None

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
