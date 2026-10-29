"""The directory of MCP servers we checked ourselves (directory.yaml, §7.7).

To check an entry again: a probe from the dev stack — ``discovery.list_remote``
for one with no sign-in (its tools listed), ``oauth.discover`` for one that
asks (its issuer, CIMD or DCR) — and its URL against its maker's docs page.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, TypeAdapter

_FILE = Path(__file__).with_name("directory.yaml")


class Entry(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9-]{2,40}$")
    name: str = Field(min_length=2, max_length=100)
    # As its maker documents it, https only.
    url: str = Field(pattern=r"^https://[^\s/]+(/[^\s]*)?$", max_length=500)
    auth: Literal["none", "oauth", "bearer"]
    description: str = Field(max_length=300)
    docs: str = Field(pattern=r"^https://[^\s]+$", max_length=500)
    checked: Literal["connected", "sign_in_found"]
    checked_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    suggested_tools: list[str] = Field(default_factory=list, max_length=20)
    # The Apps page (docs/CONNECTIONS_PLAN.md).
    category: Literal["crm", "helpdesk", "chat", "projects", "docs", "dev", "payments"] = "dev"
    icon: str = Field(default="i-lucide-plug", pattern=r"^i-[a-z0-9-]+$", max_length=60)
    # auto: Heedpilot registers itself (CIMD / DCR); preregistered: only with
    # Heedpilot's own client for it (MCP_OAUTH_CLIENTS).
    client: Literal["auto", "preregistered"] = "auto"
    note: str | None = Field(default=None, max_length=200)


@lru_cache(maxsize=1)
def entries() -> list[dict]:
    loaded = TypeAdapter(list[Entry]).validate_python(yaml.safe_load(_FILE.read_text()))
    keys = [e.key for e in loaded]
    if len(keys) != len(set(keys)):
        raise ValueError("directory.yaml: duplicate keys")
    return [e.model_dump() for e in loaded]


def entry(key: str | None) -> dict | None:
    return next((e for e in entries() if e["key"] == key), None) if key else None
