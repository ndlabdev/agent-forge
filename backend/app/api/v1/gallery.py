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
# Reviews come from people who used it: this many successful runs of their install.
REVIEW_AFTER_RUNS = 3
# Bayesian rating: as if every listing also had RATING_PRIOR reviews of
# RATING_PRIOR_MEAN (the middle of 1–5) — one lucky 5-star review can't
# outrank many good ones. A fixed neutral prior: the average of everyone's
# reviews is mostly high, and would barely hold a single review back.
RATING_PRIOR = 5
RATING_PRIOR_MEAN = 3.0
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


def _card(listing: Listing, version: ListingVersion, used_by: int, publisher: str = "Heedpilot",
          rating: dict | None = None) -> dict[str, Any]:
    tools = _tools_of(listing, version)
    return {
        "publisher": publisher,
        "rating": rating,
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


async def _publishers(db: AsyncSession, listings: list[Listing]) -> dict[str, str]:
    """Who each listing is by, as public pages say it: Heedpilot, an organization's
    name, or a person's public name (never an account id or full name)."""
    from app.core.marketplace_safety import shown_name
    out = {listing.id: "Heedpilot" for listing in listings if listing.source == "official"}
    users = {x.owner_user_id for x in listings if x.source != "official" and not x.owner_org_id and x.owner_user_id}
    orgs = {x.owner_org_id for x in listings if x.source != "official" and x.owner_org_id}
    names_u = {u.id: shown_name(u) for u in (await db.execute(select(User).where(User.id.in_(users)))).scalars()} if users else {}
    names_o = dict((await db.execute(select(Organization.id, Organization.name).where(Organization.id.in_(orgs)))).all()) if orgs else {}
    for listing in listings:
        if listing.source != "official":
            out[listing.id] = (names_o.get(listing.owner_org_id) if listing.owner_org_id
                               else names_u.get(listing.owner_user_id)) or "A Heedpilot user"
    return out


async def _ratings(db: AsyncSession, listing_ids: list[str]) -> dict[str, dict]:
    """Average, count and the Bayesian score of each listing's reviews."""
    from app.models.listing import ListingReview
    if not listing_ids:
        return {}
    rows = (await db.execute(select(ListingReview.listing_id, func.avg(ListingReview.rating), func.count())
                             .where(ListingReview.listing_id.in_(listing_ids)).group_by(ListingReview.listing_id))).all()
    return {lid: {"average": round(float(avg), 2), "count": n,
                  "score": round((RATING_PRIOR * RATING_PRIOR_MEAN + float(avg) * n) / (RATING_PRIOR + n), 3)}
            for lid, avg, n in rows}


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
    source: Literal["official", "community"] | None = None,
    category: Literal[CATEGORIES] | None = None,  # type: ignore[valid-type]
    q: str | None = Query(default=None, max_length=100),
    sort: Literal["popular", "rating", "new", "name"] = "popular",
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.models.listing import ListingReview
    query = _published()
    if kind:
        query = query.where(Listing.kind == kind)
    if source:
        query = query.where(Listing.source == source)
    tsq = _prefix_query(q) if q else None
    if tsq:
        query = query.where(text("listings.search_tsv @@ to_tsquery('simple', f_unaccent(:tsq))").bindparams(tsq=tsq))

    # Shelf counts for what's searched, before a shelf is picked.
    found = query.with_only_columns(Listing.id, Listing.category).subquery()
    counts = dict((await db.execute(select(found.c.category, func.count()).group_by(found.c.category))).all())
    total = sum(counts.values())
    if category:
        query = query.where(Listing.category == category)

    # Sorted in the database, so it stays right however many listings there are.
    since = datetime.now(UTC) - timedelta(days=USED_BY_DAYS)
    used = (select(ListingInstall.listing_id.label("lid"), func.count(func.distinct(Run.user_id)).label("n"))
            .join(Run, Run.agent_id == ListingInstall.agent_id)
            .where(Run.created_at >= since, Run.status == RunStatus.SUCCESS, Run.origin.is_distinct_from("eval"))
            .group_by(ListingInstall.listing_id).subquery())
    rated = (select(ListingReview.listing_id.label("lid"), func.avg(ListingReview.rating).label("avg"),
                    func.count().label("n")).group_by(ListingReview.listing_id).subquery())
    used_n = func.coalesce(used.c.n, 0)
    rated_n = func.coalesce(rated.c.n, 0)
    score = (RATING_PRIOR * RATING_PRIOR_MEAN + func.coalesce(rated.c.avg, 0) * rated_n) / (RATING_PRIOR + rated_n)
    query = (query.outerjoin(used, used.c.lid == Listing.id).outerjoin(rated, rated.c.lid == Listing.id)
             .add_columns(used_n, rated.c.avg, rated_n, score))
    order = {
        "popular": (used_n.desc(), score.desc(), func.lower(Listing.name)),
        "rating": (score.desc(), rated_n.desc(), func.lower(Listing.name)),
        "new": (ListingVersion.published_at.desc(), func.lower(Listing.name)),
        "name": (func.lower(Listing.name),),
    }[sort]
    rows = (await db.execute(query.order_by(*order).limit(_LIST_LIMIT))).all()

    by = await _publishers(db, [row[0] for row in rows])
    cards = [_card(listing, version, int(n_used), by[listing.id],
                   {"average": round(float(avg), 2), "count": int(n_rated), "score": round(float(sc), 3)} if n_rated else None)
             for listing, version, n_used, avg, n_rated, sc in rows]
    return {"status": "success", "data": cards, "meta": {"categories": counts, "total": total}}


@router.get("/{slug}", summary="One Gallery listing", dependencies=[Depends(gallery_rate_limit)])
async def get_listing(slug: str, db: AsyncSession = Depends(get_db)) -> dict:
    listing, version = await _get_published(db, slug)
    used = await _used_by(db, [listing.id])
    by = await _publishers(db, [listing])
    data = _card(listing, version, used.get(listing.id, 0), by[listing.id], (await _ratings(db, [listing.id])).get(listing.id))
    if listing.source != "official":
        # What it was checked for, as anyone may see: the sites it names.
        data["names_sites"] = [d["domain"] for d in (version.scan_report or {}).get("domains") or []]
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


async def _app_tools(db: AsyncSession, user_id: str, org_id: str | None, keys: list[str]) -> list[dict]:
    """The apps a listing works with (requirements.apps): whether the new
    agent's space has each connected (signed in), and its tools that are on —
    those join the agent as it's installed (docs/CONNECTIONS_PLAN.md CN3)."""
    from app.models.mcp_server import McpServer, McpServerTool
    from app.tools.mcp.directory import entry
    if not keys:
        return []
    space = (McpServer.org_id == org_id) if org_id else and_(McpServer.user_id == user_id, McpServer.org_id.is_(None))
    rows = (await db.execute(
        select(McpServer.app_key, McpServerTool.call_name)
        .outerjoin(McpServerTool, and_(McpServerTool.server_id == McpServer.id, McpServerTool.state == "approved",
                                       McpServerTool.is_enabled.is_(True)))
        .where(McpServer.is_active.is_(True), McpServer.app_key.in_(keys), McpServer.needs_sign_in.is_(False), space)
    )).all()
    connected: set[str] = set()
    tools: dict[str, set[str]] = {k: set() for k in keys}
    for key, call_name in rows:
        connected.add(key)
        if call_name:
            tools[key].add(call_name)
    return [{"key": k, "name": e["name"], "icon": e["icon"], "connected": k in connected, "tools": sorted(tools[k])}
            for k in keys if (e := entry(k)) is not None]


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
        "apps": [{**a, "tools": len(a["tools"])} for a in await _app_tools(
            db, current_user.id, org_id, (version.requirements or {}).get("apps") or [])],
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
    apps = await _app_tools(db, current_user.id, org_id, (version.requirements or {}).get("apps") or [])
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
        # The tools of the apps it works with that this space has connected (each asks first as set there).
        for app in apps:
            agent.tools = [*(agent.tools or []), *(t for t in app["tools"] if t not in (agent.tools or []))]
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
    from app.utils.activity import record_activity
    await record_activity(db, org_id=org_id, actor_id=current_user.id, event_type="agent.created",
                          target_type="agent", target_id=agent.id, target_name=agent.name,
                          summary=f"added agent {agent.name} from the Gallery",
                          metadata={"via": "gallery", "listing": listing.name})
    await db.commit()
    await db.refresh(agent)

    response = await _agent_response_named(db, agent)
    response["meta"] = {
        "left_out": [t for t, s in states.items() if s == "unavailable"],
        "needs_plan": [t for t, s in states.items() if s == "needs_plan"],
        "asks_before": [t for t in all_tools if t in asked and t in usable],
        "tests": tests,
        "tests_skipped": tests_skipped,
        # Apps it works with: added (their tools that are on), or not connected here yet.
        "apps": [{"key": a["key"], "name": a["name"], "connected": a["connected"],
                  "added": len(a["tools"]) if not spec.pipeline else 0} for a in apps],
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
                              current_version=1)
    db.add(template)
    await db.flush()
    variables = [v.model_dump() for v in spec.variables]
    db.add(PromptTemplateVersion(
        template_id=template.id, version=1, content=spec.content,
        variables=variables, estimated_tokens=estimate_tokens(spec.content),
        content_hash=content_hash(spec.content, variables), changelog=f"From the Gallery: {listing.slug} v{version.version}",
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


# ── community publishing (MK4) ───────────────────────────────────────────────

class PublishBody(BaseModel):
    agent_id: str | None = Field(default=None, max_length=64)
    prompt_template_id: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=3, max_length=200)
    summary: str = Field(min_length=10, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    category: Literal[CATEGORIES]  # type: ignore[valid-type]
    icon: str | None = Field(default=None, pattern=r"^i-lucide-[a-z0-9-]+$", max_length=50)
    changelog: str | None = Field(default=None, max_length=1000)


async def _what_to_publish(db: AsyncSession, user: User, body: PublishBody) -> tuple[Agent | None, str | None, str | None]:
    """(the agent, or the prompt's id; the organization it's published for). An
    organization's agent or prompt goes out under its name — its owner's or an
    admin's call (docs/ORG_PLAN.md §7.4)."""
    if bool(body.agent_id) == bool(body.prompt_template_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {
            "code": "ONE_SOURCE", "message": "Publish either an agent or a prompt"})
    from app.api.v1.agents import _require_org_manager
    if body.agent_id:
        from app.api.deps import get_owned_agent
        agent = await get_owned_agent(body.agent_id, user.id, db)
        await _require_org_manager(db, agent.org_id, user.id, "publish its agents to the Gallery")
        return agent, None, agent.org_id
    from app.api.v1.prompt_templates import _get_template_or_404
    template = await _get_template_or_404(body.prompt_template_id, user, db, manage=True)
    await _require_org_manager(db, template.org_id, user.id, "publish its prompts to the Gallery")
    return None, template.id, template.org_id


@router.post("/publishing/preview", summary="Exactly what publishing would make public, and what the checks find")
async def preview_listing(
    body: PublishBody,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:gallery_preview:{current_user.id}", limit=30, window_seconds=60)
    from app.gallery import community
    agent, prompt_id, _ = await _what_to_publish(db, current_user, body)
    prepared = await community.prepare(db, current_user, agent=agent, prompt_id=prompt_id,
                                       meta=body.model_dump(), run_llm=False)
    report = prepared["report"]
    return {"status": "success", "data": {
        "kind": prepared["kind"], "snapshot": prepared["snapshot"], "requirements": prepared["requirements"],
        "blocking": prepared["blocking"],
        # The model's review runs on submit (it costs a call); the rest is known now.
        "flags": [f for f in prepared["flags"] if not f.startswith(("no model", "the model"))],
        "left_out_tools": report["left_out_tools"],
        "names_sites": [d["domain"] for d in report["domains"]],
        "auto_publish_possible": await community.approved_count(db, current_user.id) >= 3,
    }}


@router.post("/publishing", status_code=status.HTTP_201_CREATED, summary="Publish an agent or prompt to the Gallery")
async def publish_listing(
    body: PublishBody,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:gallery_publish:{current_user.id}", limit=10, window_seconds=3600)
    if not current_user.is_verified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "VERIFY_EMAIL", "message": "Verify your e-mail address before you publish"})
    from app.gallery import community, review
    agent, prompt_id, org_id = await _what_to_publish(db, current_user, body)
    listing, version = await community.submit(db, current_user, agent=agent, prompt_id=prompt_id, org_id=org_id,
                                              meta=body.model_dump(), changelog=body.changelog)
    from app.utils.activity import record_activity
    await record_activity(
        db, org_id=org_id, actor_id=current_user.id,
        event_type="agent.published" if agent is not None else "prompt.published",
        target_type="agent" if agent is not None else "prompt",
        target_id=agent.id if agent is not None else prompt_id, target_name=listing.name,
        summary=f"sent {listing.name} to the Gallery (version {version.version})",
        metadata={"version": version.version, "slug": listing.slug})
    await db.commit()
    return {"status": "success", "data": {
        "slug": listing.slug, "listing_status": listing.status, "version": version.version,
        "review_status": version.review_status, "flags": review.flags(version.scan_report or {}),
    }}


@router.get("/publishing/mine", summary="What you publish, and where each listing stands")
async def my_listings(
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.gallery import review
    listings = (await db.execute(select(Listing).where(
        Listing.owner_user_id == current_user.id, Listing.source == "community")
        .order_by(Listing.updated_at.desc()).limit(100))).scalars().all()
    versions = (await db.execute(select(ListingVersion).where(
        ListingVersion.listing_id.in_([x.id for x in listings])).order_by(ListingVersion.version.desc()))).scalars().all() \
        if listings else []
    latest: dict[str, ListingVersion] = {}
    for v in versions:
        latest.setdefault(v.listing_id, v)
    return {"status": "success", "data": [{
        "slug": x.slug, "name": x.name, "kind": x.kind, "status": x.status, "review_note": x.review_note,
        "current_version": x.current_version,
        "latest": {"version": latest[x.id].version, "review_status": latest[x.id].review_status,
                   "flags": review.flags(latest[x.id].scan_report or {})} if x.id in latest else None,
        "source_agent_id": x.source_agent_id, "source_prompt_id": x.source_prompt_id,
    } for x in listings]}


@router.post("/publishing/{slug}/unpublish", summary="Take your listing out of the Gallery")
async def unpublish_listing(
    slug: str,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    listing = (await db.execute(select(Listing).where(
        Listing.slug == slug, Listing.source == "community", Listing.owner_user_id == current_user.id))).scalar_one_or_none()
    if listing is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "LISTING_NOT_FOUND", "message": "Not one of your listings"})
    listing.status = ListingStatus.REMOVED
    listing.review_note = "Taken out by its publisher."
    await db.commit()
    return {"status": "success", "data": {"slug": slug, "status": listing.status}}


class ReportBody(BaseModel):
    reason: Literal["harmful", "steals_data", "misleading", "spam", "privacy", "other"]
    detail: str | None = Field(default=None, max_length=1000)


@router.post("/{slug}/report", status_code=status.HTTP_201_CREATED, summary="Report a community listing")
async def report_listing(
    slug: str,
    body: ReportBody,
    current_user: User = Depends(require_scope("agents:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:gallery_report:{current_user.id}", limit=10, window_seconds=3600)
    from sqlalchemy.exc import IntegrityError

    from app.models.listing import REPORTS_TO_HIDE, ListingReport
    listing, _ = await _get_published(db, slug)
    if listing.source == "official":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {
            "code": "OFFICIAL", "message": "Official listings are ours — tell us through support"})
    if listing.owner_user_id == current_user.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {"code": "YOURS", "message": "You publish this one"})
    db.add(ListingReport(listing_id=listing.id, user_id=current_user.id, reason=body.reason, detail=body.detail))
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "ALREADY_REPORTED", "message": "You reported it already"})
    open_reports = (await db.execute(select(func.count()).select_from(ListingReport).where(
        ListingReport.listing_id == listing.id, ListingReport.resolved_at.is_(None)))).scalar_one()
    hidden = open_reports >= REPORTS_TO_HIDE
    if hidden:
        # Out of sight until a person looks (admin queue): installs keep working.
        listing.status = ListingStatus.HIDDEN
        listing.review_note = f"Hidden after {open_reports} reports, until we review it."
    await db.commit()
    return {"status": "success", "data": {"reported": True, "hidden": hidden}}



# ── verified reviews (MK4) ───────────────────────────────────────────────────

async def _runs_of_install(db: AsyncSession, listing_id: str, user_id: str) -> int:
    """Successful runs (not evals) this person made of agents they installed from the listing."""
    return (await db.execute(
        select(func.count()).select_from(Run).join(ListingInstall, ListingInstall.agent_id == Run.agent_id)
        .where(ListingInstall.listing_id == listing_id, ListingInstall.user_id == user_id,
               Run.user_id == user_id, Run.status == RunStatus.SUCCESS, Run.origin.is_distinct_from("eval"))
    )).scalar_one()


def _review_out(review, by: str) -> dict[str, Any]:
    return {"id": review.id, "rating": review.rating, "comment": review.comment, "version": review.version,
            "by": by, "created_at": review.created_at, "updated_at": review.updated_at}


@router.get("/{slug}/reviews", summary="Reviews of a listing, by people who used it",
            dependencies=[Depends(gallery_rate_limit)])
async def list_reviews(slug: str, limit: int = Query(default=20, ge=1, le=50), db: AsyncSession = Depends(get_db)) -> dict:
    from app.core.marketplace_safety import shown_name
    from app.models.listing import ListingReview
    listing, _ = await _get_published(db, slug)
    rows = (await db.execute(select(ListingReview, User).join(User, User.id == ListingReview.user_id)
                             .where(ListingReview.listing_id == listing.id)
                             .order_by(ListingReview.created_at.desc()).limit(limit))).all()
    return {"status": "success", "data": [_review_out(r, shown_name(u)) for r, u in rows],
            "meta": {"rating": (await _ratings(db, [listing.id])).get(listing.id)}}


@router.get("/{slug}/reviews/mine", summary="Your review, and whether you can write one")
async def my_review(slug: str, current_user: User = Depends(require_scope("agents:read")),
                    db: AsyncSession = Depends(get_db)) -> dict:
    from app.core.marketplace_safety import shown_name
    from app.models.listing import ListingReview
    listing, _ = await _get_published(db, slug)
    review = (await db.execute(select(ListingReview).where(
        ListingReview.listing_id == listing.id, ListingReview.user_id == current_user.id))).scalar_one_or_none()
    runs = await _runs_of_install(db, listing.id, current_user.id)
    yours = listing.owner_user_id == current_user.id
    return {"status": "success", "data": {
        "review": _review_out(review, shown_name(current_user)) if review else None,
        "runs": runs, "needed": REVIEW_AFTER_RUNS, "yours": yours,
        "can_review": not yours and runs >= REVIEW_AFTER_RUNS,
    }}


class ReviewBody(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


@router.put("/{slug}/reviews/mine", summary="Write or change your review")
async def write_review(slug: str, body: ReviewBody, current_user: User = Depends(require_scope("agents:write")),
                       db: AsyncSession = Depends(get_db)) -> dict:
    await check_rate_limit(f"rl:gallery_review:{current_user.id}", limit=20, window_seconds=3600)
    from app.core.marketplace_safety import shown_name
    from app.models.listing import ListingReview
    listing, version = await _get_published(db, slug)
    if listing.owner_user_id == current_user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "YOURS", "message": "You can't review what you publish"})
    if await _runs_of_install(db, listing.id, current_user.id) < REVIEW_AFTER_RUNS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "USE_FIRST",
            "message": f"Reviews come from people who used it: install it and run it successfully "
                       f"{REVIEW_AFTER_RUNS} times first."})
    comment = (body.comment or "").strip() or None
    if comment:
        from app.core.guardrails import find_pii
        if find_pii(comment, ("email", "phone", "secret")):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {
                "code": "PERSONAL_DATA", "message": "Leave e-mail addresses, phone numbers and keys out of a review"})
    review = (await db.execute(select(ListingReview).where(
        ListingReview.listing_id == listing.id, ListingReview.user_id == current_user.id))).scalar_one_or_none()
    if review is None:
        review = ListingReview(listing_id=listing.id, user_id=current_user.id, version=version.version,
                               rating=body.rating, comment=comment)
        db.add(review)
    else:
        review.rating, review.comment, review.version = body.rating, comment, version.version
    await db.commit()
    await db.refresh(review)
    return {"status": "success", "data": _review_out(review, shown_name(current_user))}


@router.delete("/{slug}/reviews/mine", status_code=status.HTTP_204_NO_CONTENT, summary="Delete your review")
async def delete_review(slug: str, current_user: User = Depends(require_scope("agents:write")),
                        db: AsyncSession = Depends(get_db)) -> None:
    from sqlalchemy import delete

    from app.models.listing import ListingReview
    listing = (await db.execute(select(Listing).where(Listing.slug == slug))).scalar_one_or_none()
    if listing is not None:
        await db.execute(delete(ListingReview).where(
            ListingReview.listing_id == listing.id, ListingReview.user_id == current_user.id))
        await db.commit()
