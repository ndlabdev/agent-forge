"""Keeping an agent's earlier settings (agent_versions).

Every writer — an edit, a restore, an applied optimization — goes through
here, so that two of them at once can't both save "version N" (the pair
(agent_id, version) is unique).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_version import AgentVersion
from app.utils.query_helpers import VERSIONED_FIELDS


async def lock(db: AsyncSession, agent: Agent) -> None:
    """Hold the agent's row until the transaction ends, and read it again:
    another save may have finished while this request was being checked."""
    await db.execute(select(Agent.id).where(Agent.id == agent.id).with_for_update())
    await db.refresh(agent)


def same(old: Any, new: Any) -> bool:
    if isinstance(old, bool) or isinstance(new, bool):
        return old == new
    if isinstance(old, (Decimal, float)) or isinstance(new, (Decimal, float)):
        try:
            return abs(float(old) - float(new)) < 1e-9
        except (TypeError, ValueError):
            return False
    # "No steps" is NULL in one place and an empty list in another.
    return (old or None) == (new or None)


# Kept in a version's `settings`. Safety settings (guardrails, asking before a
# tool) are left out on purpose: going back to an older prompt must not
# quietly turn a protection off.
SETTINGS_FIELDS: list[str] = [
    "output_schema", "collaboration_config",
    "prompt_template_id", "prompt_version_pinned", "prompt_template_values",
]
# Kept in `settings` for the record — a change makes a version and shows in its
# diff — but never brought back by a restore (docs/GUARDRAILS_PLAN.md G4).
HISTORY_ONLY_FIELDS: list[str] = ["guardrails"]
# How many versions of one agent are kept; older ones are dropped as new ones are saved.
KEEP_VERSIONS = 50


def of_agent(agent: Agent) -> dict[str, Any]:
    """Everything a version keeps, as the agent has it now."""
    return {f: getattr(agent, f) for f in (*VERSIONED_FIELDS, *SETTINGS_FIELDS, *HISTORY_ONLY_FIELDS)}


def of_version(version: AgentVersion) -> dict[str, Any]:
    """Everything this version kept. Fields it was saved too early to keep are absent."""
    kept = {f: getattr(version, f) for f in VERSIONED_FIELDS}
    if version.settings is not None:
        kept.update({f: version.settings.get(f) for f in SETTINGS_FIELDS})
        # Versions saved before guardrails were kept say nothing about them.
        kept.update({f: version.settings[f] for f in HISTORY_ONLY_FIELDS if f in version.settings})
    return kept


def differences(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """The fields both sides know about that differ. A multi-step agent's steps
    are compared only when both have them (early versions didn't keep them)."""
    out = []
    for field in (*VERSIONED_FIELDS, *SETTINGS_FIELDS, *HISTORY_ONLY_FIELDS):
        if field not in old or field not in new:
            continue
        if field == "pipeline" and (old[field] is None or new[field] is None):
            continue
        if not same(old[field], new[field]):
            out.append(field)
    return out


def changed(agent: Agent, values: dict[str, Any]) -> dict[str, Any]:
    """The kept fields among *values* that differ from what the agent has."""
    kept = (*VERSIONED_FIELDS, *SETTINGS_FIELDS, *HISTORY_ONLY_FIELDS)
    return {k: v for k, v in values.items() if k in kept and not same(getattr(agent, k), v)}


async def keep_current(db: AsyncSession, agent: Agent) -> None:
    """Save what the agent is now as a version, and move it to the next one.
    Call with the row locked (see lock)."""
    db.add(AgentVersion(agent_id=agent.id, version=agent.version,
                        **{f: getattr(agent, f) for f in VERSIONED_FIELDS},
                        settings={f: getattr(agent, f) for f in (*SETTINGS_FIELDS, *HISTORY_ONLY_FIELDS)}))
    agent.version += 1
    await db.execute(delete(AgentVersion).where(
        AgentVersion.agent_id == agent.id, AgentVersion.version < agent.version - KEEP_VERSIONS))
    # Suites that run after every change: in a minute (the save commits first;
    # a newer save in between makes this one a no-op).
    from app.workers import eval_runner
    await eval_runner.schedule_auto_run(db, agent)
