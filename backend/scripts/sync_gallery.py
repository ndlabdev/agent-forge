"""Sync the official Gallery listings (app/gallery/official) into the database.

Run at start by scripts/entrypoint.sh, and by hand after editing a listing:

    cd backend
    python -m scripts.sync_gallery
"""

import asyncio
import sys

from app.core.database import AsyncSessionFactory, engine
from app.gallery.sync import sync_official


async def main() -> int:
    try:
        async with AsyncSessionFactory() as session:
            report = await sync_official(session)
    finally:
        await engine.dispose()
    print(f"gallery: added {len(report.added)}, new versions {report.new_versions or 'none'}, "
          f"hidden {report.hidden or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
