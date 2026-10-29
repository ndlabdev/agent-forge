"""Official listings: one YAML file each in app/gallery/official
(docs/MARKETPLACE_PLAN.md MK1).

A file is checked in full before anything is synced. What an install makes
(the agent or prompt), what it needs and its eval cases are stored exactly as
written, so a change shows in review and makes a new version; the schemas
below only check them.
"""

from __future__ import annotations

import hashlib
import json
import re
import datetime as dt
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.listing import CATEGORIES, ListingKind

OFFICIAL_DIR = Path(__file__).parent / "official"
SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
SECRET_NAME_PATTERN = r"^[A-Z][A-Z0-9_]{1,99}$"


class Example(BaseModel):
    """A real run of this version: what was asked, what came back, on which model and when."""
    model_config = ConfigDict(extra="forbid")
    input: str = Field(min_length=1, max_length=10_000)
    output: str = Field(min_length=1, max_length=20_000)
    model: str = Field(min_length=1, max_length=100)
    date: dt.date
    # How it was run, when that matters ("with a sample help center as its knowledge base").
    note: str | None = Field(default=None, max_length=300)


class Tested(BaseModel):
    """The listing's own tests, run on this version: how many passed, on which model and when."""
    model_config = ConfigDict(extra="forbid")
    passed: int = Field(ge=0)
    total: int = Field(ge=1)
    model: str = Field(min_length=1, max_length=100)
    date: dt.date

    @model_validator(mode="after")
    def passed_fits(self):
        if self.passed > self.total:
            raise ValueError("passed can't exceed total")
        return self


class Requirements(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Secrets its tools use as {{NAME}} (Settings → Secrets).
    secrets: list[str] = Field(default_factory=list, max_length=10)
    # What knowledge base it expects, in words ("Your help-center articles").
    knowledge: str | None = Field(default=None, max_length=300)
    note: str | None = Field(default=None, max_length=500)
    # Apps it works with (tools/mcp/directory.yaml keys): connected in the
    # space, their tools that are on join the installed agent (docs/CONNECTIONS_PLAN.md CN3).
    apps: list[str] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def secret_names(self):
        bad = [s for s in self.secrets if not re.match(SECRET_NAME_PATTERN, s)]
        if bad:
            raise ValueError(f"secret names are UPPER_SNAKE_CASE: {bad}")
        from app.tools.mcp.directory import entry
        unknown = [a for a in self.apps if entry(a) is None]
        if unknown:
            raise ValueError(f"apps not in tools/mcp/directory.yaml: {unknown}")
        return self


class OfficialListing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(min_length=3, max_length=80, pattern=SLUG_PATTERN)
    kind: Literal["agent", "multi_step", "prompt"]
    category: Literal[CATEGORIES]  # type: ignore[valid-type]
    icon: str = Field(pattern=r"^i-lucide-[a-z0-9-]+$", max_length=50)
    name: str = Field(min_length=1, max_length=200)
    # One sentence about the result ("Turns meeting notes into tasks…").
    summary: str = Field(min_length=10, max_length=300)
    description: str = Field(min_length=10, max_length=5_000)
    changelog: str | None = Field(default=None, max_length=1_000)
    # kind agent / multi_step: schemas/agent.AgentExport fields, plus the tools
    # it asks before using on top of those that act outside (ask_before).
    agent: dict[str, Any] | None = None
    # kind prompt: schemas/prompt_template content and variables.
    prompt: dict[str, Any] | None = None
    requirements: Requirements = Field(default_factory=Requirements)
    example: Example | None = None
    tested: Tested | None = None
    evals: list[dict[str, Any]] = Field(default_factory=list)

    @model_validator(mode="after")
    def what_it_makes(self):
        from app.schemas.agent import AgentExport
        from app.schemas.eval import MAX_EVAL_CASES, EvalCaseDef
        from app.schemas.prompt_template import PromptTemplateCreate
        from app.tools.registry import ALL_TOOL_NAMES

        if self.kind == ListingKind.PROMPT:
            if self.prompt is None or self.agent is not None:
                raise ValueError("a prompt listing has `prompt` and no `agent`")
            PromptTemplateCreate.model_validate({"name": self.name, **self.prompt})
            if self.evals or self.tested:
                raise ValueError("a prompt listing has no eval cases")
            return self

        if self.agent is None or self.prompt is not None:
            raise ValueError("an agent listing has `agent` and no `prompt`")
        fields = {k: v for k, v in self.agent.items() if k != "ask_before"}
        agent = AgentExport.model_validate({"name": self.name, **fields})
        if (self.kind == ListingKind.MULTI_STEP) != bool(agent.pipeline):
            raise ValueError("a multi_step listing has steps; an agent listing has none")
        if agent.pipeline and not agent.step_agents:
            raise ValueError("a multi_step listing carries the agents its steps run (step_agents)")
        # Official listings use built-in tools only: never someone's custom or MCP tool.
        tools = set(agent.tools)
        for step_agent in (agent.step_agents or {}).values():
            tools.update(step_agent.tools)
        unknown = sorted(t for t in tools if t not in ALL_TOOL_NAMES)
        if unknown:
            raise ValueError(f"not built-in tools: {unknown}")
        ask_before = self.agent.get("ask_before") or []
        if not isinstance(ask_before, list) or any(t not in tools for t in ask_before):
            raise ValueError("ask_before names tools the agent has")
        if len(self.evals) > MAX_EVAL_CASES:
            raise ValueError(f"at most {MAX_EVAL_CASES} eval cases")
        for case in self.evals:
            EvalCaseDef.model_validate(case)
        if self.tested and self.tested.total != len(self.evals):
            raise ValueError("tested.total is the number of eval cases")
        return self

    def versioned(self) -> dict[str, Any]:
        """What a version fixes: changing any of it makes a new version."""
        return {
            "snapshot": self.agent if self.agent is not None else self.prompt,
            "requirements": self.requirements.model_dump(),
            "evals": self.evals,
        }

    def content_hash(self) -> str:
        return hashlib.sha256(json.dumps(self.versioned(), sort_keys=True, default=str).encode()).hexdigest()


def load_file(path: Path) -> OfficialListing:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    listing = OfficialListing.model_validate(data)
    if listing.slug != path.stem:
        raise ValueError(f"{path.name}: slug {listing.slug!r} must match the file name")
    return listing


@lru_cache(maxsize=1)
def load_official(directory: Path = OFFICIAL_DIR) -> tuple[OfficialListing, ...]:
    """Every official listing, checked; one bad file stops them all."""
    return tuple(load_file(path) for path in sorted(directory.glob("*.yaml")))
