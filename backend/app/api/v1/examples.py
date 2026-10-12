"""Learned Examples API — curate the past runs an agent learns from."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_single_step_agent
from app.core import examples
from app.core.database import get_db
from app.models.agent_example import AgentExample, AgentExampleSource
from app.models.run import Run, RunStatus
from app.models.user import User
from app.schemas.example import ExampleCreate, ExampleOut, ExampleSuggestion, ExampleUpdate

logger = logging.getLogger(__name__)
router = APIRouter()

_RATING_POSITIVE = 1
_SUGGESTIONS_LIMIT = 20


def _out(example: AgentExample) -> dict:
    data = ExampleOut.model_validate(example).model_dump()
    data["is_indexed"] = example.embedding_model is not None
    return data


async def _get_example(agent_id: str, example_id: str, db: AsyncSession) -> AgentExample:
    example = (
        await db.execute(
            select(AgentExample).where(AgentExample.id == example_id, AgentExample.agent_id == agent_id)
        )
    ).scalar_one_or_none()
    if not example:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EXAMPLE_NOT_FOUND", "message": "Example not found"},
        )
    return example


@router.get("/{agent_id}/examples", summary="List learned examples")
async def list_examples(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_single_step_agent(agent_id, current_user.id, db, user=current_user)
    rows = (
        await db.execute(
            select(AgentExample)
            .where(AgentExample.agent_id == agent_id)
            .order_by(AgentExample.created_at.desc())
        )
    ).scalars().all()
    return {"status": "success", "data": [_out(e) for e in rows]}


@router.get("/{agent_id}/examples/suggestions", summary="Thumbs-up runs not yet used as examples")
async def list_suggestions(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_single_step_agent(agent_id, current_user.id, db, user=current_user)
    already = select(AgentExample.run_id).where(
        AgentExample.agent_id == agent_id, AgentExample.run_id.is_not(None),
    )
    rows = (
        await db.execute(
            select(Run.id, Run.task, Run.result, Run.completed_at)
            .where(
                Run.agent_id == agent_id,
                Run.user_id == current_user.id,
                Run.status == RunStatus.SUCCESS,
                Run.rating == _RATING_POSITIVE,
                Run.id.not_in(already),
            )
            .order_by(Run.completed_at.desc().nulls_last())
            .limit(_SUGGESTIONS_LIMIT)
        )
    ).all()
    return {
        "status": "success",
        "data": [
            ExampleSuggestion(
                run_id=r.id, task=r.task[:300], result_preview=(r.result or "")[:300],
                completed_at=r.completed_at,
            ).model_dump()
            for r in rows
        ],
    }


@router.post("/{agent_id}/examples", status_code=status.HTTP_201_CREATED, summary="Use a run as an example")
async def create_example(
    agent_id: str,
    body: ExampleCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_single_step_agent(agent_id, current_user.id, db, user=current_user)
    run = (
        await db.execute(
            select(Run).where(Run.id == body.run_id, Run.agent_id == agent_id, Run.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "RUN_NOT_FOUND", "message": "Run not found for this agent"},
        )
    if run.status != RunStatus.SUCCESS or not run.result:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "RUN_NOT_SUCCESSFUL", "message": "Only successful runs can be used as examples"},
        )
    duplicate = (
        await db.execute(
            select(AgentExample.id).where(AgentExample.agent_id == agent_id, AgentExample.run_id == run.id)
        )
    ).scalar_one_or_none()
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EXAMPLE_EXISTS", "message": "This run is already an example"},
        )
    count = (
        await db.execute(select(func.count()).select_from(AgentExample).where(AgentExample.agent_id == agent_id))
    ).scalar_one()
    if count >= examples.MAX_EXAMPLES_PER_AGENT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "EXAMPLE_LIMIT",
                "message": f"An agent can have at most {examples.MAX_EXAMPLES_PER_AGENT} examples",
            },
        )

    task, approach, answer = examples.build(run.task, run.steps, run.result)
    example = AgentExample(
        agent_id=agent_id, user_id=current_user.id, run_id=run.id,
        task=task, approach=approach, answer=answer, source=AgentExampleSource.RUN,
    )
    await examples.embed_example(example)
    db.add(example)
    await db.commit()
    await db.refresh(example)
    return {"status": "success", "data": _out(example)}


@router.patch("/{agent_id}/examples/{example_id}", summary="Enable or disable an example")
async def update_example(
    agent_id: str,
    example_id: str,
    body: ExampleUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_single_step_agent(agent_id, current_user.id, db, user=current_user)
    example = await _get_example(agent_id, example_id, db)
    example.is_active = body.is_active
    await db.commit()
    await db.refresh(example)
    return {"status": "success", "data": _out(example)}


@router.delete("/{agent_id}/examples/{example_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an example")
async def delete_example(
    agent_id: str,
    example_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await get_single_step_agent(agent_id, current_user.id, db, user=current_user)
    example = await _get_example(agent_id, example_id, db)
    await db.delete(example)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
