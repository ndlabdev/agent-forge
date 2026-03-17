"""
Master seed script — runs all seed scripts in the correct order.

Usage:
    cd backend
    python -m scripts.seed_all           # Run everything
    python -m scripts.seed_all --skip-marketplace  # Skip marketplace (faster)

Order:
    1. seed_admin       — Admin user
    2. seed_fake_data   — Agents, runs, workflows, credit transactions
    3. seed_marketplace — Marketplace agents + reviews
    4. seed_more_reviews — Extra reviews for pagination
    5. seed_org_data    — Organization, members, invitations
    6. seed_extras      — KB, notifications, schedules, webhooks, versions, audit
"""

import asyncio
import sys
import time


async def run_all(skip_marketplace: bool = False) -> None:
    start = time.monotonic()
    print("=" * 60)
    print("  AgentForge — Full Data Seed")
    print("=" * 60)

    # 1. Admin user
    print("\n── Step 1/6: Admin user ──")
    from scripts.seed_admin import main as seed_admin
    await seed_admin()

    # 2. Agents, runs, workflows
    print("\n── Step 2/6: Agents, runs, workflows ──")
    from scripts.seed_fake_data import seed as seed_fake_data
    await seed_fake_data()

    # 3. Marketplace
    if not skip_marketplace:
        print("\n── Step 3/6: Marketplace agents + reviews ──")
        from scripts.seed_marketplace import seed as seed_marketplace
        await seed_marketplace()

        # 4. Extra reviews
        print("\n── Step 4/6: Extra reviews for pagination ──")
        from scripts.seed_more_reviews import seed as seed_more_reviews
        await seed_more_reviews()
    else:
        print("\n── Step 3-4/6: Skipped (--skip-marketplace) ──")

    # 5. Organization data
    print("\n── Step 5/6: Organization data ──")
    from scripts.seed_org_data import seed as seed_org_data
    await seed_org_data()

    # 6. Extras (KB, notifications, schedules, webhooks, versions, audit)
    print("\n── Step 6/6: KB, notifications, schedules, webhooks, versions, audit ──")
    from scripts.seed_extras import seed as seed_extras
    await seed_extras()

    elapsed = time.monotonic() - start
    print("\n" + "=" * 60)
    print(f"  All seeds complete! ({elapsed:.1f}s)")
    print("=" * 60)


if __name__ == "__main__":
    skip = "--skip-marketplace" in sys.argv
    asyncio.run(run_all(skip_marketplace=skip))
