import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator


_HOST = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def clean_domains(value: list[str] | None) -> list[str] | None:
    """Hostnames where the browser may type a secret: 'https://www.x.com/login'
    → 'www.x.com'; no IPs, wildcards or bare words (it must be a real site)."""
    if value is None:
        return None
    out: list[str] = []
    for raw in value:
        host = str(raw).strip().lower()
        host = re.sub(r"^[a-z]+://", "", host).split("/")[0].split(":")[0].rstrip(".")
        if host.startswith("*."):
            host = host[2:]
        if not host:
            continue
        if not _HOST.match(host):
            raise ValueError(f"'{raw}' isn't a website hostname (like accounts.example.com)")
        if host not in out:
            out.append(host)
    if len(out) > 10:
        raise ValueError("At most 10 sites")
    return out or None


class SecretCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    value: str = Field(..., min_length=1, max_length=5000)
    description: str | None = Field(None, max_length=500)
    browser_domains: list[str] | None = Field(None, description="Sites where the Browser Agent may type it")
    # The active organization's (its owner or an admin only), for its agents.
    # Otherwise yours, for your agents.
    share_with_org: bool = False

    @field_validator("browser_domains")
    @classmethod
    def _domains(cls, v: list[str] | None) -> list[str] | None:
        return clean_domains(v)


class SecretUpdate(BaseModel):
    value: str | None = Field(None, min_length=1, max_length=5000)
    description: str | None = Field(None, max_length=500)
    browser_domains: list[str] | None = None  # [] clears it

    @field_validator("browser_domains")
    @classmethod
    def _domains(cls, v: list[str] | None) -> list[str] | None:
        return clean_domains(v)

    @model_validator(mode="after")
    def at_least_one_field(self) -> "SecretUpdate":
        if self.value is None and self.description is None and "browser_domains" not in self.model_fields_set:
            raise ValueError("At least one of 'value' or 'description' must be provided")
        return self


class SecretOut(BaseModel):
    id: str
    name: str
    description: str | None
    browser_domains: list[str] | None = None
    is_active: bool
    last_used_at: datetime | None
    created_at: datetime
    updated_at: datetime
    # "personal" (yours, used by your agents) or "org" (the organization's,
    # used by its agents). can_manage: you may change or delete it. Set by the API.
    scope: str = "personal"
    can_manage: bool = True
    added_by_you: bool = True

    model_config = {"from_attributes": True}
