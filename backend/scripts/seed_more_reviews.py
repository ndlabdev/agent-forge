"""
Seed extra reviews on the first 2 marketplace agents to test pagination (>20 reviews).

Usage:
    cd backend
    python -m scripts.seed_more_reviews
"""

import asyncio
import random
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, func, update

from app.core.database import AsyncSessionFactory
from app.models import Agent, Review, User

COMMENTS = [
    "Really helpful for my daily workflow. Saves me a ton of time every single day.",
    "Solid agent, works great for most tasks I throw at it.",
    "Exceeded my expectations. The output quality is consistently high.",
    "Good but not perfect. Occasionally needs minor manual edits.",
    "Fantastic tool! I use it multiple times a day without issues.",
    "Very reliable. Haven't had a single bad output in weeks of daily use.",
    "Great for quick tasks. Could be better for complex multi-step operations.",
    "Love the tool integration. Makes everything seamless and efficient.",
    "This is exactly what I needed for my team's content pipeline.",
    "Quality is above average. Would recommend to colleagues without hesitation.",
    "Works well for 90% of my use cases. The other 10% need tweaking.",
    "One of the best agents I've tried on this platform so far.",
    "Consistent results every time. Very dependable for production work.",
    "The speed is impressive. Gets things done in seconds.",
    "Perfect for my use case. Couldn't ask for more at this point.",
    "Handles edge cases surprisingly well compared to similar tools.",
    "Clean output, minimal editing needed. A real productivity booster.",
    "Decent performance. Rating 4 because there's always room for improvement.",
    "My go-to agent for this type of work. Highly recommended.",
    "Simple to use, great results. What more could you want?",
    "The best investment of time I've made — setting this up was worth it.",
    "Useful for quick iterations. Helps me prototype ideas much faster.",
    "Not bad at all. Does what it says on the tin reliably.",
    "Impressive accuracy for automated work. Better than I expected.",
    "A solid 4-star agent. Does the job well with minimal fuss.",
    None,
    None,
    None,
]


def random_date(days_ago: int) -> datetime:
    now = datetime.now(timezone.utc)
    delta = timedelta(
        days=random.randint(0, days_ago),
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59),
    )
    return now - delta


async def seed():
    from scripts._guard import refuse_in_production
    refuse_in_production("seed_more_reviews")
    print("Seeding extra reviews for pagination testing...")

    async with AsyncSessionFactory() as session:
        # Get all users
        result = await session.execute(select(User))
        users = result.scalars().all()

        if len(users) < 2:
            print("Need at least 2 users. Run seed_marketplace first.")
            return

        # Get 2 most popular marketplace agents
        result = await session.execute(
            select(Agent)
            .where(Agent.is_public.is_(True), Agent.is_active.is_(True))
            .order_by(Agent.clone_count.desc())
            .limit(2)
        )
        agents = result.scalars().all()

        if not agents:
            print("No marketplace agents found. Run seed_marketplace first.")
            return

        # Get existing reviewer user_ids per agent to avoid duplicates
        total_new = 0
        for agent in agents:
            existing = await session.execute(
                select(Review.user_id).where(Review.agent_id == agent.id)
            )
            existing_user_ids = {row[0] for row in existing.fetchall()}

            # Available reviewers = all users minus agent owner and existing reviewers
            available = [u for u in users if u.id not in existing_user_ids and u.id != agent.user_id]

            if len(available) < 30:
                # Create more fake users
                for i in range(50):
                    fake = User(
                        id=str(uuid.uuid4()),
                        email=f"reviewer.extra.{i}.{agent.id[:6]}@example.com",
                        name=random.choice([
                            "Jordan Rivera", "Taylor Brooks", "Casey Morgan",
                            "Drew Patterson", "Avery Coleman", "Riley Foster",
                            "Morgan Hayes", "Quinn Murphy", "Skyler Reed",
                            "Peyton Wells", "Dakota Stone", "Blair Cooper",
                            "Finley Graham", "Rowan Price", "Sage Mitchell",
                            "Reese Turner", "Hayden Scott", "Cameron Blake",
                            "Parker Young", "Emery Clark", "Lane Harris",
                            "Phoenix Adams", "Marley Nelson", "Harley King",
                            "Jules Wright", "Ash Lopez", "Remy Hill",
                        ]),
                        password_hash="$2b$12$fakehashforseeddataonly000000000000000000000000000",
                        tier="free",
                        credits=100,
                        is_active=True,
                    )
                    session.add(fake)
                    available.append(fake)
                await session.flush()

            # Create 45 reviews per agent (so total > 20 with existing ones)
            target = min(45, len(available))
            reviewers = random.sample(available, target)

            for reviewer in reviewers:
                rating = random.choices([5, 4, 3, 2, 1], weights=[35, 30, 20, 10, 5], k=1)[0]
                review = Review(
                    id=str(uuid.uuid4()),
                    agent_id=agent.id,
                    user_id=reviewer.id,
                    rating=rating,
                    comment=random.choice(COMMENTS),
                    is_edited=random.random() < 0.05,
                    created_at=random_date(30),
                )
                session.add(review)
                total_new += 1

        await session.flush()

        # Refresh cached ratings
        for agent in agents:
            sub = (
                select(
                    func.coalesce(func.avg(Review.rating), 0),
                    func.count(Review.id)
                )
                .where(Review.agent_id == agent.id)
            ).subquery()

            await session.execute(
                update(Agent)
                .where(Agent.id == agent.id)
                .values(
                    avg_rating=func.round(sub.c[0], 2),
                    review_count=sub.c[1]
                )
            )

        await session.commit()
        print(f"Done! Added {total_new} reviews across {len(agents)} agents.")
        for agent in agents:
            print(f"  - {agent.name}")


if __name__ == "__main__":
    asyncio.run(seed())
