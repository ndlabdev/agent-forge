"""Whose runs (and chats) someone sees (docs/ORG_PLAN.md §7.4 B, D; F23).

- Your own run, while you still have access to its agent: an organization's
  run stays the organization's — once you leave it (or the agent is no longer
  shared with you), you no longer see what you ran on its agents.
- Everyone's runs on an agent you manage: its owner, the organization's owner
  and admins, whoever it is shared with at manage — they decide its approvals
  and answer for what it does.

What you may change (rate, run again, cancel) stays your own run's. Chats
go by the same rule (visible_chats): reading, not writing in them.
"""

from __future__ import annotations

from sqlalchemy import ColumnElement, and_, or_, select

from app.core.agent_access import Access, accessible_agents
from app.models.agent import Agent
from app.models.run import Run


def agents_with(user_id: str, need: Access):
    """Ids of the agents *user_id* has at least *need* on (SQL)."""
    return select(Agent.id).where(accessible_agents(user_id, need))


def own_runs(user_id: str, model=Run) -> ColumnElement[bool]:
    """*user_id*'s own runs (or chats: *model* ChatSession) on agents they still have access to."""
    return and_(model.user_id == user_id, model.agent_id.in_(agents_with(user_id, Access.USE)))


def visible_runs(user_id: str) -> ColumnElement[bool]:
    """Runs *user_id* sees: their own (see own_runs), and everyone's on the agents they manage."""
    return or_(own_runs(user_id), Run.agent_id.in_(agents_with(user_id, Access.MANAGE)))


def visible_chats(user_id: str) -> ColumnElement[bool]:
    """Chats *user_id* reads: their own (see own_runs), and everyone's on the agents they manage."""
    from app.models.chat import ChatSession
    return or_(own_runs(user_id, ChatSession), ChatSession.agent_id.in_(agents_with(user_id, Access.MANAGE)))
