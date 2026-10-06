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


class GuardrailsConfig(BaseModel):
    pii: PiiConfig = Field(default_factory=PiiConfig)
    injection: InjectionConfig = Field(default_factory=InjectionConfig)
    blocked_terms: BlockedTermsConfig = Field(default_factory=BlockedTermsConfig)
