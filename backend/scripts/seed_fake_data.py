"""
Seed script to insert fake data for testing dashboard & analytics.

Usage:
    cd backend
    python -m scripts.seed_fake_data
"""

import asyncio
import random
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from app.config import get_settings
from app.core.database import AsyncSessionFactory, engine
from app.models import Agent, CreditTransaction, Run, User

# ── Config ──────────────────────────────────────────────────────────────
NUM_AGENTS = 6
NUM_RUNS = 200  # spread over last 90 days
MODELS = [
    "claude-haiku-4-5-20251001",
    "claude-sonnet-4-6",
    "claude-opus-4-6",
]
MODEL_WEIGHTS = [0.50, 0.35, 0.15]  # haiku most used

STATUSES = ["success", "error", "timeout"]
STATUS_WEIGHTS = [0.75, 0.15, 0.10]

AGENT_TEMPLATES = [
    {
        "name": "Code Reviewer",
        "description": "Reviews pull requests and suggests improvements",
        "system_prompt": "You are a senior code reviewer. Analyze code for bugs, style issues, and suggest improvements.",
        "tools": ["code_interpreter"],
        "model_preference": "claude-sonnet-4-6",
    },
    {
        "name": "Research Assistant",
        "description": "Searches the web and summarizes findings",
        "system_prompt": "You are a research assistant. Search for information and provide concise summaries.",
        "tools": ["web_search"],
        "model_preference": "claude-haiku-4-5-20251001",
    },
    {
        "name": "Data Analyst",
        "description": "Analyzes datasets and generates insights",
        "system_prompt": "You are a data analyst. Process data and generate actionable insights with visualizations.",
        "tools": ["code_interpreter", "file_read"],
        "model_preference": "claude-sonnet-4-6",
    },
    {
        "name": "Email Drafter",
        "description": "Composes professional emails from brief notes",
        "system_prompt": "You are an email writing assistant. Draft professional, clear emails based on user notes.",
        "tools": [],
        "model_preference": "claude-haiku-4-5-20251001",
    },
    {
        "name": "SQL Generator",
        "description": "Converts natural language to SQL queries",
        "system_prompt": "You are a SQL expert. Convert natural language questions into optimized SQL queries.",
        "tools": ["code_interpreter"],
        "model_preference": "claude-sonnet-4-6",
    },
    {
        "name": "Content Writer",
        "description": "Creates blog posts, articles, and marketing copy",
        "system_prompt": "You are a content writer. Create engaging, well-structured content for various platforms.",
        "tools": ["web_search"],
        "model_preference": "claude-opus-4-6",
    },
]

TASKS = [
    "Review the authentication module for security issues",
    "Summarize the latest AI research papers from this week",
    "Analyze Q4 sales data and identify trends",
    "Draft a follow-up email to the client about project timeline",
    "Generate a SQL query to find top customers by revenue",
    "Write a blog post about microservices best practices",
    "Check the payment integration code for edge cases",
    "Research competitor pricing strategies",
    "Create a report on user engagement metrics",
    "Compose an onboarding email for new team members",
    "Optimize the database query for the dashboard endpoint",
    "Write product documentation for the new API",
    "Review the CI/CD pipeline configuration",
    "Summarize customer feedback from last month",
    "Analyze server logs for performance bottlenecks",
]


def random_date_in_range(days_ago: int) -> datetime:
    """Return a random datetime within the last `days_ago` days."""
    now = datetime.now(timezone.utc)
    delta = timedelta(
        days=random.randint(0, days_ago),
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59),
        seconds=random.randint(0, 59),
    )
    return now - delta


def make_run(agent: Agent, user_id: str) -> Run:
    """Create a single fake Run."""
    status = random.choices(STATUSES, weights=STATUS_WEIGHTS, k=1)[0]
    model = random.choices(MODELS, weights=MODEL_WEIGHTS, k=1)[0]
    created_at = random_date_in_range(90)

    # Token usage varies by model
    base_tokens = {"claude-haiku-4-5-20251001": 800, "claude-sonnet-4-6": 2000, "claude-opus-4-6": 4000}
    tokens = random.randint(
        base_tokens.get(model, 1000),
        base_tokens.get(model, 1000) * 3,
    )

    # Cost per token (rough estimates)
    cost_per_token = {
        "claude-haiku-4-5-20251001": Decimal("0.000001"),
        "claude-sonnet-4-6": Decimal("0.000005"),
        "claude-opus-4-6": Decimal("0.000020"),
    }
    total_cost = cost_per_token.get(model, Decimal("0.000005")) * tokens
    credits_used = max(1, int(total_cost * 1000))

    duration_ms = random.randint(1500, 45000) if status != "timeout" else random.randint(60000, 120000)

    started_at = created_at + timedelta(seconds=random.randint(1, 5))
    completed_at = started_at + timedelta(milliseconds=duration_ms) if status != "pending" else None

    result = None
    error_message = None
    if status == "success":
        result = "Task completed successfully. Here are the findings..."
    elif status == "error":
        error_message = random.choice([
            "Rate limit exceeded. Please try again later.",
            "Context length exceeded for the selected model.",
            "Tool execution failed: timeout after 30s.",
            "Invalid input format provided.",
        ])
    elif status == "timeout":
        error_message = "Run exceeded maximum duration limit."

    steps = []
    num_steps = random.randint(1, 5) if status == "success" else random.randint(1, 3)
    for i in range(num_steps):
        steps.append({
            "step": i + 1,
            "type": random.choice(["thinking", "tool_call", "response"]),
            "content": f"Step {i + 1} completed.",
        })

    return Run(
        id=str(uuid.uuid4()),
        agent_id=agent.id,
        user_id=user_id,
        task=random.choice(TASKS),
        status=status,
        result=result,
        error_message=error_message,
        steps=steps,
        total_tokens=tokens,
        total_cost=total_cost,
        credits_used=credits_used,
        model_used=model,
        duration_ms=duration_ms,
        started_at=started_at,
        completed_at=completed_at,
        created_at=created_at,
    )


async def seed():
    print("Starting seed...")

    async with AsyncSessionFactory() as session:
        # Find the first user
        result = await session.execute(select(User).limit(1))
        user = result.scalar_one_or_none()

        if not user:
            print("No user found. Please register a user first via the app.")
            return

        print(f"Using user: {user.email} (id: {user.id})")

        # Check existing agents
        existing = await session.execute(
            select(Agent).where(Agent.user_id == user.id)
        )
        existing_agents = existing.scalars().all()

        if existing_agents:
            print(f"Found {len(existing_agents)} existing agents — will add runs to them too.")

        # Create new agents
        new_agents = []
        for tmpl in AGENT_TEMPLATES:
            agent = Agent(
                id=str(uuid.uuid4()),
                user_id=user.id,
                name=tmpl["name"],
                description=tmpl["description"],
                system_prompt=tmpl["system_prompt"],
                model_preference=tmpl["model_preference"],
                tools=tmpl["tools"],
                max_steps=10,
                max_budget=Decimal("0.50"),
                is_active=True,
            )
            session.add(agent)
            new_agents.append(agent)

        await session.flush()
        print(f"Created {len(new_agents)} agents.")

        # All agents (existing + new)
        all_agents = list(existing_agents) + new_agents

        # Create runs spread across agents (weighted toward some agents)
        agent_weights = [random.randint(1, 5) for _ in all_agents]
        runs = []
        total_credits = 0

        for _ in range(NUM_RUNS):
            agent = random.choices(all_agents, weights=agent_weights, k=1)[0]
            run = make_run(agent, user.id)
            session.add(run)
            runs.append(run)
            total_credits += run.credits_used

        await session.flush()
        print(f"Created {NUM_RUNS} runs.")

        # Update agent stats
        for agent in all_agents:
            agent_runs = [r for r in runs if r.agent_id == agent.id]
            if agent_runs:
                agent.total_runs = len(agent_runs)
                success_count = sum(1 for r in agent_runs if r.status == "success")
                agent.success_rate = Decimal(str(round(success_count / len(agent_runs), 2)))

        # Add credits to user so they have enough
        user.credits = max(user.credits, 500)

        # Create some credit transactions
        for run in random.sample(runs, min(50, len(runs))):
            if run.credits_used > 0:
                tx = CreditTransaction(
                    id=str(uuid.uuid4()),
                    user_id=user.id,
                    type="usage",
                    amount=-run.credits_used,
                    balance_after=random.randint(100, 500),
                    description=f"Agent run: {run.task[:50]}",
                    run_id=run.id,
                    created_at=run.created_at,
                )
                session.add(tx)

        await session.commit()
        print(f"\nSeed complete!")
        print(f"  Agents: {len(all_agents)} ({len(new_agents)} new)")
        print(f"  Runs: {NUM_RUNS}")
        print(f"  Total credits used: {total_credits}")
        print(f"  User credits set to: {user.credits}")


if __name__ == "__main__":
    asyncio.run(seed())
