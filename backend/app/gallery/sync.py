"""Official listings from the repo's files into the database (docs/MARKETPLACE_PLAN.md MK1).

Run at start (scripts/entrypoint.sh → scripts/sync_gallery.py) and safe to run
again: a listing's card follows its file; a change to what it makes, needs or
is tested with adds a version — a version is never changed, except to record
its example and its test results; a listing whose file is gone is hidden, never deleted (installs
point at it).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.gallery.content import OfficialListing, load_official
from app.models.listing import ListingKind, Listing, ListingStatus, ListingVersion

logger = logging.getLogger(__name__)

# pg_advisory_xact_lock key: two replicas starting at once sync one after the other.
_LOCK_KEY = 0x6A11E2


@dataclass
class SyncReport:
    added: list[str] = field(default_factory=list)
    new_versions: list[str] = field(default_factory=list)
    hidden: list[str] = field(default_factory=list)
    notified: int = 0


async def sync_official(db: AsyncSession, listings: tuple[OfficialListing, ...] | None = None) -> SyncReport:
    listings = load_official() if listings is None else listings
    if db.bind.dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK_KEY})

    report = SyncReport()
    existing = {row.slug: row for row in (await db.execute(
        select(Listing).where(Listing.source == "official"))).scalars()}

    for item in listings:
        row = existing.get(item.slug)
        if row is None:
            row = Listing(slug=item.slug, source="official", current_version=0)
            db.add(row)
            report.added.append(item.slug)
        row.kind, row.category, row.icon = item.kind, item.category, item.icon
        row.name, row.summary, row.description = item.name, item.summary, item.description
        row.status = ListingStatus.PUBLISHED
        await db.flush()

        latest = (await db.execute(
            select(ListingVersion).where(ListingVersion.listing_id == row.id)
            .order_by(ListingVersion.version.desc()).limit(1)
        )).scalar_one_or_none()
        example = item.example.model_dump(mode="json", exclude_none=True) if item.example else None
        tested = item.tested.model_dump(mode="json") if item.tested else None
        digest = item.content_hash()
        if latest is None or latest.content_hash != digest:
            version = (latest.version if latest else 0) + 1
            versioned = item.versioned()
            db.add(ListingVersion(
                listing_id=row.id, version=version, snapshot=versioned["snapshot"],
                requirements=versioned["requirements"], evals=versioned["evals"], example=example, tested=tested,
                content_hash=digest, changelog=item.changelog,
            ))
            row.current_version = version
            if latest is not None:
                report.new_versions.append(f"{item.slug}@{version}")
                # Its installers hear of it; nothing changes on their agents until they choose.
                await db.flush()
                from app.gallery.updates import notify_installers
                report.notified += await notify_installers(db, row, version, item.changelog)
        else:  # a newer real run, or test run, of the same version
            if latest.example != example:
                latest.example = example
            if latest.tested != tested:
                latest.tested = tested

    # Prompt installs still behind (a version from before prompts got drafts,
    # or one offered while they had too many drafts) get it now.
    await db.flush()
    from app.gallery.updates import offer_prompt_updates
    for row in existing.values():
        if row.kind == ListingKind.PROMPT:
            report.notified += await offer_prompt_updates(db, row)

    names = {item.slug for item in listings}
    for slug, row in existing.items():
        if slug not in names and row.status != ListingStatus.HIDDEN:
            row.status = ListingStatus.HIDDEN
            report.hidden.append(slug)

    await db.commit()
    logger.info("gallery_sync added=%s new_versions=%s hidden=%s notified=%s",
                report.added, report.new_versions, report.hidden, report.notified)
    return report
