import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.guardrails import PII_TYPES

PiiType = Literal["email", "phone", "credit_card", "national_id", "ssn", "iban", "ip_address", "secret"]
MAX_TERMS = 100


class PiiConfig(BaseModel):
    input: Literal["off", "log", "hide", "block"] = "off"
    output: Literal["off", "log", "mask", "block"] = "off"
    types: list[PiiType] = Field(default_factory=lambda: list(PII_TYPES))

    @field_validator("types")
    @classmethod
    def dedupe(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


class InjectionConfig(BaseModel):
    mode: Literal["off", "log", "warn", "block"] = "off"
    # Acting tools need a human approval once suspicious content was read.
    lock_actions: bool = False
    # "model": a small model also reads outside content the patterns didn't flag.
    detector: Literal["patterns", "model"] = "patterns"


class BlockedTermsConfig(BaseModel):
    mode: Literal["off", "log", "block"] = "off"
    terms: list[str] = Field(default_factory=list, max_length=MAX_TERMS)
    apply_to: list[Literal["input", "output"]] = Field(default_factory=lambda: ["input", "output"])

    @field_validator("terms")
    @classmethod
    def clean_terms(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for t in v:
            t = " ".join(str(t).split())
            if not t:
                continue
            if len(t) > 100:
                raise ValueError("Each blocked term must be at most 100 characters")
            if t.lower() not in (x.lower() for x in out):
                out.append(t)
        return out


MAX_DESTINATIONS = 50
_EMAIL_ENTRY = re.compile(r"^(?:[A-Za-z0-9._%+-]{1,64})?@[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}\.){1,8}[A-Za-z]{2,24}$")
_HOST_ENTRY = re.compile(r"^(?:\*\.)?[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}\.){1,8}[A-Za-z]{2,24}$")


class ActionsConfig(BaseModel):
    """What the agent may do (core/guardrails.py, the rule of two)."""
    # Acting after reading outside content, with private data in reach, needs a person.
    rule_of_two: bool = False
    # Where e-mail may go: "name@domain.com" or "@domain.com". Empty: anywhere.
    email_to: list[str] = Field(default_factory=list, max_length=MAX_DESTINATIONS)
    # Hosts HTTP requests may go to: "api.domain.com" or "*.domain.com". Empty: anywhere.
    web_hosts: list[str] = Field(default_factory=list, max_length=MAX_DESTINATIONS)

    @field_validator("email_to")
    @classmethod
    def clean_emails(cls, v: list[str]) -> list[str]:
        out = list(dict.fromkeys(e.strip().lower() for e in v if e and e.strip()))
        bad = [e for e in out if not _EMAIL_ENTRY.match(e)]
        if bad:
            raise ValueError(f"Not an e-mail address or @domain: {bad[0][:80]}")
        return out

    @field_validator("web_hosts")
    @classmethod
    def clean_hosts(cls, v: list[str]) -> list[str]:
        out = list(dict.fromkeys(h.strip().lower().rstrip(".") for h in v if h and h.strip()))
        bad = [h for h in out if not _HOST_ENTRY.match(h)]
        if bad:
            raise ValueError(f"Not a host name (like api.example.com or *.example.com): {bad[0][:80]}")
        return out


class OutputConfig(BaseModel):
    """The answer (core/guardrails.py, G5)."""
    # A small model reads each answer for harmful content.
    moderation: Literal["off", "log", "block"] = "off"
    # What the agent helps with, in a sentence; "" = anything.
    topics: str = Field(default="", max_length=500)

    @field_validator("topics")
    @classmethod
    def clean_topics(cls, v: str) -> str:
        return " ".join((v or "").split())


class GuardrailsConfig(BaseModel):
    pii: PiiConfig = Field(default_factory=PiiConfig)
    injection: InjectionConfig = Field(default_factory=InjectionConfig)
    blocked_terms: BlockedTermsConfig = Field(default_factory=BlockedTermsConfig)
    actions: ActionsConfig = Field(default_factory=ActionsConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)


class OrgGuardrailsUpdate(BaseModel):
    """PUT /orgs/guardrails: the organization's minimum, or null for none."""
    floor: GuardrailsConfig | None = None
