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
from app.schemas.agent import PIPELINE_PROMPT

# ── Config ──────────────────────────────────────────────────────────────
NUM_AGENTS = 6
NUM_RUNS = 200  # spread over last 90 days
MODELS = [
    "claude-haiku-4-5-20251001",
    "claude-sonnet-5-5",
    "claude-opus-5-5",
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
        "model_preference": "claude-sonnet-5-5",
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
        "model_preference": "claude-sonnet-5-5",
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
        "model_preference": "claude-sonnet-5-5",
    },
    {
        "name": "Content Writer",
        "description": "Creates blog posts, articles, and marketing copy",
        "system_prompt": "You are a content writer. Create engaging, well-structured content for various platforms.",
        "tools": ["web_search"],
        "model_preference": "claude-opus-5-5",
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
    base_tokens = {"claude-haiku-4-5-20251001": 800, "claude-sonnet-5-5": 2000, "claude-opus-5-5": 4000}
    tokens = random.randint(
        base_tokens.get(model, 1000),
        base_tokens.get(model, 1000) * 3,
    )

    # Cost per token (rough estimates)
    cost_per_token = {
        "claude-haiku-4-5-20251001": Decimal("0.000001"),
        "claude-sonnet-5-5": Decimal("0.000005"),
        "claude-opus-5-5": Decimal("0.000020"),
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


MULTI_STEP_TASKS = [
    "Analyze the latest trends in AI agent frameworks and provide a comprehensive report",
    "Research competitor products and draft a summary email to the team",
    "Review our API documentation and identify areas that need improvement",
    "Gather user feedback data and create an action plan",
    "Investigate the performance issues in production and suggest fixes",
]


def _build_multi_step_templates(agent_by_name: dict[str, Agent]) -> list[dict]:
    """Multi-step agents (agents with steps) built from the available agents."""
    templates = []

    # Steps need agents to name
    agents_list = list(agent_by_name.values())
    if len(agents_list) < 2:
        return templates

    # 1: Research & Summarize
    research = agent_by_name.get("Research Assistant", agents_list[0])
    writer = agent_by_name.get("Content Writer", agents_list[1])
    templates.append({
        "name": "Research & Summarize Pipeline",
        "description": "Researches a topic and writes a polished summary article",
        "steps": [
            {"step_number": 1, "step_type": "agent", "agent_id": research.id, "task_template": "Research the following topic thoroughly: {{input}}", "on_error": "stop"},
            {"step_number": 2, "step_type": "agent", "agent_id": writer.id, "task_template": "Write a comprehensive summary article based on this research: {{step_1.result}}", "on_error": "stop"},
        ],
    })

    # 2: Code Review & Documentation
    reviewer = agent_by_name.get("Code Reviewer", agents_list[0])
    drafter = agent_by_name.get("Email Drafter", agents_list[1])
    templates.append({
        "name": "Code Review & Report",
        "description": "Reviews code and drafts a report email with findings",
        "steps": [
            {"step_number": 1, "step_type": "agent", "agent_id": reviewer.id, "task_template": "Review this code or module: {{input}}", "on_error": "stop"},
            {"step_number": 2, "step_type": "agent", "agent_id": drafter.id, "task_template": "Draft a professional email summarizing these code review findings: {{step_1.result}}", "on_error": "skip"},
        ],
    })

    # 3: Data Analysis Pipeline (3 steps)
    analyst = agent_by_name.get("Data Analyst", agents_list[0])
    sql = agent_by_name.get("SQL Generator", agents_list[1] if len(agents_list) > 1 else agents_list[0])
    templates.append({
        "name": "Data Analysis Pipeline",
        "description": "Generates SQL, analyzes data, and creates a summary report",
        "steps": [
            {"step_number": 1, "step_type": "agent", "agent_id": sql.id, "task_template": "Generate SQL queries to answer: {{input}}", "on_error": "stop"},
            {"step_number": 2, "step_type": "agent", "agent_id": analyst.id, "task_template": "Analyze the query results and provide insights: {{step_1.result}}", "on_error": "stop"},
            {"step_number": 3, "step_type": "agent", "agent_id": writer.id, "task_template": "Create a professional report from this analysis: {{step_2.result}}", "on_error": "skip"},
        ],
    })

    # 4: Competitive Intelligence
    templates.append({
        "name": "Competitive Intelligence",
        "description": "Researches competitors and drafts an executive summary",
        "steps": [
            {"step_number": 1, "step_type": "agent", "agent_id": research.id, "task_template": "Research competitor landscape for: {{input}}", "on_error": "stop"},
            {"step_number": 2, "step_type": "agent", "agent_id": analyst.id, "task_template": "Analyze strengths and weaknesses from this research: {{step_1.result}}", "on_error": "stop"},
            {"step_number": 3, "step_type": "agent", "agent_id": drafter.id, "task_template": "Draft an executive summary email of the competitive analysis: {{step_2.result}}", "on_error": "skip"},
        ],
    })

    return templates


def _make_multi_step_run(agent: Agent, user_id: str) -> Run:
    """A fake run of a multi-step agent. It costs nothing itself: its steps'
    runs carry the cost, and the caller sums them into run.pipeline."""
    status = random.choices(STATUSES, weights=STATUS_WEIGHTS, k=1)[0]
    created_at = random_date_in_range(90)
    total_steps = len(agent.pipeline)
    current_step = total_steps if status == "success" else random.randint(1, total_steps)
    duration_ms = random.randint(5000, 120000)
    started_at = created_at + timedelta(seconds=2)

    result = None
    error_message = None
    if status == "success":
        result = "All steps completed."
    elif status == "error":
        error_message = f"Step {current_step} failed: " + random.choice([
            "Rate limit exceeded",
            "Context length exceeded",
            "Tool execution timeout",
            "Insufficient credits for step",
        ])
    elif status == "timeout":
        error_message = "The run exceeded the time its steps may take"

    return Run(
        id=str(uuid.uuid4()),
        agent_id=agent.id,
        user_id=user_id,
        task=random.choice(MULTI_STEP_TASKS),
        status=status,
        result=result,
        error_message=error_message,
        steps=[],
        mode="pipeline",
        pipeline={"steps": agent.pipeline, "current_step": current_step, "total_steps": total_steps,
                  "credits": 0, "cost": 0.0},
        duration_ms=duration_ms,
        started_at=started_at,
        completed_at=started_at + timedelta(milliseconds=duration_ms),
        created_at=created_at,
    )


async def seed(user_id: str | None = None):
    from scripts._guard import refuse_in_production
    refuse_in_production("seed_fake_data")
    print("Starting seed...")

    async with AsyncSessionFactory() as session:
        # Find user by ID or fallback to first user
        if user_id:
            result = await session.execute(select(User).where(User.id == user_id))
        else:
            result = await session.execute(select(User).limit(1))
        user = result.scalar_one_or_none()

        if not user:
            print(f"No user found{f' with id {user_id}' if user_id else ''}. Please register a user first via the app.")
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

        # ── Multi-step agents ──────────────────────────────────────────
        await session.flush()

        # Their steps name the newly created agents
        agent_by_name: dict[str, Agent] = {a.name: a for a in all_agents if not a.pipeline}

        multi_step_agents: list[Agent] = []
        for tmpl in _build_multi_step_templates(agent_by_name):
            multi = Agent(
                id=str(uuid.uuid4()),
                user_id=user.id,
                name=tmpl["name"],
                description=tmpl["description"],
                system_prompt=PIPELINE_PROMPT,
                model_preference="auto",
                tools=[],
                pipeline=tmpl["steps"],
                is_active=True,
                total_runs=0,
            )
            session.add(multi)
            multi_step_agents.append(multi)

        await session.flush()
        print(f"Created {len(multi_step_agents)} multi-step agents.")

        # Their runs, each with one run per step
        num_multi_step_runs = 0
        child_run_count = 0
        for multi in multi_step_agents:
            for _ in range(random.randint(3, 8)):
                parent = _make_multi_step_run(multi, user.id)
                session.add(parent)
                multi.total_runs += 1
                num_multi_step_runs += 1
                credits, cost = 0, Decimal("0")
                for step_def in multi.pipeline[:parent.pipeline["current_step"]]:
                    child = make_run(
                        Agent(id=step_def["agent_id"], user_id=user.id, name="", description="",
                              system_prompt="", model_preference="auto", tools=[]),
                        user.id,
                    )
                    child.parent_run_id = parent.id
                    child.root_run_id = parent.id
                    child.depth = 1
                    child.pipeline_step = step_def["step_number"]
                    child.task = step_def["task_template"].replace("{{input}}", parent.task)
                    child.created_at = parent.created_at + timedelta(seconds=step_def["step_number"] * 10)
                    # The step the run stopped at ends the way the run did
                    if step_def["step_number"] == parent.pipeline["current_step"]:
                        child.status = parent.status
                        child.error_message = parent.error_message if parent.status != "success" else None
                    else:
                        child.status = "success"
                        child.error_message = None
                    if child.status == "success":
                        child.result = f"Step {step_def['step_number']} completed successfully."
                    session.add(child)
                    child_run_count += 1
                    credits += child.credits_used or 0
                    cost += Decimal(str(child.total_cost or 0))
                parent.pipeline = {**parent.pipeline, "credits": credits, "cost": float(cost)}

        print(f"Created {num_multi_step_runs} multi-step runs with {child_run_count} step runs.")

        await session.commit()
        print(f"\nSeed complete!")
        print(f"  Agents: {len(all_agents)} ({len(new_agents)} new)")
        print(f"  Runs: {NUM_RUNS}")
        print(f"  Multi-step agents: {len(multi_step_agents)}")
        print(f"  Multi-step runs: {num_multi_step_runs}")
        print(f"  Total credits used: {total_credits}")
        print(f"  User credits set to: {user.credits}")


if __name__ == "__main__":
    import sys
    _uid = None
    for i, arg in enumerate(sys.argv):
        if arg == "--user-id" and i + 1 < len(sys.argv):
            _uid = sys.argv[i + 1]
    asyncio.run(seed(user_id=_uid))
