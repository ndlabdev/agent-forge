"""A chat's messages around a run: the conversation given to the model, and the
assistant's message written once the run ends.
"""
import logging
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.run import Run, RunStatus

logger = logging.getLogger(__name__)


async def _finalize_chat_message(
    db: AsyncSession, message_id: str, run: Run, *, cost: Decimal | None = None,
) -> None:
    """Copy Run outcome into the linked ChatMessage and bump session rollups.
    *cost* replaces the run's own cost (see _finish_run).

    Called from _execute_inner inside the same transaction as the Run update,
    so either both succeed or both roll back.
    """
    from app.models.chat import ChatMessage, ChatSession

    msg_result = await db.execute(select(ChatMessage).where(ChatMessage.id == message_id))
    msg = msg_result.scalar_one_or_none()
    if not msg:
        logger.warning("chat_message_missing message_id=%s run=%s", message_id, run.id)
        return

    if run.status == RunStatus.SUCCESS:
        msg.content = run.result or ""
        msg.sources = run.sources
        # Files the agent produced (images, audio, documents) belong to its
        # reply; the user's own uploads stay on their message.
        generated = [a for a in (run.attachments or []) if a.get("source") == "tool"]
        msg.attachments = generated or None
        msg.error = None
    else:
        msg.content = ""
        msg.error = (run.error_message or str(run.status))[:500]

    # Engine returns total_cost as float; DECIMAL column expects Decimal for arithmetic
    msg_tokens = int(run.total_tokens or 0)
    msg_cost = cost if cost is not None else Decimal(str(run.total_cost or 0))
    msg.tokens = msg_tokens
    msg.cost = msg_cost

    # Session rollup — use an atomic SQL increment, not Python read-modify-write,
    # so two concurrent assistant turns on the same session can't lose an
    # increment. See PRODUCTION_AUDIT REL-4.
    await db.execute(
        update(ChatSession)
        .where(ChatSession.id == msg.session_id)
        .values(
            message_count=ChatSession.message_count + 1,
            total_tokens=ChatSession.total_tokens + msg_tokens,
            total_cost=ChatSession.total_cost + msg_cost,
            last_message_at=datetime.now(timezone.utc),
        )
    )


async def _artifact_notes(db: AsyncSession, run_ids: list[str]) -> dict[str, str]:
    """{run_id: note} listing the artifacts each run made (latest version)."""
    from app.models.artifact import Artifact

    if not run_ids:
        return {}
    rows = (await db.execute(
        select(Artifact.run_id, Artifact.root_id, Artifact.type, Artifact.title, Artifact.version)
        .where(Artifact.run_id.in_(run_ids))
        .order_by(Artifact.created_at)
    )).all()
    latest: dict[str, dict[str, str]] = {}
    for run_id, root_id, kind, title, version in rows:
        latest.setdefault(run_id, {})[root_id] = f"{kind} '{title}' (artifact_id: {root_id}, version {version})"
    return {
        run_id: "\n\n[Already shown with this answer: " + "; ".join(items.values()) + "]"
        for run_id, items in latest.items()
    }


async def _build_chat_history(db: AsyncSession, session_id: str, before_sequence: int) -> list[dict]:
    """Build engine-ready history of PRIOR finalised turns, oldest first.

    Excludes the current user message (its content + attachments are passed
    separately as run.task / run.attachments and re-injected by the engine).
    Including it here would duplicate the user turn — and for image uploads
    the duplicate text-only copy causes vision models to respond as if no
    image was attached, since the latter occurrence is the only one with
    the actual image block.

    Prior user turns that carried images get those images re-attached so the
    model "remembers" them across the conversation. Only the most recent image
    turns are replayed (see engine `_CHAT_HISTORY_*` constants); older image
    turns degrade to a text note naming the omitted files to bound token cost.
    """
    from app.core.engine import (
        _CHAT_HISTORY_IMAGE_TURNS,
        _CHAT_HISTORY_MAX_IMAGES,
        build_history_image_blocks,
        image_attachment_names,
    )
    from app.models.chat import ChatMessage, ChatMessageRole

    # Load only the most recent slice rather than the whole session — the engine
    # truncates history to _CHAT_MAX_HISTORY_TOKENS (30k) and replays at most the
    # last few image turns, so older messages are discarded anyway. Without this
    # cap a long-lived session loads thousands of rows into memory every turn.
    # Uses the (session_id, sequence) index; fetched DESC then reversed to ASC.
    _MAX_HISTORY_MESSAGES = 500
    result = await db.execute(
        select(ChatMessage)
        .where(
            ChatMessage.session_id == session_id,
            ChatMessage.sequence < before_sequence,
        )
        .order_by(ChatMessage.sequence.desc())
        .limit(_MAX_HISTORY_MESSAGES)
    )
    rows = list(reversed(result.scalars().all()))

    # Indices of prior user turns that carried images; replay only the most
    # recent few to keep the context window bounded.
    image_turn_idx = [
        i for i, r in enumerate(rows)
        if r.role == ChatMessageRole.USER and image_attachment_names(r.attachments)
    ]
    replay_idx = set(image_turn_idx[-_CHAT_HISTORY_IMAGE_TURNS:])

    # Artifacts an earlier turn made are named in that turn's answer, so a
    # follow-up ("make it a bar chart") can update the right one.
    artifact_notes = await _artifact_notes(db, [r.run_id for r in rows if r.run_id])

    history: list[dict] = []
    remaining_images = _CHAT_HISTORY_MAX_IMAGES
    for i, r in enumerate(rows):
        if not r.content:
            continue
        if r.run_id in artifact_notes:
            history.append({"role": r.role, "content": r.content + artifact_notes[r.run_id]})
            continue
        names = image_attachment_names(r.attachments) if r.role == ChatMessageRole.USER else []
        if names and i in replay_idx and remaining_images > 0:
            blocks = await build_history_image_blocks(r.attachments, remaining_images)
            if blocks:
                remaining_images -= len(blocks)
                history.append(
                    {"role": r.role, "content": [{"type": "text", "text": r.content}, *blocks]}
                )
                continue
        if names:
            # Image existed but isn't replayed (older turn, cap reached, or the
            # file was unreadable) — leave a breadcrumb so the model has context.
            note = (
                f"\n[Image attachment(s) from this earlier turn omitted from "
                f"context: {', '.join(names)}]"
            )
            history.append({"role": r.role, "content": r.content + note})
            continue
        history.append({"role": r.role, "content": r.content})
    return history
