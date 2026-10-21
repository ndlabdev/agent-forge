"""Admin: the Gallery's review queue, reports and takedowns (docs/MARKETPLACE_PLAN.md MK4).

Community versions wait here until a person approves them (unless their
publisher is established and the checks found nothing — gallery/community).
Approving publishes the version; rejecting tells the publisher why. A listing
reported by enough people is hidden until reviewed here. Every decision is in
the admin audit log, and the people it touches are told.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.gallery import review
from app.models.listing import Listing, ListingReport, ListingStatus, ListingVersion, ReviewStatus
from app.models.notification import Notification
from app.models.user import User
from app.services import admin_service

router = APIRouter()


def _publisher_note(listing: Listing, title: str, body: str) -> Notification | None:
    if not listing.owner_user_id:
        return None
    return Notification(user_id=listing.owner_user_id, event="gallery_review", title=title[:200], body=body[:500])


@router.get("/queue", summary="Community versions waiting for review")
async def review_queue(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    rows = (await db.execute(
        select(ListingVersion, Listing, User.email)
        .join(Listing, Listing.id == ListingVersion.listing_id)
        .outerjoin(User, User.id == Listing.owner_user_id)
        .where(ListingVersion.review_status == ReviewStatus.PENDING)
        .order_by(ListingVersion.published_at).limit(100)
    )).all()
    return {"status": "success", "data": [{
        "version_id": v.id, "version": v.version, "submitted_at": v.published_at, "changelog": v.changelog,
        "listing": {"id": x.id, "slug": x.slug, "name": x.name, "summary": x.summary, "description": x.description,
                    "kind": x.kind, "category": x.category, "status": x.status, "owner_org_id": x.owner_org_id},
        "publisher_email": email,
        "snapshot": v.snapshot, "requirements": v.requirements,
        "scan_report": v.scan_report, "flags": review.flags(v.scan_report or {}),
    } for v, x, email in rows]}


async def _pending(db: AsyncSession, version_id: str) -> tuple[ListingVersion, Listing]:
    row = (await db.execute(select(ListingVersion, Listing).join(Listing, Listing.id == ListingVersion.listing_id)
                            .where(ListingVersion.id == version_id).with_for_update())).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "VERSION_NOT_FOUND", "message": "No such version"})
    if row[0].review_status != ReviewStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "ALREADY_DECIDED", "message": "It was decided already"})
    return row[0], row[1]


class Decision(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


@router.post("/versions/{version_id}/approve", summary="Publish a community version")
async def approve_version(version_id: str, request: Request, admin: User = Depends(require_admin),
                          db: AsyncSession = Depends(get_db)) -> dict:
    version, listing = await _pending(db, version_id)
    had = listing.current_version
    version.review_status = ReviewStatus.PUBLISHED
    if version.version > listing.current_version:
        listing.current_version = version.version
    if listing.status in (ListingStatus.IN_REVIEW, ListingStatus.REJECTED):
        listing.status = ListingStatus.PUBLISHED
    listing.review_note = None
    note = _publisher_note(listing, f"{listing.name} is in the Gallery",
                           f"Version {version.version} was approved and is public now.")
    if note:
        db.add(note)
    if had:
        from app.gallery.updates import notify_installers
        await db.flush()
        await notify_installers(db, listing, version.version, version.changelog)
    await admin_service.record_admin_action(db, admin.id, "gallery_approve", "listing", listing.id, request,
                                            {"version": version.version})
    await db.commit()
    return {"status": "success", "data": {"slug": listing.slug, "version": version.version}}


@router.post("/versions/{version_id}/reject", summary="Turn down a community version, saying why")
async def reject_version(version_id: str, body: Decision, request: Request, admin: User = Depends(require_admin),
                         db: AsyncSession = Depends(get_db)) -> dict:
    if not (body.reason or "").strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {"code": "REASON_NEEDED", "message": "Say why"})
    version, listing = await _pending(db, version_id)
    version.review_status = ReviewStatus.REJECTED
    if not listing.current_version:
        listing.status = ListingStatus.REJECTED  # never public; an earlier approved version stays public otherwise
    listing.review_note = body.reason
    note = _publisher_note(listing, f"{listing.name} wasn't approved", body.reason)
    if note:
        db.add(note)
    await admin_service.record_admin_action(db, admin.id, "gallery_reject", "listing", listing.id, request,
                                            {"version": version.version, "reason": body.reason})
    await db.commit()
    return {"status": "success", "data": {"slug": listing.slug, "status": listing.status}}


@router.get("/reports", summary="Listings with open reports")
async def open_reports(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    rows = (await db.execute(
        select(Listing, func.count(ListingReport.id), func.array_agg(ListingReport.reason))
        .join(ListingReport, ListingReport.listing_id == Listing.id)
        .where(ListingReport.resolved_at.is_(None))
        .group_by(Listing.id).order_by(func.count(ListingReport.id).desc()).limit(100)
    )).all()
    details = (await db.execute(select(ListingReport.listing_id, ListingReport.reason, ListingReport.detail,
                                       ListingReport.created_at)
                                .where(ListingReport.resolved_at.is_(None),
                                       ListingReport.listing_id.in_([x.id for x, _, _ in rows]))
                                .order_by(ListingReport.created_at.desc()))).all() if rows else []
    return {"status": "success", "data": [{
        "listing": {"id": x.id, "slug": x.slug, "name": x.name, "status": x.status, "source": x.source},
        "open_reports": n, "reasons": sorted(set(reasons or [])),
        "reports": [{"reason": r, "detail": d, "created_at": c} for lid, r, d, c in details if lid == x.id][:20],
    } for x, n, reasons in rows]}


class Takedown(BaseModel):
    action: Literal["hide", "restore", "remove"]
    reason: str = Field(min_length=3, max_length=1000)


@router.post("/listings/{listing_id}/moderate", summary="Hide, restore or remove a listing")
async def moderate_listing(listing_id: str, body: Takedown, request: Request, admin: User = Depends(require_admin),
                           db: AsyncSession = Depends(get_db)) -> dict:
    listing = await db.get(Listing, listing_id)
    if listing is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "LISTING_NOT_FOUND", "message": "No such listing"})
    if listing.source == "official":
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "OFFICIAL", "message": "An official listing follows its file in the repo (app/gallery/official)"})
    if body.action == "restore" and not listing.current_version:
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "NEVER_APPROVED", "message": "Approve a version first"})
    listing.status = {"hide": ListingStatus.HIDDEN, "restore": ListingStatus.PUBLISHED,
                      "remove": ListingStatus.REMOVED}[body.action]
    listing.review_note = body.reason if body.action != "restore" else None
    # Its open reports are answered by this decision.
    await db.execute(update(ListingReport).where(ListingReport.listing_id == listing.id,
                                                 ListingReport.resolved_at.is_(None))
                     .values(resolved_at=datetime.now(UTC), resolution=body.action))
    if body.action == "remove":
        # Whoever installed it is warned: their copy keeps working, and is theirs to check.
        from sqlalchemy import and_

        from app.models.agent import Agent
        from app.models.listing import ListingInstall
        installs = (await db.execute(select(ListingInstall.user_id, ListingInstall.agent_id).join(
            Agent, and_(Agent.id == ListingInstall.agent_id, Agent.is_active.is_(True)))
            .where(ListingInstall.listing_id == listing.id))).all()
        for user_id, agent_id in installs:
            db.add(Notification(user_id=user_id, agent_id=agent_id, event="gallery_removed",
                                title=f"{listing.name[:120]} was removed from the Gallery",
                                body=f"Reason: {body.reason[:300]} Your copy still works — check its instructions "
                                     "and tools before you run it again."))
    note = _publisher_note(listing, f"{listing.name}: {body.action}d by Heedpilot", body.reason)
    if note:
        db.add(note)
    await admin_service.record_admin_action(db, admin.id, f"gallery_{body.action}", "listing", listing.id, request,
                                            {"reason": body.reason})
    await db.commit()
    return {"status": "success", "data": {"slug": listing.slug, "status": listing.status}}


@router.delete("/reviews/{review_id}", summary="Delete a review that breaks the rules")
async def delete_review(review_id: str, body: Decision, request: Request, admin: User = Depends(require_admin),
                        db: AsyncSession = Depends(get_db)) -> dict:
    from app.models.listing import ListingReview
    if not (body.reason or "").strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {"code": "REASON_NEEDED", "message": "Say why"})
    review = await db.get(ListingReview, review_id)
    if review is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "REVIEW_NOT_FOUND", "message": "No such review"})
    await db.delete(review)
    await admin_service.record_admin_action(db, admin.id, "gallery_review_delete", "listing", review.listing_id, request,
                                            {"review_id": review_id, "reason": body.reason})
    await db.commit()
    return {"status": "success", "data": {"deleted": review_id}}
