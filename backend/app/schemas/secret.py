from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class SecretCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    value: str = Field(..., min_length=1, max_length=5000)
    description: str | None = Field(None, max_length=500)


class SecretUpdate(BaseModel):
    value: str | None = Field(None, min_length=1, max_length=5000)
    description: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def at_least_one_field(self) -> "SecretUpdate":
        if self.value is None and self.description is None:
            raise ValueError("At least one of 'value' or 'description' must be provided")
        return self


class SecretOut(BaseModel):
    id: str
    name: str
    description: str | None
    is_active: bool
    last_used_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
