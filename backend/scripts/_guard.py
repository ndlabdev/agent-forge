"""Seed scripts make demo data — agents, runs and, in some, reviews and usage
counts that never happened. On a live site that would be fabricated social
proof (docs/MARKETPLACE_PLAN.md §5.7), so they refuse to run there."""

from __future__ import annotations

import sys


def refuse_in_production(script: str) -> None:
    from app.config import get_settings
    if get_settings().APP_ENV.lower() in ("production", "prod"):
        sys.exit(f"{script}: refused — APP_ENV is production. Seed data is for development only.")
