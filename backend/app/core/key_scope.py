"""What a request made with a platform API key may reach (docs/ORG_PLAN.md
§7.6, O3e): one space — its owner's personal agents, or one organization's —
and, if the key lists agents, only those.

A key's space is chosen when it is made; keys made before have none set and
are personal. Which organization is selected in the app plays no part: an
integration doesn't change what it reaches when someone clicks in the app.

The scope is set per request when it is authenticated (a web session sets
none) and read by core/agent_access, so every check and list keeps to it.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass

from sqlalchemy import ColumnElement, and_, true

from app.models.agent import Agent


@dataclass(frozen=True)
class KeyScope:
    org_id: str | None
    agent_ids: tuple[str, ...] | None


_current: ContextVar[KeyScope | None] = ContextVar("api_key_scope", default=None)


def bind(scope: KeyScope | None) -> None:
    """Set for the request being authenticated (None: a web session)."""
    _current.set(scope)


def current() -> KeyScope | None:
    return _current.get()


def allows(agent: Agent) -> bool:
    scope = _current.get()
    if scope is None:
        return True
    return agent.org_id == scope.org_id and (scope.agent_ids is None or agent.id in scope.agent_ids)


def agents_sql() -> ColumnElement[bool]:
    """SQL condition on Agent: within the request's key scope (any, without a key)."""
    scope = _current.get()
    if scope is None:
        return true()
    space = Agent.org_id.is_(None) if scope.org_id is None else Agent.org_id == scope.org_id
    return space if scope.agent_ids is None else and_(space, Agent.id.in_(scope.agent_ids))
