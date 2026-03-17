"""
Seed script for entities not covered by other seed scripts:
  - Knowledge Bases + KB Documents + Agent-KB assignments
  - Notifications + Notification Settings
  - Agent Schedules
  - Agent Webhooks + Webhook Deliveries
  - Agent Versions
  - Audit Logs

Usage:
    cd backend
    python -m scripts.seed_extras
"""

import asyncio
import random
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from app.core.database import AsyncSessionFactory, engine
from app.models import (
    Agent,
    AgentKnowledgeBase,
    AgentSchedule,
    AgentVersion,
    AgentWebhook,
    AuditLog,
    KBDocument,
    KnowledgeBase,
    Notification,
    NotificationSetting,
    Run,
    User,
    WebhookDelivery,
)


def _rand_date(days_ago: int) -> datetime:
    now = datetime.now(timezone.utc)
    delta = timedelta(
        days=random.randint(0, days_ago),
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59),
    )
    return now - delta


# ── Knowledge Base templates ─────────────────────────────────────────────

KB_TEMPLATES = [
    {
        "name": "Product Documentation",
        "description": "Internal product docs, feature specs, and API references for our SaaS platform.",
        "documents": [
            {"filename": "api-reference.pdf", "content_type": "application/pdf", "size": 2_450_000, "chunks": 48},
            {"filename": "getting-started.md", "content_type": "text/markdown", "size": 15_200, "chunks": 8},
            {"filename": "faq.txt", "content_type": "text/plain", "size": 8_300, "chunks": 5},
            {"filename": "changelog-2026.md", "content_type": "text/markdown", "size": 22_100, "chunks": 12},
        ],
    },
    {
        "name": "Company Policies",
        "description": "HR policies, employee handbook, compliance guidelines, and onboarding materials.",
        "documents": [
            {"filename": "employee-handbook.pdf", "content_type": "application/pdf", "size": 5_100_000, "chunks": 95},
            {"filename": "remote-work-policy.txt", "content_type": "text/plain", "size": 12_500, "chunks": 7},
            {"filename": "expense-policy.pdf", "content_type": "application/pdf", "size": 890_000, "chunks": 18},
        ],
    },
    {
        "name": "Customer Support KB",
        "description": "Common customer issues, troubleshooting guides, and resolution templates.",
        "documents": [
            {"filename": "troubleshooting-guide.pdf", "content_type": "application/pdf", "size": 1_800_000, "chunks": 35},
            {"filename": "common-issues.csv", "content_type": "text/csv", "size": 45_600, "chunks": 22},
            {"filename": "email-templates.md", "content_type": "text/markdown", "size": 9_800, "chunks": 6},
            {"filename": "escalation-procedures.txt", "content_type": "text/plain", "size": 6_200, "chunks": 4},
            {"filename": "refund-policy.pdf", "content_type": "application/pdf", "size": 320_000, "chunks": 8},
        ],
    },
    {
        "name": "Sales Playbook",
        "description": "Sales scripts, competitive analysis, pricing guides, and objection handling.",
        "documents": [
            {"filename": "pricing-guide-2026.pdf", "content_type": "application/pdf", "size": 1_200_000, "chunks": 24},
            {"filename": "competitive-analysis.md", "content_type": "text/markdown", "size": 28_000, "chunks": 15},
        ],
    },
    {
        "name": "Engineering Wiki",
        "description": "Architecture decisions, runbooks, deployment guides, and postmortem reports.",
        "documents": [
            {"filename": "architecture-overview.md", "content_type": "text/markdown", "size": 18_500, "chunks": 10},
            {"filename": "deployment-runbook.md", "content_type": "text/markdown", "size": 14_200, "chunks": 8},
            {"filename": "postmortem-2026-q1.pdf", "content_type": "application/pdf", "size": 780_000, "chunks": 16},
            {"filename": "database-schema.txt", "content_type": "text/plain", "size": 5_400, "chunks": 3},
            {"filename": "monitoring-alerts.csv", "content_type": "text/csv", "size": 12_300, "chunks": 6},
            {"filename": "incident-response.pdf", "content_type": "application/pdf", "size": 420_000, "chunks": 9},
        ],
    },
]

# ── Notification templates ───────────────────────────────────────────────

NOTIFICATION_TEMPLATES = [
    {"event": "run.success", "title": "Agent run completed", "body": "Your agent '{agent}' finished the task successfully in {duration}s."},
    {"event": "run.error", "title": "Agent run failed", "body": "Your agent '{agent}' encountered an error: {error}"},
    {"event": "run.timeout", "title": "Agent run timed out", "body": "Your agent '{agent}' exceeded the maximum duration limit."},
    {"event": "credits.low", "title": "Low credit balance", "body": "Your credit balance is below 50. Consider purchasing more credits to avoid interruptions."},
    {"event": "credits.depleted", "title": "Credits depleted", "body": "You've run out of credits. Purchase a credit pack to continue using agents."},
    {"event": "agent.cloned", "title": "Agent cloned", "body": "Someone cloned your agent '{agent}' from the marketplace!"},
    {"event": "review.new", "title": "New review received", "body": "Your agent '{agent}' received a {rating}-star review."},
    {"event": "kb.ready", "title": "Knowledge base ready", "body": "Document processing complete. Your knowledge base is ready to use."},
    {"event": "kb.error", "title": "Document processing failed", "body": "Failed to process a document in your knowledge base. Please re-upload."},
    {"event": "webhook.failed", "title": "Webhook delivery failed", "body": "Webhook callback to {url} failed with status {status}."},
]

ERROR_MESSAGES = [
    "Rate limit exceeded. Please try again later.",
    "Context length exceeded for the selected model.",
    "Tool execution failed: timeout after 30s.",
    "Insufficient credits for this operation.",
]

# ── Schedule templates ───────────────────────────────────────────────────

SCHEDULE_TEMPLATES = [
    {"cron": "0 9 * * 1-5", "task": "Check and summarize overnight support tickets", "tz": "Asia/Ho_Chi_Minh"},
    {"cron": "0 8 * * 1", "task": "Generate weekly performance report from analytics data", "tz": "Asia/Ho_Chi_Minh"},
    {"cron": "0 */6 * * *", "task": "Monitor competitor pricing pages for changes", "tz": "UTC"},
    {"cron": "30 17 * * 5", "task": "Draft weekly team status email summary", "tz": "Asia/Ho_Chi_Minh"},
    {"cron": "0 0 1 * *", "task": "Generate monthly usage and cost report", "tz": "UTC"},
]

# ── Audit log templates ─────────────────────────────────────────────────

AUDIT_ACTIONS = [
    "login", "login", "login", "login",  # weighted toward login
    "logout", "logout",
    "password_change",
    "agent_create", "agent_update", "agent_delete",
    "run_create",
    "api_key_create", "api_key_revoke",
    "kb_create", "kb_delete",
    "profile_update",
]

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/119.0",
]

IP_ADDRESSES = [
    "42.118.45.123", "113.190.232.87", "171.252.154.201",
    "14.241.96.45", "27.72.88.156", "103.7.37.201",
]


async def seed(user_id: str | None = None):
    print("Seeding extras (KB, notifications, schedules, webhooks, versions, audit)...")

    async with AsyncSessionFactory() as session:
        # ── Get user + agents + runs ─────────────────────────────
        if user_id:
            result = await session.execute(select(User).where(User.id == user_id))
        else:
            result = await session.execute(select(User).limit(1))
        user = result.scalar_one_or_none()
        if not user:
            print(f"No user found{f' with id {user_id}' if user_id else ''}. Register first or run seed_admin.")
            return

        print(f"Using user: {user.email} (id: {user.id})")

        agents_result = await session.execute(
            select(Agent).where(Agent.user_id == user.id, Agent.is_active.is_(True)).limit(10)
        )
        agents = agents_result.scalars().all()
        if not agents:
            print("No agents found. Run seed_fake_data first.")
            return

        runs_result = await session.execute(
            select(Run).where(Run.user_id == user.id).order_by(Run.created_at.desc()).limit(50)
        )
        runs = runs_result.scalars().all()

        # ── 1. Knowledge Bases ───────────────────────────────────
        existing_kbs = await session.execute(
            select(KnowledgeBase).where(KnowledgeBase.user_id == user.id)
        )
        if existing_kbs.scalars().first():
            print("Knowledge bases already exist — skipping KB seed.")
        else:
            new_kbs: list[KnowledgeBase] = []
            total_docs = 0

            for tmpl in KB_TEMPLATES:
                kb_id = str(uuid.uuid4())
                total_size = sum(d["size"] for d in tmpl["documents"])

                kb = KnowledgeBase(
                    id=kb_id,
                    user_id=user.id,
                    name=tmpl["name"],
                    description=tmpl["description"],
                    total_documents=len(tmpl["documents"]),
                    total_size_bytes=total_size,
                    status="active",
                    is_active=True,
                    created_at=_rand_date(60),
                )
                session.add(kb)
                new_kbs.append(kb)

            await session.flush()  # flush KBs before inserting documents (FK dependency)

            for tmpl, kb in zip(KB_TEMPLATES, new_kbs):
                for doc_tmpl in tmpl["documents"]:
                    doc_id = str(uuid.uuid4())
                    status = random.choices(
                        ["ready", "processing", "pending", "error"],
                        weights=[0.80, 0.05, 0.05, 0.10],
                        k=1,
                    )[0]

                    error_msg = None
                    chunk_count = doc_tmpl["chunks"]
                    if status == "error":
                        error_msg = random.choice([
                            "Failed to extract text from PDF: file may be corrupted",
                            "Unsupported encoding detected in file",
                            "Document exceeds maximum page count (500 pages)",
                        ])
                        chunk_count = 0
                    elif status in ("pending", "processing"):
                        chunk_count = 0

                    doc = KBDocument(
                        id=doc_id,
                        kb_id=kb.id,
                        user_id=user.id,
                        filename=doc_tmpl["filename"],
                        content_type=doc_tmpl["content_type"],
                        size_bytes=doc_tmpl["size"],
                        storage_path=f"uploads/{user.id}/kb/{kb.id}/{doc_id}_{doc_tmpl['filename']}",
                        chunk_count=chunk_count,
                        status=status,
                        error_message=error_msg,
                        created_at=kb.created_at + timedelta(minutes=random.randint(1, 60)),
                    )
                    session.add(doc)
                    total_docs += 1

            await session.flush()
            print(f"Created {len(new_kbs)} knowledge bases with {total_docs} documents.")

            # Assign KBs to agents (first 3 agents get 1-2 KBs each)
            assignment_count = 0
            for agent in agents[:3]:
                kbs_to_assign = random.sample(new_kbs, min(random.randint(1, 2), len(new_kbs)))
                for kb in kbs_to_assign:
                    existing_assign = await session.execute(
                        select(AgentKnowledgeBase).where(
                            AgentKnowledgeBase.agent_id == agent.id,
                            AgentKnowledgeBase.kb_id == kb.id,
                        )
                    )
                    if not existing_assign.scalar_one_or_none():
                        session.add(AgentKnowledgeBase(
                            id=str(uuid.uuid4()),
                            agent_id=agent.id,
                            kb_id=kb.id,
                        ))
                        assignment_count += 1

            await session.flush()
            print(f"Assigned KBs to agents: {assignment_count} assignments.")

        # ── 2. Notifications ─────────────────────────────────────
        existing_notifs = await session.execute(
            select(Notification).where(Notification.user_id == user.id).limit(1)
        )
        if existing_notifs.scalar_one_or_none():
            print("Notifications already exist — skipping.")
        else:
            notif_count = 0
            for _ in range(40):
                tmpl = random.choice(NOTIFICATION_TEMPLATES)
                agent = random.choice(agents)
                run = random.choice(runs) if runs else None

                body = tmpl["body"].format(
                    agent=agent.name,
                    duration=random.randint(3, 45),
                    error=random.choice(ERROR_MESSAGES),
                    rating=random.randint(1, 5),
                    url="https://example.com/webhook",
                    status=random.choice([500, 502, 503, 408]),
                )

                notif = Notification(
                    id=str(uuid.uuid4()),
                    user_id=user.id,
                    agent_id=agent.id if tmpl["event"].startswith(("run.", "agent.", "review.")) else None,
                    run_id=run.id if run and tmpl["event"].startswith("run.") else None,
                    event=tmpl["event"],
                    title=tmpl["title"],
                    body=body,
                    is_read=random.random() < 0.6,
                    created_at=_rand_date(30),
                )
                session.add(notif)
                notif_count += 1

            # Notification settings for some agents
            settings_count = 0
            for agent in agents[:4]:
                existing_setting = await session.execute(
                    select(NotificationSetting).where(
                        NotificationSetting.agent_id == agent.id,
                        NotificationSetting.user_id == user.id,
                    )
                )
                if not existing_setting.scalar_one_or_none():
                    session.add(NotificationSetting(
                        id=str(uuid.uuid4()),
                        agent_id=agent.id,
                        user_id=user.id,
                        on_success=random.choice([True, False]),
                        on_failure=True,
                        on_timeout=True,
                        channel_in_app=True,
                        channel_email=random.choice([True, False]),
                    ))
                    settings_count += 1

            await session.flush()
            print(f"Created {notif_count} notifications + {settings_count} notification settings.")

        # ── 3. Agent Schedules ───────────────────────────────────
        existing_schedules = await session.execute(
            select(AgentSchedule).where(AgentSchedule.user_id == user.id).limit(1)
        )
        if existing_schedules.scalar_one_or_none():
            print("Schedules already exist — skipping.")
        else:
            sched_count = 0
            now = datetime.now(timezone.utc)
            for i, tmpl in enumerate(SCHEDULE_TEMPLATES):
                agent = agents[i % len(agents)]
                schedule = AgentSchedule(
                    id=str(uuid.uuid4()),
                    agent_id=agent.id,
                    user_id=user.id,
                    cron_expression=tmpl["cron"],
                    task_description=tmpl["task"],
                    timezone=tmpl["tz"],
                    is_active=random.random() < 0.8,
                    next_run_at=now + timedelta(hours=random.randint(1, 48)),
                    last_run_at=_rand_date(7) if random.random() < 0.7 else None,
                    position=i,
                    total_runs=random.randint(0, 30),
                    created_at=_rand_date(30),
                )
                session.add(schedule)
                sched_count += 1

            await session.flush()
            print(f"Created {sched_count} agent schedules.")

        # ── 4. Agent Webhooks + Deliveries ───────────────────────
        existing_webhooks = await session.execute(
            select(AgentWebhook).where(AgentWebhook.user_id == user.id).limit(1)
        )
        if existing_webhooks.scalar_one_or_none():
            print("Webhooks already exist — skipping.")
        else:
            webhook_count = 0
            delivery_count = 0
            callback_urls = [
                "https://hooks.slack.com/services/T00/B00/xxxx",
                "https://api.example.com/webhooks/agentforge",
                "https://n8n.internal.io/webhook/agent-callback",
                "https://zapier.com/hooks/catch/12345/abcde",
            ]

            for agent in agents[:4]:
                wh = AgentWebhook(
                    id=str(uuid.uuid4()),
                    agent_id=agent.id,
                    user_id=user.id,
                    trigger_token=secrets.token_urlsafe(32),
                    callback_url=random.choice(callback_urls),
                    callback_secret_hint="...xxxx",
                    events=random.choice([
                        ["success", "error", "timeout"],
                        ["success", "error"],
                        ["error", "timeout"],
                    ]),
                    is_active=random.random() < 0.8,
                    last_triggered_at=_rand_date(7) if random.random() < 0.6 else None,
                    total_triggers=random.randint(0, 50),
                    created_at=_rand_date(30),
                )
                session.add(wh)
                await session.flush()
                webhook_count += 1

                # Create some deliveries for each webhook
                agent_runs = [r for r in runs if r.agent_id == agent.id]
                for _ in range(random.randint(3, 8)):
                    success = random.random() < 0.85
                    delivery = WebhookDelivery(
                        id=str(uuid.uuid4()),
                        webhook_id=wh.id,
                        run_id=random.choice(agent_runs).id if agent_runs else (runs[0].id if runs else None),
                        event=random.choice(["success", "error", "timeout"]),
                        url=wh.callback_url,
                        status_code=200 if success else random.choice([500, 502, 503, 408]),
                        success=success,
                        error_message=None if success else "Connection refused" if random.random() < 0.5 else "Request timeout after 10s",
                        duration_ms=random.randint(50, 3000),
                        created_at=_rand_date(14),
                    )
                    session.add(delivery)
                    delivery_count += 1

            await session.flush()
            print(f"Created {webhook_count} webhooks + {delivery_count} deliveries.")

        # ── 5. Agent Versions ────────────────────────────────────
        existing_versions = await session.execute(
            select(AgentVersion).where(AgentVersion.agent_id.in_([a.id for a in agents])).limit(1)
        )
        if existing_versions.scalar_one_or_none():
            print("Agent versions already exist — skipping.")
        else:
            version_count = 0
            for agent in agents:
                num_versions = random.randint(1, 4)
                for v in range(1, num_versions + 1):
                    av = AgentVersion(
                        id=str(uuid.uuid4()),
                        agent_id=agent.id,
                        version=v,
                        name=agent.name if v == num_versions else f"{agent.name} v{v}",
                        description=agent.description,
                        system_prompt=agent.system_prompt if v == num_versions else agent.system_prompt + f"\n\n(Version {v} prompt)",
                        model_preference=agent.model_preference,
                        tools=agent.tools,
                        max_steps=agent.max_steps,
                        max_budget=agent.max_budget,
                        is_public=agent.is_public,
                        created_at=agent.created_at + timedelta(days=v * 5),
                    )
                    session.add(av)
                    version_count += 1

                # Update agent version counter to latest
                agent.version = num_versions

            await session.flush()
            print(f"Created {version_count} agent versions.")

        # ── 6. Audit Logs ────────────────────────────────────────
        existing_audit = await session.execute(
            select(AuditLog).where(AuditLog.user_id == user.id).limit(1)
        )
        if existing_audit.scalar_one_or_none():
            print("Audit logs already exist — skipping.")
        else:
            audit_count = 0
            for _ in range(60):
                action = random.choice(AUDIT_ACTIONS)
                details = None
                if action == "login":
                    details = "Successful login via email/password"
                elif action == "password_change":
                    details = "Password changed successfully"
                elif action.startswith("agent_"):
                    details = f"Agent: {random.choice(agents).name}"
                elif action == "api_key_create":
                    details = f"Provider: {random.choice(['anthropic', 'openai'])}"

                log = AuditLog(
                    id=str(uuid.uuid4()),
                    user_id=user.id,
                    action=action,
                    ip_address=random.choice(IP_ADDRESSES),
                    user_agent=random.choice(USER_AGENTS),
                    details=details,
                    created_at=_rand_date(30),
                )
                session.add(log)
                audit_count += 1

            await session.flush()
            print(f"Created {audit_count} audit logs.")

        # ── Commit ───────────────────────────────────────────────
        await session.commit()
        print("\nExtras seed complete!")

    await engine.dispose()


if __name__ == "__main__":
    import sys
    _uid = None
    for i, arg in enumerate(sys.argv):
        if arg == "--user-id" and i + 1 < len(sys.argv):
            _uid = sys.argv[i + 1]
    asyncio.run(seed(user_id=_uid))
