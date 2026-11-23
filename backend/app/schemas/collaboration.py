from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

# Agent ids are UUID strings; cap length defensively.
AgentIdStr = Annotated[str, Field(min_length=1, max_length=64)]

# Allowlist size cap (how many distinct agents a coordinator may call). This is
# separate from the runtime MAX_CHILD_RUNS cap (how many runs actually execute).
MAX_ALLOWED_AGENTS = 20


class CollaborationConfigUpdate(BaseModel):
    """Coordinator configuration for agent-to-agent delegation.

    Pydantic enforces shape only. Cross-entity rules (target agents exist, belong
    to the caller, are not self, and don't have approval enabled) are validated at
    the API layer where a DB session is available.
    """

    enabled: bool = False
    allowed_agent_ids: list[AgentIdStr] = Field(default_factory=list, max_length=MAX_ALLOWED_AGENTS)
    # The delegation-tool pattern (the coordinator decides whom to call). The
    # stored name predates parallel calls: calls of one turn now run side by
    # side (docs/features/multi-agent.md). Kept for saved configs; a "debate"
    # pattern is deliberately not offered (same doc, §4).
    pattern: Literal["sequential"] = "sequential"

    @field_validator("allowed_agent_ids")
    @classmethod
    def dedupe_ids(cls, v: list[str]) -> list[str]:
        # Preserve order, drop duplicates.
        seen: set[str] = set()
        out: list[str] = []
        for item in v:
            if item not in seen:
                seen.add(item)
                out.append(item)
        return out

    @model_validator(mode="after")
    def enabled_requires_targets(self) -> "CollaborationConfigUpdate":
        if self.enabled and not self.allowed_agent_ids:
            raise ValueError("collaboration requires at least one allowed agent when enabled")
        return self
