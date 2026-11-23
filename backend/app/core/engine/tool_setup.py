"""The tools a run has: its agent's own, plus what the run adds — delegation to
collaborators, remembering the person, knowledge base search, and the context
the research, browser and artifact tools need. Then held to the run's allowlist
and, for a test run, made dry runs."""
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import memory, rag_usage
from app.core.citations import SourceRegistry
from app.core.engine.state import RunState, ToolSet
from app.core.org_scope import usable_kbs_of
from app.models.agent import Agent
from app.models.run import Run
from app.tools.registry import get_tools_async

logger = logging.getLogger(__name__)


async def build_toolset(
    *,
    agent: Agent,
    run: Run,
    db: AsyncSession,
    user_tier: str,
    emit: Callable[[str, dict], Awaitable[None]] | None,
    state: RunState,
    resume_state: dict[str, Any] | None,
    dry_run_tools: bool,
    tool_allowlist: frozenset[str] | None,
) -> ToolSet:
    resuming = resume_state is not None
    # A resumed run presents the model the exact tool set it had before the
    # pause — a changed tool list would invalidate the prompt cache and, on
    # Claude 5.x, the thinking blocks replayed from before the pause.
    tool_names = resume_state["tool_names"] if resuming else (agent.tools or [])
    if tool_allowlist is not None:
        # A website visitor's run (core/widgets.py): only the tools allowed it.
        tool_names = [t for t in tool_names if t in tool_allowlist]
    # What the run may use is its agent's (core/org_scope): an organization's
    # agent its organization's resources, a personal agent its owner's.
    from app.core.org_scope import Scope
    tools = await get_tools_async(tool_names, Scope.of_run(run.user_id, agent.org_id))
    for t in tools:
        t.set_run_context(run.id, run.user_id, agent.org_id)
    snapshot_tool_names = [t.name for t in tools]
    # Tools it has that didn't load (docs/MCP_SERVERS_PLAN.md §7.6): said on the run, not silently dropped.
    if not resuming:
        loaded = set(snapshot_tool_names)
        missing = [n for n in tool_names if n not in loaded]
        if missing:
            run.missing_tools = missing[:50]
            logger.info("run_missing_tools run=%s tools=%s", run.id, ",".join(missing[:10]))

    delegate_info = resume_state.get("delegate") if resuming else await _collaborators(agent, run, db, tool_allowlist)
    if delegate_info is not None:
        from app.tools.delegate import DelegateToAgentTool
        delegate = DelegateToAgentTool()
        delegate.set_run_context(run.id, run.user_id, agent.org_id)
        delegate.set_delegation_context(
            caller_run_id=run.id,
            root_run_id=run.root_run_id,  # NULL when this run is the tree root
            caller_depth=run.depth,
            allowed_agent_ids=delegate_info["allowed_agent_ids"],
        )
        delegate.description = delegate_info["description"]
        tools.append(delegate)

    # Notes the agents of a delegation tree share (tools/shared_state.py): for
    # a coordinator and for the sub-agents it calls (not a multi-step agent's steps).
    in_tree = delegate_info is not None or (
        (getattr(run, "depth", 0) or 0) > 0 and getattr(run, "root_run_id", None)
        and getattr(run, "pipeline_step", None) is None)
    if in_tree:
        from app.tools.shared_state import ReadSharedStateTool, WriteSharedStateTool
        for shared in (ReadSharedStateTool(), WriteSharedStateTool()):
            shared.set_run_context(run.id, run.user_id, agent.org_id)
            shared.set_tree_context(root_run_id=run.root_run_id or run.id, agent_name=agent.name)
            tools.append(shared)

    # Remembering the person this run talks to (core/memory.py): only for
    # an agent that does, and only when the run knows who that is for
    # certain. Never in a test run that replays tasks.
    person_memory: memory.PersonMemory | None = None
    subject = getattr(run, "memory_subject", None)
    if subject and memory.people_on(agent) and not dry_run_tools:
        from app.tools.memory_tools import ForgetTool, RememberTool
        pii = (agent.guardrails or {}).get("pii") or {}
        person_memory = memory.PersonMemory(
            agent_id=agent.id, subject=subject, run_id=run.id, user_id=run.user_id,
            bind=db.bind, mask_pii=any(v not in (None, "off") for v in pii.values()),
        )
        if resuming:
            person_memory.outside = "a run picked up after a pause"
        elif run.attachments:
            person_memory.outside = "the files sent with the message"
        tools += [RememberTool(person_memory), ForgetTool(person_memory)]

    # Knowledge bases: agentic search tools + one citation registry per run
    # (part of the resumable state, so source ids survive an approval pause).
    # Retrieval helper calls (embeddings, reranker) made during this run are
    # tallied here — platform cost, reported on the run, not billed.
    retrieval_usage = rag_usage.start(resume_state.get("retrieval_usage") if resuming else None)
    if resuming:
        kb_ids: list[str] = list(resume_state.get("kb_ids") or [])
        registry = SourceRegistry.from_state(resume_state.get("sources"))
    else:
        kb_ids = [
            row[0] for row in (
                await db.execute(usable_kbs_of(agent))
            ).all()
        ]
        registry = SourceRegistry()
    if kb_ids:
        from app.tools.knowledge import ReadDocumentTool, SearchKnowledgeTool
        existing_names = {t.name for t in tools}
        for tool_cls in (SearchKnowledgeTool, ReadDocumentTool):
            if tool_cls.name in existing_names:
                continue
            kb_tool = tool_cls()
            kb_tool.set_run_context(run.id, run.user_id, agent.org_id)
            kb_tool.set_knowledge_context(kb_ids, registry)
            tools.append(kb_tool)
    # deep_research runs a child research run and hands its sources to
    # this run's registry, so the final answer can cite them.
    for tool in tools:
        if tool.name == "deep_research":
            tool.set_research_context(
                agent_id=agent.id, root_run_id=run.root_run_id, depth=run.depth or 0,
                registry=registry, emit=emit,
            )

    for tool in tools:
        if hasattr(tool, "set_browser_context"):
            tool.set_browser_context(tier=user_tier)
        # Tools that adapt to the user before the first model call (the
        # browser lists the secrets it may type). Not on resume: the tool
        # list must stay byte-identical to before the pause.
        prepare = getattr(tool, "prepare_run", None)
        if prepare is not None and not resuming:
            await prepare()

    # Artifact tools check every number they show against this run's
    # evidence — read at call time, so it includes the tool results so far.
    for tool in tools:
        if tool.name in ("create_artifact", "update_artifact"):
            tool.set_artifact_context(
                agent_id=agent.id,
                evidence=lambda: _artifact_evidence(state.effective_system, state.messages, state.steps, registry),
                source_ids=lambda: {s.id for s in registry.all()},
            )

    if tool_allowlist is not None:
        # Whatever was added above (knowledge, delegation…) is held to the same list.
        tools = [t for t in tools if t.name in tool_allowlist]
    if dry_run_tools:
        from app.tools.dry_run import dry_run
        tools = dry_run(tools)

    return ToolSet(
        tools=tools,
        tool_map={t.name: t for t in tools},
        snapshot_tool_names=snapshot_tool_names,
        delegate_info=delegate_info,
        person_memory=person_memory,
        kb_ids=kb_ids,
        registry=registry,
        retrieval_usage=retrieval_usage,
    )


async def _collaborators(
    agent: Agent, run: Run, db: AsyncSession, tool_allowlist: frozenset[str] | None,
) -> dict[str, Any] | None:
    """Agent-to-agent collaboration: the (hidden) delegation tool is given only
    when enabled AND at least one allowed collaborator still exists. It is never
    in the public registry, so an agent can't add it via tools[]."""
    if not (agent.collaboration_config and agent.collaboration_config.get("enabled") and (
            tool_allowlist is None or "delegate_to_agent" in tool_allowlist)):
        return None
    allowed_ids = agent.collaboration_config.get("allowed_agent_ids", [])
    roster_rows = []
    from app.core.agent_access import delegable
    if allowed_ids:
        roster_rows = (
            await db.execute(
                select(Agent.id, Agent.name, Agent.description).where(
                    Agent.id.in_(allowed_ids),
                    # Of its own space, and ones whoever runs it may use (as for steps).
                    delegable(agent.user_id, agent.org_id, run.user_id),
                    Agent.is_active.is_(True),
                )
            )
        ).all()
    if not roster_rows:
        return None  # no valid collaborators left — behave as a normal run
    from app.tools.delegate import DelegateToAgentTool
    # Tell the coordinator which agents it can call and what they do.
    roster = "\n".join(
        f"- {r.name} (agent_id: {r.id}): {(r.description or 'no description')[:200]}"
        for r in roster_rows
    )
    return {
        "allowed_agent_ids": [r.id for r in roster_rows],
        "description": (
            f"{DelegateToAgentTool.description}\n\n"
            f"Available collaborators you may delegate to:\n{roster}"
        ),
    }


def _artifact_evidence(
    system: str, messages: list[dict], steps: list[dict], registry: SourceRegistry,
) -> tuple[list[str], list[dict]]:
    """What a run's artifact numbers may come from: the agent's instructions
    and retrieved context, what the user wrote (task, earlier chat turns),
    its sources, and its tool calls (see artifacts.evidence_pool) — never the
    model's own text, which is what the check guards against."""
    from app.tools.artifacts import tool_calls

    texts = [system or ""]
    for m in messages:
        if m.get("role") != "user":
            continue
        content = m.get("content")
        if isinstance(content, str):
            texts.append(content)
        elif isinstance(content, list):
            texts.extend(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    texts.extend(s.content for s in registry.all())
    return texts, tool_calls(steps)
