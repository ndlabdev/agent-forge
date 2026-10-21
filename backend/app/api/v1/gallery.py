"""The Gallery (docs/MARKETPLACE_PLAN.md MK1): browse what can be installed,
check what an install needs from your account, and install it.

Browsing is public (official listings are what Heedpilot wrote). An install
makes your own agent — and the agents its steps run — or a prompt in your
library, from the listing's current version: only the tools you can use,
asking before the ones that act outside unless you say otherwise
(core/marketplace_safety), with the listing's tests when your plan has evals.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, null, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_scope
from app.api.v1.agents import _agent_response_named, new_agent_org
from app.config import get_settings
from app.core import agent_bundle
from app.core.database import get_db
from app.core.marketplace_safety import available_tools, safe_approval_config, split_tools
from app.core.rate_limit import _get_client_ip, check_rate_limit
from app.models.agent import Agent
from app.models.agent_assignment import AgentAssignment
from app.models.eval import EvalSuite
from app.models.listing import CATEGORIES, Listing, ListingInstall, ListingKind, ListingStatus, ListingVersion
from app.models.organization import Organization
from app.models.run import Run, RunStatus
from app.models.secret import Secret
from app.models.user import User
from app.schemas.agent import PIPELINE_PROMPT, AgentExport

router = APIRouter()

USED_BY_DAYS = 30
_LIST_LIMIT = 100


async def gallery_rate_limit(request: Request) -> None:
    await check_rate_limit(f"rl:gallery:{_get_client_ip(request)}", limit=120, window_seconds=60)


# ── what a version makes ─────────────────────────────────────────────────────

def _tools_of(listing: Listing, version: ListingVersion) -> list[str]:
    """Every tool an install of *version* would have, each once, in order."""
    if listing.kind == ListingKind.PROMPT:
        return []
    snapshot = version.snapshot
    seen: dict[str, None] = dict.fromkeys(snapshot.get("tools") or [])
    for step_agent in (snapshot.get("step_agents") or {}).values():
        seen.update(dict.fromkeys(step_agent.get("tools") or []))
    return list(seen)


def _plan_tools() -> dict[str, list[str]]:
    """Tools only some plans have → those plans."""
    tiers = [t.strip() for t in get_settings().BROWSER_TIERS.split(",") if t.strip()]
    return {"browser": tiers}


def _needs_plan(tools: list[str]) -> str | None:
    """The plan an install needs for all its tools ("pro"), or None."""
    for tool, tiers in _plan_tools().items():
        if tool in tools and "free" not in tiers:
            return "business" if tiers == ["business"] else "pro"
    return None


def _default_asks(listing: Listing, version: ListingVersion, tools: list[str]) -> list[str]:
    asked = version.snapshot.get("ask_before") if listing.kind != ListingKind.PROMPT else None
    config = safe_approval_config(tools, {"enabled": True, "tools": asked or []})
    return (config or {}).get("tools", [])


def _card(listing: Listing, version: ListingVersion, used_by: int) -> dict[str, Any]:
    tools = _tools_of(listing, version)
    return {
        "slug": listing.slug,
        "kind": listing.kind,
        "official": listing.source == "official",
        "name": listing.name,
        "summary": listing.summary,
        "category": listing.category,
        "icon": listing.icon,
        "version": version.version,
        "tools": tools,
        "asks_before": _default_asks(listing, version, tools),
        "needs_plan": _needs_plan(tools),
        "tests": len(version.evals or []),
        "tested": version.tested,
        "has_example": bool(version.example),
        "used_by": used_by,
        "updated_at": version.published_at,
    }


# ── queries ──────────────────────────────────────────────────────────────────

def _published():
    return select(Listing, ListingVersion).join(
        ListingVersion, and_(ListingVersion.listing_id == Listing.id,
                             ListingVersion.version == Listing.current_version),
    ).where(Listing.status == ListingStatus.PUBLISHED)


async def _used_by(db: AsyncSession, listing_ids: list[str]) -> dict[str, int]:
    """Different people who ran an install of each listing successfully in the
    last USED_BY_DAYS days (eval runs don't count)."""
    if not listing_ids:
        return {}
    since = datetime.now(UTC) - timedelta(days=USED_BY_DAYS)
    rows = await db.execute(
        select(ListingInstall.listing_id, func.count(func.distinct(Run.user_id)))
        .join(Run, Run.agent_id == ListingInstall.agent_id)
        .where(ListingInstall.listing_id.in_(listing_ids), Run.created_at >= since,
               Run.status == RunStatus.SUCCESS, Run.origin.is_distinct_from("eval"))
        .group_by(ListingInstall.listing_id)
    )
    return dict(rows.all())


def _prefix_query(q: str) -> str | None:
    """Words of *q* as a prefix tsquery ("sum meet" → "sum:* & meet:*"), or None."""
    words = re.findall(r"\w+", q.lower())[:8]
    return " & ".join(f"{w}:*" for w in words) or None


async def _get_published(db: AsyncSession, slug: str) -> tuple[Listing, ListingVersion]:
    row = (await db.execute(_published().where(Listing.slug == slug))).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "LISTING_NOT_FOUND", "message": "Not in the Gallery"})
    return row[0], row[1]


# ── browse ───────────────────────────────────────────────────────────────────

@router.get("", summary="Browse the Gallery", dependencies=[Depends(gallery_rate_limit)])
async def list_gallery(
    kind: Literal["agent", "multi_step", "prompt"] | None = None,
    category: Literal[CATEGORIES] | None = None,  # type: ignore[valid-type]
    q: str | None = Query(default=None, max_length=100),
    sort: Literal["popular", "new", "name"] = "popular",
    db: AsyncSession = Depends(get_db),
) -> dict:
    query = _published()
    if kind:
        query = query.where(Listing.kind == kind)
    tsq = _prefix_query(q) if q else None
    if tsq:
        query = query.where(text("listings.search_tsv @@ to_tsquery('simple', f_unaccent(:tsq))").bindparams(tsq=tsq))

    rows = (await db.execute(query.limit(_LIST_LIMIT * 2))).all()
    # Shelf counts for what's searched, before a shelf is picked.
    counts: dict[str, int] = {}
    for listing, _ in rows:
        counts[listing.category] = counts.get(listing.category, 0) + 1
    if category:
        rows = [r for r in rows if r[0].category == category]

    used = await _used_by(db, [listing.id for listing, _ in rows])
    cards = [_card(listing, version, used.get(listing.id, 0)) for listing, version in rows]
    if sort == "popular":
        cards.sort(key=lambda c: (-c["used_by"], c["name"].lower()))
    elif sort == "new":
        cards.sort(key=lambda c: c["updated_at"], reverse=True)
    else:
        cards.sort(key=lambda c: c["name"].lower())
    return {"status": "success", "data": cards[:_LIST_LIMIT],
            "meta": {"categories": counts, "total": len(cards)}}


@router.get("/{slug}", summary="One Gallery listing", dependencies=[Depends(gallery_rate_limit)])
async def get_listing(slug: str, db: AsyncSession = Depends(get_db)) -> dict:
    listing, version = await _get_published(db, slug)
    used = await _used_by(db, [listing.id])
    data = _card(listing, version, used.get(listing.id, 0))
    snapshot = version.snapshot
    if listing.kind == ListingKind.PROMPT:
        data["prompt"] = {"content": snapshot.get("content", ""), "variables": snapshot.get("variables") or []}
    else:
        data["agent"] = {
            "system_prompt": "" if snapshot.get("pipeline") else snapshot.get("system_prompt", ""),
            "model_preference": snapshot.get("model_preference", "auto"),
            "max_steps": snapshot.get("max_steps", 10),
            "max_budget": snapshot.get("max_budget", 0.5),
            "has_output_schema": bool(snapshot.get("output_schema")),
            "steps": _steps_view(snapshot),
        }
    versions = (await db.execute(
        select(ListingVersion.version, ListingVersion.changelog, ListingVersion.published_at)
        .where(ListingVersion.listing_id == listing.id).order_by(ListingVersion.version.desc()).limit(20)
    )).all()
    data.update(
        description=listing.description,
        requirements=version.requirements or {},
        example=version.example,
        evals=[{"input": c.get("input", ""), "checks": [_check_label(a) for a in c.get("assertions") or []]}
               for c in version.evals or []],
        versions=[{"version": v, "changelog": c, "published_at": p} for v, c, p in versions],
    )
    return {"status": "success", "data": data}


def _steps_view(snapshot: dict) -> list[dict] | None:
    """A multi-step listing's steps as a reader sees them: which agent does what."""
    steps = snapshot.get("pipeline")
    if not steps:
        return None
    agents = snapshot.get("step_agents") or {}

    def agent_view(key: str | None) -> dict | None:
        a = agents.get(key or "")
        return {"name": a.get("name", key), "system_prompt": a.get("system_prompt", ""),
                "tools": a.get("tools") or []} if a else None

    return [{
        "name": s.get("name"),
        "type": s.get("step_type", "agent"),
        "agent": agent_view(s.get("agent_id")),
        "task": s.get("task_template"),
        "branches": [agent_view(b.get("agent_id")) for b in s.get("branches") or []] or None,
        "approval": (s.get("approval") or {}).get("message_template") if s.get("step_type") == "approval" else None,
    } for s in steps]


def _check_label(assertion: dict) -> str:
    kind = assertion.get("type", "")
    detail = assertion.get("criteria") or assertion.get("value") or ""
    return f"{kind}: {detail[:160]}" if detail else kind


# ── install ──────────────────────────────────────────────────────────────────

async def _plan_for(db: AsyncSession, user: User, org_id: str | None) -> str:
    if org_id:
        tier = (await db.execute(select(Organization.tier).where(
            Organization.id == org_id, Organization.is_active.is_(True)))).scalar_one_or_none()
        if tier:
            return tier
    return user.tier


def _tool_status(tools: list[str], available: set[str], plan: str) -> list[dict]:
    gated = _plan_tools()
    out = []
    for tool in tools:
        if tool not in available:
            state = "unavailable"
        elif tool in gated and plan not in gated[tool]:
            state = "needs_plan"
        else:
            state = "ok"
        out.append({"name": tool, "status": state})
    return out


@router.get("/{slug}/check", summary="What installing this needs from your account")
async def check_install(
    slug: str,
    org_agent: bool = False,
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    listing, version = await _get_published(db, slug)
    org_id = (await new_agent_org(db, current_user, True))[0] if org_agent else None
    plan = await _plan_for(db, current_user, org_id)
    tools = _tools_of(listing, version)
    available = await available_tools(current_user.id, org_id) if tools else set()

    wanted = (version.requirements or {}).get("secrets") or []
    have: set[str] = set()
    if wanted:
        from app.core import org_scope
        have = set((await db.execute(select(Secret.name).where(
            Secret.name.in_(wanted), org_scope.usable(Secret, org_scope.Scope(current_user.id, org_id)),
        ))).scalars())

    installs = (await db.execute(
        select(ListingInstall.agent_id, ListingInstall.prompt_template_id, ListingInstall.version,
               ListingInstall.created_at, Agent.name)
        .outerjoin(Agent, and_(Agent.id == ListingInstall.agent_id, Agent.is_active.is_(True)))
        .where(ListingInstall.listing_id == listing.id, ListingInstall.user_id == current_user.id)
        .order_by(ListingInstall.created_at.desc()).limit(10)
    )).all()

    tests = len(version.evals or [])
    return {"status": "success", "data": {
        "plan": plan,
        "tools": _tool_status(tools, available, plan),
        "asks_before": _default_asks(listing, version, tools),
        "secrets": [{"name": s, "have": s in have} for s in wanted],
        "knowledge": (version.requirements or {}).get("knowledge"),
        "tests": tests,
        "tests_available": tests > 0 and plan != "free",
        "installs": [{"agent_id": a, "prompt_template_id": p, "version": v, "created_at": c, "name": n}
                     for a, p, v, c, n in installs if a is None or n is not None],
    }}


class InstallBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    # The tools it asks before using; left out, every tool that acts outside.
    ask_before: list[str] | None = Field(default=None, max_length=50)
    add_tests: bool = True
    org_agent: bool = False


@router.post("/{slug}/install", status_code=status.HTTP_201_CREATED, summary="Install a Gallery listing")
async def install_listing(
    slug: str,
    body: InstallBody,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:gallery_install:{current_user.id}", limit=10, window_seconds=60)
    listing, version = await _get_published(db, slug)
    if listing.kind == ListingKind.PROMPT:
        return await _install_prompt(db, current_user, listing, version, body)

    org_id, member = await new_agent_org(db, current_user, body.org_agent)
    plan = await _plan_for(db, current_user, org_id)
    spec = AgentExport.model_validate({"name": listing.name, **{
        k: v for k, v in version.snapshot.items() if k != "ask_before"}})
    all_tools = _tools_of(listing, version)
    states = {t["name"]: t["status"] for t in _tool_status(all_tools, await available_tools(current_user.id, org_id), plan)}
    usable = {t for t, s in states.items() if s == "ok"}
    asked = set(_default_asks(listing, version, all_tools) if body.ask_before is None else body.ask_before)

    def make(fields: dict) -> Agent:
        kept, _ = split_tools(fields.pop("tools", None), usable)
        ask = [t for t in kept if t in asked]
        return Agent(user_id=current_user.id, org_id=org_id, tools=kept,
                     approval_config={"enabled": True, "tools": ask, "timeout_seconds": 3600} if ask else None,
                     **fields)

    def fields_of(agent_spec) -> dict:
        data = agent_spec.model_dump(include={"name", "description", "system_prompt", "model_preference",
                                              "tools", "max_steps", "max_budget", "output_schema"})
        data["guardrails"] = agent_spec.guardrails.model_dump() if agent_spec.guardrails else None
        return data

    made: list[Agent] = []
    if spec.pipeline:
        copies = {key: make(fields_of(step_agent)) for key, step_agent in (spec.step_agents or {}).items()}
        db.add_all(copies.values())
        await db.flush()
        made.extend(copies.values())
        steps = [step.model_dump(exclude_none=True) for step in spec.pipeline]
        agent = Agent(user_id=current_user.id, org_id=org_id, name=body.name or listing.name,
                      description=listing.summary, system_prompt=PIPELINE_PROMPT, model_preference="auto",
                      tools=[], pipeline=agent_bundle.rewire(steps, {k: c.id for k, c in copies.items()}))
    else:
        fields = fields_of(spec)
        fields.update(name=body.name or listing.name, description=fields.get("description") or listing.summary,
                      pipeline=null())
        agent = make(fields)
    db.add(agent)
    await db.flush()
    made.append(agent)
    if org_id and member is not None and member.role == "member":
        # Its maker manages them — as shares an admin can take back (core/agent_access).
        db.add_all([AgentAssignment(org_id=org_id, agent_id=a.id, user_id=current_user.id, level="manage")
                    for a in made])

    tests, tests_skipped = 0, None
    if version.evals and body.add_tests:
        if plan == "free":
            tests_skipped = "Tests come with the Pro and Business plans."
        else:
            from app.api.v1.eval_harness import _check_cases_fit
            from app.schemas.eval import EvalSuiteCreate
            suite = EvalSuiteCreate(name=f"{listing.name} — Gallery tests",
                                    description=f"From the Gallery: {listing.name}, version {version.version}.",
                                    cases=version.evals)
            cases = [c.model_dump() for c in suite.cases]
            if spec.pipeline:  # a multi-step agent is judged on its final answer only
                _check_cases_fit(agent, cases)
            db.add(EvalSuite(agent_id=agent.id, user_id=current_user.id, name=suite.name,
                             description=suite.description, cases=cases))
            tests = len(cases)

    db.add(ListingInstall(listing_id=listing.id, version=version.version, user_id=current_user.id,
                          org_id=org_id, agent_id=agent.id))
    await db.commit()
    await db.refresh(agent)

    if org_id:
        from app.utils.activity import record_activity
        await record_activity(db, org_id=org_id, actor_id=current_user.id, event_type="agent.created",
                              target_type="agent", target_id=agent.id, target_name=agent.name,
                              summary=f"added agent {agent.name} from the Gallery")
        await db.commit()

    response = await _agent_response_named(db, agent)
    response["meta"] = {
        "left_out": [t for t, s in states.items() if s == "unavailable"],
        "needs_plan": [t for t, s in states.items() if s == "needs_plan"],
        "asks_before": [t for t in all_tools if t in asked and t in usable],
        "tests": tests,
        "tests_skipped": tests_skipped,
    }
    return response


async def _install_prompt(db: AsyncSession, user: User, listing: Listing, version: ListingVersion,
                          body: InstallBody) -> dict:
    from app.models.prompt_template import PromptTemplate, PromptTemplateVersion
    from app.schemas.prompt_template import MAX_NAME_LEN as NAME_MAX, PromptTemplateCreate
    from app.services.prompt_render import content_hash, estimate_tokens
    spec = PromptTemplateCreate.model_validate({"name": body.name or listing.name, **version.snapshot})

    taken = set((await db.execute(select(PromptTemplate.name).where(
        PromptTemplate.user_id == user.id, PromptTemplate.org_id.is_(None),
        PromptTemplate.name.like(f"{spec.name[:NAME_MAX - 4]}%"),
    ))).scalars())
    name = spec.name
    for n in range(2, 100):
        if name not in taken:
            break
        name = f"{spec.name[:NAME_MAX - 4]} {n}"
    else:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "NAME_CLASH", "message": "Rename one of your prompts first"})

    template = PromptTemplate(user_id=user.id, org_id=None, name=name, description=listing.summary,
                              category=listing.category, icon=listing.icon, tags=list(spec.tags),
                              current_version=1, is_public=False)
    db.add(template)
    await db.flush()
    db.add(PromptTemplateVersion(
        template_id=template.id, version=1, content=spec.content,
        variables=[v.model_dump() for v in spec.variables], estimated_tokens=estimate_tokens(spec.content),
        content_hash=content_hash(spec.content), changelog=f"From the Gallery: {listing.slug} v{version.version}",
        created_by=user.id,
    ))
    db.add(ListingInstall(listing_id=listing.id, version=version.version, user_id=user.id,
                          prompt_template_id=template.id))
    await db.commit()
    return {"status": "success",
            "data": {"kind": "prompt", "prompt_template_id": template.id, "name": name},
            "meta": {"left_out": [], "needs_plan": [], "asks_before": [], "tests": 0, "tests_skipped": None}}


# ── updates (MK3) ────────────────────────────────────────────────────────────

@router.get("/installs/updates", summary="Your installs with a newer version waiting")
async def list_updates(
    agent_id: str | None = Query(default=None, max_length=64),
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.gallery import updates
    return {"status": "success", "data": await updates.pending(db, current_user.id, agent_id)}


@router.get("/installs/{install_id}/diff", summary="What updating an install changes")
async def update_diff(
    install_id: str,
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.gallery import updates
    install, listing = await updates.own_install(db, install_id, current_user.id)
    return {"status": "success", "data": await updates.diff(db, install, listing)}


@router.post("/installs/{install_id}/update", summary="Update an installed agent to the listing's current version")
async def apply_update(
    install_id: str,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:gallery_update:{current_user.id}", limit=10, window_seconds=60)
    from app.gallery import updates
    install, listing = await updates.own_install(db, install_id, current_user.id)
    if install.version >= listing.current_version:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "UP_TO_DATE", "message": "It already has the current version"})
    result = await updates.apply(db, install, listing, current_user)
    response = await _agent_response_named(db, result["agent"])
    response["meta"] = {k: v for k, v in result.items() if k != "agent"}
    return response


@router.post("/installs/{install_id}/dismiss", summary="Skip the current version of an install")
async def dismiss_update(
    install_id: str,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.gallery import updates
    install, listing = await updates.own_install(db, install_id, current_user.id)
    install.dismissed_version = listing.current_version
    await db.commit()
    return {"status": "success", "data": {"dismissed_version": install.dismissed_version}}
