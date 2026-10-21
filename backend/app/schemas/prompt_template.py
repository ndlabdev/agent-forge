from datetime import datetime

from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

_VAR_NAME_PATTERN = r"^[a-zA-Z_][a-zA-Z0-9_]*$"
_TAG_PATTERN = r"^[a-z0-9][a-z0-9-]*$"

MAX_CONTENT_BYTES = 50_000
MAX_VARIABLES = 30
MAX_VAR_VALUE_LEN = 5000
MAX_TAGS = 10
MAX_NAME_LEN = 200

# The Gallery's shelves (models/listing.CATEGORIES), and "other".
PromptCategory = Literal["support", "research", "sales", "operations", "engineering", "content", "data", "other"]
# Any Lucide icon (the app offers a list); never another icon set.
_ICON_PATTERN = r"^i-lucide-[a-z0-9]+(-[a-z0-9]+)*$"


class PromptVariable(BaseModel):
    """Declared variable schema for a prompt template."""
    name: str = Field(..., min_length=1, max_length=50, pattern=_VAR_NAME_PATTERN)
    required: bool = False
    default: str | None = Field(None, max_length=MAX_VAR_VALUE_LEN)
    description: str | None = Field(None, max_length=200)
    # text: one line; long_text: a block of text; choice: one of `options`
    # (docs/PROMPT_LIBRARY_PLAN.md §7.6). A version saved before types is text.
    type: Literal["text", "long_text", "choice"] = "text"
    options: list[Annotated[str, Field(min_length=1, max_length=100)]] | None = Field(None, max_length=20)
    # A sample value: the preview uses it, and the agent's form suggests it.
    example: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def choice_has_options(self) -> "PromptVariable":
        if self.type == "choice":
            opts = self.options or []
            if len(opts) < 2 or len(set(opts)) != len(opts):
                raise ValueError(f"'{self.name}': a choice needs 2–20 different options")
            if self.default is not None and self.default not in opts:
                raise ValueError(f"'{self.name}': the default must be one of its options")
        elif self.options:
            self.options = None  # only a choice has options
        return self

    @field_validator("name")
    @classmethod
    def not_reserved(cls, v: str) -> str:
        # Reserve the SECRET_ prefix so prompt vars never collide with the
        # custom-tool {{SECRET_X}} substitution pipeline.
        if v.upper().startswith("SECRET_"):
            raise ValueError("Variable names starting with 'SECRET_' are reserved")
        return v


def _normalize_tags(raw: list[str]) -> list[str]:
    cleaned = sorted({t.strip().lower() for t in raw if t and t.strip()})
    if len(cleaned) > MAX_TAGS:
        raise ValueError(f"Too many tags (max {MAX_TAGS})")
    for t in cleaned:
        if len(t) > 30:
            raise ValueError(f"Tag too long: '{t}' (max 30 chars)")
        if not t.replace("-", "").isalnum():
            raise ValueError(f"Tag '{t}' must be lowercase alphanumerics + dashes")
    return cleaned


def _validate_unique_var_names(variables: list[PromptVariable]) -> list[PromptVariable]:
    names = [v.name for v in variables]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate variable names")
    return variables


class PromptTemplateCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=MAX_NAME_LEN)
    description: str | None = Field(None, max_length=2000)
    content: str = Field(..., min_length=1, max_length=MAX_CONTENT_BYTES)
    variables: list[PromptVariable] = Field(default_factory=list, max_length=MAX_VARIABLES)
    category: PromptCategory = "other"
    icon: str = Field("i-lucide-file-text", min_length=1, max_length=50, pattern=_ICON_PATTERN)
    tags: list[str] = Field(default_factory=list)
    changelog: str | None = Field(None, max_length=500)
    # The organization's (its owner or an admin only); by default yours (core/org_scope).
    share_with_org: bool = False

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, v: list[str]) -> list[str]:
        return _normalize_tags(v)

    @field_validator("variables")
    @classmethod
    def unique_var_names(cls, v: list[PromptVariable]) -> list[PromptVariable]:
        return _validate_unique_var_names(v)


class PromptTemplateUpdate(BaseModel):
    """Metadata-only update — content goes through a new version."""
    name: str | None = Field(None, min_length=1, max_length=MAX_NAME_LEN)
    description: str | None = Field(None, max_length=2000)
    category: PromptCategory | None = None
    icon: str | None = Field(None, min_length=1, max_length=50, pattern=_ICON_PATTERN)
    tags: list[str] | None = None
    is_active: bool | None = None

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return _normalize_tags(v)

    @model_validator(mode="after")
    def at_least_one_field(self) -> "PromptTemplateUpdate":
        if all(
            getattr(self, f) is None
            for f in ("name", "description", "category", "icon", "tags", "is_active")
        ):
            raise ValueError("At least one field must be provided")
        return self


class PromptVersionCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=MAX_CONTENT_BYTES)
    variables: list[PromptVariable] = Field(default_factory=list, max_length=MAX_VARIABLES)
    changelog: str | None = Field(None, max_length=500)
    # False (default): a draft — nothing changes for any agent until it is
    # released (POST …/versions/{n}/release). True: live at once for every
    # agent that follows the prompt.
    release: bool = False

    @field_validator("variables")
    @classmethod
    def unique_var_names(cls, v: list[PromptVariable]) -> list[PromptVariable]:
        return _validate_unique_var_names(v)


class PromptRenderRequest(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)
    version: int | None = Field(None, ge=1)

    @field_validator("values")
    @classmethod
    def cap_size(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > MAX_VARIABLES:
            raise ValueError(f"Too many variables (max {MAX_VARIABLES})")
        for name, val in v.items():
            if len(val) > MAX_VAR_VALUE_LEN:
                raise ValueError(f"Variable '{name}' value exceeds {MAX_VAR_VALUE_LEN} chars")
        return v


class PromptTemplateOut(BaseModel):
    id: str
    user_id: str
    org_id: str | None
    name: str
    description: str | None
    category: str
    icon: str
    tags: list[str]
    current_version: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    # Whether you may change it (rename, new versions, publish, delete): yours; an
    # organization's, its owner and admins (set by the API).
    can_manage: bool = True
    # The list only: its organization's name (an organization's prompt), open
    # drafts, live agents linked to it, its runs in the last 30 days, and the
    # variables of its live version.
    org_name: str | None = None
    drafts: int = 0
    used_by: int = 0
    runs_30d: int = 0
    live_variables: list[str] = []

    model_config = {"from_attributes": True}


class PromptVersionOut(BaseModel):
    id: str
    template_id: str
    version: int
    content: str
    variables: list[PromptVariable]
    estimated_tokens: int
    changelog: str | None
    # "released" or "draft".
    status: str = "released"
    created_by: str | None
    created_at: datetime
    model_config = {"from_attributes": True}


class PromptVersionSummary(BaseModel):
    """Lightweight version row for history listings (omits content body)."""
    id: str
    version: int
    status: str = "released"
    estimated_tokens: int
    changelog: str | None
    created_by: str | None
    created_at: datetime
    model_config = {"from_attributes": True}


class PromptUsageAgent(BaseModel):
    id: str
    name: str
    # None: follows the live version.
    pinned_version: int | None
    runs_30d: int
    errors_30d: int
    can_manage: bool
    organization: bool


class PromptUsageVersion(BaseModel):
    version: int | None
    runs: int
    errors: int


class PromptUsageDay(BaseModel):
    day: str
    version: int | None
    runs: int


class PromptUsageOut(BaseModel):
    # Agents linked to it that you may use; "others" counts the rest.
    agents: list[PromptUsageAgent]
    others: int
    by_version: list[PromptUsageVersion]
    daily: list[PromptUsageDay]


class PromptTestStarted(BaseModel):
    agent_id: str
    name: str
    # started | no_tests | not_yours | would_stop | error
    status: str
    eval_run_id: str | None
    message: str | None


class PromptTestScore(BaseModel):
    status: str
    passed: int
    failed: int
    total: int
    completed: int


class PromptTestResult(BaseModel):
    agent_id: str
    name: str
    eval_run_id: str
    suite_id: str
    result: PromptTestScore | None
    # The eval of the agent as it is (the live version) it was compared with.
    live: PromptTestScore | None


class PromptReleaseOut(BaseModel):
    version: int
    # The version that was live before (release it to undo).
    previous_version: int
    # People told about it (who manage agents that follow the live version).
    agents_told: int


class PromptRenderOut(BaseModel):
    rendered: str
    version: int
    estimated_tokens: int


class PromptTemplateDetail(PromptTemplateOut):
    """Template header + currently-active version body."""
    current: PromptVersionOut
