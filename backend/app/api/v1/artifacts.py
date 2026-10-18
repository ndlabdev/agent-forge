"""Artifacts an agent made (app/tools/artifacts.py) — read-only, owner only.

Artifact content is returned as JSON data and rendered by the frontend
(native components, or a sandboxed iframe for diagrams and HTML). It is never
served as a page from this origin: AI-written HTML here would run with the
API's origin.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_scope
from app.core.database import get_db
from app.core.agent_access import Access
from app.core.run_access import agents_with, own_runs, visible_runs
from app.models.artifact import Artifact
from app.models.chat import ChatMessage, ChatSession
from app.models.run import Run
from app.models.user import User

router = APIRouter()

_MAX_LIST = 200


def _out(a: Artifact, latest: int | None = None) -> dict:
    return {
        "id": a.id, "root_id": a.root_id, "version": a.version, "latest_version": latest or a.version,
        "run_id": a.run_id, "agent_id": a.agent_id, "type": a.type, "title": a.title, "spec": a.spec,
        "data_check": a.data_check, "warnings": a.warnings or [], "sources": a.sources or [],
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "ARTIFACT_NOT_FOUND", "message": "Artifact not found"})


def _visible(user_id: str):
    """Artifacts of the runs *user_id* sees (core/run_access) — one lookup of
    its run per artifact; one with no run: theirs, on an agent they still use."""
    run_seen = exists().where(Run.id == Artifact.run_id, visible_runs(user_id))
    return or_(run_seen, and_(Artifact.run_id.is_(None), Artifact.user_id == user_id,
                              Artifact.agent_id.in_(agents_with(user_id, Access.USE))))


@router.get("", summary="Artifacts of a run or a chat (latest version of each)")
async def list_artifacts(
    run_id: str | None = Query(None),
    session_id: str | None = Query(None),
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if bool(run_id) == bool(session_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail={"code": "VALIDATION_ERROR", "message": "Give run_id or session_id"})
    if session_id:
        owned = (await db.execute(select(ChatSession.id).where(
            ChatSession.id == session_id, own_runs(current_user.id, ChatSession)))).scalar_one_or_none()
        if not owned:
            return {"data": []}
        run_ids = select(ChatMessage.run_id).where(ChatMessage.session_id == session_id,
                                                   ChatMessage.run_id.is_not(None))
        where = Artifact.run_id.in_(run_ids)
    else:
        where = Artifact.run_id == run_id
    # Every version an owned run made; an artifact appears once (latest version),
    # under the run that made its first version so it stays in place in a chat.
    rows = (await db.execute(
        select(Artifact).where(where, _visible(current_user.id))
        .order_by(Artifact.created_at).limit(_MAX_LIST)
    )).scalars().all()
    roots = list(dict.fromkeys(a.root_id for a in rows))
    if not roots:
        return {"data": []}
    every = (await db.execute(
        select(Artifact).where(Artifact.root_id.in_(roots), _visible(current_user.id))
        .order_by(Artifact.version)
    )).scalars().all()
    first = {a.root_id: a for a in reversed(every)}
    latest = {a.root_id: a for a in every}
    out = []
    for root in roots:
        item = _out(latest[root])
        item["run_id"] = first[root].run_id  # where it first appeared
        item["updated_in_run_id"] = latest[root].run_id
        out.append(item)
    return {"data": out}


@router.get("/{artifact_id}", summary="One version of an artifact")
async def get_artifact(
    artifact_id: str,
    current_user: User = Depends(require_scope("runs:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    a = (await db.execute(select(Artifact).where(
        Artifact.id == artifact_id, _visible(current_user.id)))).scalar_one_or_none()
    if not a:
        raise _not_found()
    versions = (await db.execute(select(Artifact.id, Artifact.version, Artifact.created_at).where(
        Artifact.root_id == a.root_id, _visible(current_user.id)).order_by(Artifact.version))).all()
    data = _out(a, versions[-1].version if versions else None)
    data["versions"] = [{"id": v.id, "version": v.version,
                         "created_at": v.created_at.isoformat() if v.created_at else None} for v in versions]
    return {"data": data}
