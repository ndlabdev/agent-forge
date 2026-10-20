"""
Seed script to populate marketplace with public agents and reviews.

Usage:
    cd backend
    python -m scripts.seed_marketplace
"""

import asyncio
import random
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select, func, update

from app.core.database import AsyncSessionFactory, engine
from app.models import Agent, Review, User

# ── Fake reviewer names ─────────────────────────────────────────────────
REVIEWER_NAMES = [
    "Alex Chen", "Sarah Johnson", "Marcus Lee", "Emily Davis",
    "James Wilson", "Priya Patel", "Ryan Kim", "Lisa Thompson",
    "David Garcia", "Anna Kowalski", "Tom Nguyen", "Rachel Brown",
    "Kevin Zhang", "Maria Rodriguez", "Chris Taylor", "Sophie Martin",
]

# ── Marketplace agent templates ──────────────────────────────────────────
MARKETPLACE_AGENTS = [
    {
        "name": "SEO Content Writer",
        "description": "Creates SEO-optimized blog posts, meta descriptions, and content strategies. Analyzes keyword density and suggests improvements for better search rankings.",
        "system_prompt": "You are an expert SEO content writer. Create well-structured, keyword-optimized content that ranks well on search engines while maintaining readability and engagement.",
        "tools": ["web_search", "web_scrape"],
        "model_preference": "claude-sonnet-5-5",
        "total_runs": 1847,
        "success_rate": Decimal("94.00"),
        "clone_count": 234,
    },
    {
        "name": "Full-Stack Code Reviewer",
        "description": "Comprehensive code review agent that checks for security vulnerabilities, performance bottlenecks, and best practices across frontend and backend code.",
        "system_prompt": "You are a senior full-stack engineer performing thorough code reviews. Check for OWASP top 10 vulnerabilities, performance issues, type safety, and adherence to clean code principles.",
        "tools": ["code_interpreter", "file_read"],
        "model_preference": "claude-opus-5-5",
        "total_runs": 3421,
        "success_rate": Decimal("97.00"),
        "clone_count": 567,
    },
    {
        "name": "Customer Support Agent",
        "description": "Handles customer inquiries with empathy and precision. Routes complex issues, drafts professional responses, and tracks resolution status.",
        "system_prompt": "You are a customer support specialist. Respond to inquiries professionally, resolve issues efficiently, and escalate when needed. Always maintain a friendly and helpful tone.",
        "tools": ["web_search", "email_send"],
        "model_preference": "claude-haiku-4-5-20251001",
        "total_runs": 12453,
        "success_rate": Decimal("91.00"),
        "clone_count": 891,
    },
    {
        "name": "Data Pipeline Builder",
        "description": "Designs and generates ETL pipelines, data transformations, and SQL queries. Supports PostgreSQL, MySQL, and BigQuery dialects.",
        "system_prompt": "You are a data engineer. Design efficient data pipelines, write optimized SQL queries, and create data transformation logic. Focus on scalability and data quality.",
        "tools": ["code_interpreter", "file_read", "file_create"],
        "model_preference": "claude-sonnet-5-5",
        "total_runs": 956,
        "success_rate": Decimal("89.00"),
        "clone_count": 145,
    },
    {
        "name": "API Documentation Writer",
        "description": "Generates comprehensive API documentation from code, including endpoint descriptions, request/response examples, and authentication guides.",
        "system_prompt": "You are a technical writer specializing in API documentation. Create clear, comprehensive docs with examples, error codes, and authentication guides following OpenAPI standards.",
        "tools": ["code_interpreter", "file_read", "file_create"],
        "model_preference": "claude-sonnet-5-5",
        "total_runs": 634,
        "success_rate": Decimal("96.00"),
        "clone_count": 178,
    },
    {
        "name": "Market Research Analyst",
        "description": "Conducts comprehensive market research, competitor analysis, and trend identification. Generates actionable reports with data-driven insights.",
        "system_prompt": "You are a market research analyst. Conduct thorough market analysis, identify trends, analyze competitors, and deliver actionable insights backed by data.",
        "tools": ["web_search", "web_scrape", "file_create"],
        "model_preference": "claude-opus-5-5",
        "total_runs": 2103,
        "success_rate": Decimal("92.00"),
        "clone_count": 412,
    },
    {
        "name": "Email Campaign Manager",
        "description": "Creates email marketing campaigns with A/B testing suggestions, subject line optimization, and audience segmentation strategies.",
        "system_prompt": "You are an email marketing expert. Design high-converting email campaigns with optimized subject lines, compelling copy, and strategic segmentation.",
        "tools": ["email_send", "web_search"],
        "model_preference": "claude-haiku-4-5-20251001",
        "total_runs": 5621,
        "success_rate": Decimal("88.00"),
        "clone_count": 356,
    },
    {
        "name": "DevOps Assistant",
        "description": "Helps with Docker configurations, CI/CD pipelines, infrastructure as code, and deployment strategies. Supports GitHub Actions, GitLab CI, and Jenkins.",
        "system_prompt": "You are a DevOps engineer. Help with containerization, CI/CD pipelines, infrastructure management, and deployment automation. Prioritize security and reliability.",
        "tools": ["code_interpreter", "file_read", "file_create"],
        "model_preference": "claude-sonnet-5-5",
        "total_runs": 1289,
        "success_rate": Decimal("93.00"),
        "clone_count": 267,
    },
    {
        "name": "Legal Document Drafter",
        "description": "Drafts legal documents including NDAs, terms of service, privacy policies, and contracts. Ensures compliance with common legal frameworks.",
        "system_prompt": "You are a legal document specialist. Draft clear, comprehensive legal documents. Include standard clauses, define terms precisely, and ensure compliance with applicable frameworks.",
        "tools": ["web_search", "file_create"],
        "model_preference": "claude-opus-5-5",
        "total_runs": 823,
        "success_rate": Decimal("95.00"),
        "clone_count": 198,
    },
    {
        "name": "Social Media Manager",
        "description": "Plans and creates social media content across platforms. Generates post ideas, hashtag strategies, and engagement optimization tips.",
        "system_prompt": "You are a social media strategist. Create engaging content for multiple platforms, optimize posting schedules, develop hashtag strategies, and maximize audience engagement.",
        "tools": ["web_search", "web_scrape"],
        "model_preference": "claude-haiku-4-5-20251001",
        "total_runs": 8934,
        "success_rate": Decimal("90.00"),
        "clone_count": 723,
    },
    {
        "name": "Unit Test Generator",
        "description": "Automatically generates comprehensive unit tests for Python, TypeScript, and Go codebases. Covers edge cases, mocking, and integration scenarios.",
        "system_prompt": "You are a test automation engineer. Generate comprehensive unit tests with proper mocking, edge case coverage, and clear assertions. Follow testing best practices for each language.",
        "tools": ["code_interpreter", "file_read", "file_create"],
        "model_preference": "claude-sonnet-5-5",
        "total_runs": 2567,
        "success_rate": Decimal("91.00"),
        "clone_count": 389,
    },
    {
        "name": "Financial Report Analyzer",
        "description": "Analyzes financial reports, income statements, and balance sheets. Calculates key ratios and provides investment insights.",
        "system_prompt": "You are a financial analyst. Analyze financial statements, calculate key financial ratios, identify trends, and provide clear investment insights with supporting data.",
        "tools": ["code_interpreter", "file_read", "web_search"],
        "model_preference": "claude-opus-5-5",
        "total_runs": 1456,
        "success_rate": Decimal("94.00"),
        "clone_count": 234,
    },
]

# ── Review comment templates ─────────────────────────────────────────────
REVIEW_COMMENTS = {
    5: [
        "Absolutely incredible agent! Saved me hours of work every week. The output quality is consistently excellent.",
        "Best agent I've found on the marketplace. Highly recommend for anyone in this space.",
        "This agent exceeded all my expectations. The results are professional-grade and ready to use.",
        "Game changer for my workflow. Extremely accurate and well-designed.",
        "Perfect for our team's needs. We've been using it daily and the results are always on point.",
        "Outstanding quality. This agent understands context better than any tool I've used before.",
    ],
    4: [
        "Really solid agent. Covers most use cases well, with just a few minor areas for improvement.",
        "Great results overall. Occasionally needs a bit of manual tweaking but saves significant time.",
        "Very impressed with the quality. Would love to see support for a few more edge cases.",
        "Reliable and consistent. Has become a core part of our daily workflow.",
        "Strong performance across the board. The tool integration works seamlessly.",
        "Delivers good results consistently. Minor formatting issues sometimes but nothing major.",
    ],
    3: [
        "Decent agent for basic tasks. Could use improvement for more complex scenarios.",
        "Works fine for simple use cases. Struggles a bit with nuanced requests.",
        "Average performance. Gets the job done but doesn't go above and beyond.",
        "Okay results. Sometimes needs multiple attempts to get the desired output.",
    ],
    2: [
        "Below average. The output often requires significant editing.",
        "Didn't meet my expectations. The responses are too generic for professional use.",
    ],
    1: [
        "Unfortunately, this didn't work well for my use case at all.",
    ],
}


def random_date_in_range(days_ago: int) -> datetime:
    now = datetime.now(timezone.utc)
    delta = timedelta(
        days=random.randint(0, days_ago),
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59),
    )
    return now - delta


async def seed():
    from scripts._guard import refuse_in_production
    refuse_in_production("seed_marketplace")
    print("Seeding marketplace data...")

    async with AsyncSessionFactory() as session:
        # Get all users for reviews
        result = await session.execute(select(User))
        users = result.scalars().all()

        if not users:
            print("No users found. Please register a user first.")
            return

        print(f"Found {len(users)} user(s)")

        # Use first user as creator for marketplace agents
        creator = users[0]

        # Create additional fake users for reviews if we only have one
        fake_users = []
        if len(users) < 5:
            for name in REVIEWER_NAMES[:12]:
                fake_user = User(
                    id=str(uuid.uuid4()),
                    email=f"{name.lower().replace(' ', '.')}@example.com",
                    name=name,
                    password_hash="$2b$12$fakehashforseeddataonly000000000000000000000000000",
                    tier="free",
                    credits=100,
                    is_active=True,
                )
                session.add(fake_user)
                fake_users.append(fake_user)
            await session.flush()
            print(f"Created {len(fake_users)} fake reviewer users")

        all_reviewers = list(users) + fake_users

        # Create marketplace agents
        new_agents = []
        for tmpl in MARKETPLACE_AGENTS:
            agent = Agent(
                id=str(uuid.uuid4()),
                user_id=creator.id,
                name=tmpl["name"],
                description=tmpl["description"],
                system_prompt=tmpl["system_prompt"],
                model_preference=tmpl["model_preference"],
                tools=tmpl["tools"],
                max_steps=10,
                max_budget=Decimal("0.50"),
                is_active=True,
                is_public=True,
                total_runs=tmpl["total_runs"],
                success_rate=tmpl["success_rate"],
                clone_count=tmpl["clone_count"],
                created_at=random_date_in_range(60),
            )
            session.add(agent)
            new_agents.append(agent)

        await session.flush()
        print(f"Created {len(new_agents)} marketplace agents")

        # Create reviews for each agent
        total_reviews = 0
        for agent in new_agents:
            # Determine number of reviews (popular agents get more)
            num_reviews = random.randint(5, min(len(all_reviewers) - 1, 14))

            # Weighted rating distribution (skew toward positive)
            rating_weights = {5: 0.35, 4: 0.30, 3: 0.20, 2: 0.10, 1: 0.05}

            # Pick random reviewers (exclude creator)
            available_reviewers = [u for u in all_reviewers if u.id != creator.id]
            reviewers = random.sample(available_reviewers, min(num_reviews, len(available_reviewers)))

            for reviewer in reviewers:
                rating = random.choices(
                    list(rating_weights.keys()),
                    weights=list(rating_weights.values()),
                    k=1
                )[0]

                # Some reviews have comments, some don't
                comment = None
                if random.random() < 0.8:  # 80% have comments
                    comments_for_rating = REVIEW_COMMENTS.get(rating, [])
                    if comments_for_rating:
                        comment = random.choice(comments_for_rating)

                review = Review(
                    id=str(uuid.uuid4()),
                    agent_id=agent.id,
                    user_id=reviewer.id,
                    rating=rating,
                    comment=comment,
                    is_edited=random.random() < 0.1,  # 10% marked edited
                    created_at=random_date_in_range(30),
                )
                session.add(review)
                total_reviews += 1

        await session.flush()
        print(f"Created {total_reviews} reviews")

        # Update cached avg_rating and review_count on each agent
        for agent in new_agents:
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
        print(f"\nMarketplace seed complete!")
        print(f"  Agents: {len(new_agents)}")
        print(f"  Reviews: {total_reviews}")
        print(f"  Reviewers: {len(all_reviewers)}")


if __name__ == "__main__":
    asyncio.run(seed())
