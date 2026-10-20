"""
Seed script to insert fake Organization data for testing.

Usage:
    cd backend
    python -m scripts.seed_org_data
"""

import asyncio
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionFactory
from app.models import (
    Agent,
    AgentAssignment,
    Organization,
    OrgInvitation,
    OrgMember,
    User,
)


async def seed():
    from scripts._guard import refuse_in_production
    refuse_in_production("seed_org_data")
    print("Starting org seed...")

    async with AsyncSessionFactory() as session:
        # Find main user (longdang0412@gmail.com)
        result = await session.execute(
            select(User).where(User.email == "longdang0412@gmail.com")
        )
        owner = result.scalar_one_or_none()

        if not owner:
            # Fallback to first user
            result = await session.execute(select(User).limit(1))
            owner = result.scalar_one_or_none()

        if not owner:
            print("No user found. Please register first.")
            return

        print(f"Using owner: {owner.email} (id: {owner.id})")

        # Check if org already exists
        existing_org = await session.execute(
            select(Organization).where(Organization.owner_id == owner.id)
        )
        if existing_org.scalar_one_or_none():
            print("Organization already exists for this user. Skipping.")
            return

        # ── Create Organization ──────────────────────────────────
        now = datetime.now(timezone.utc)
        org = Organization(
            id=str(uuid.uuid4()),
            name="AgentForge Team",
            slug="agentforge-team",
            credits=1500,
            tier="pro",
            owner_id=owner.id,
            is_active=True,
        )
        session.add(org)
        await session.flush()
        print(f"Created org: {org.name} (id: {org.id})")

        # ── Owner as member ──────────────────────────────────────
        owner_member = OrgMember(
            id=str(uuid.uuid4()),
            org_id=org.id,
            user_id=owner.id,
            role="owner",
            joined_at=now - timedelta(days=30),
        )
        session.add(owner_member)

        # Set active_org_id on owner
        owner.active_org_id = org.id

        # ── Create fake member users ─────────────────────────────
        fake_members_data = [
            {"email": "alice@agentforge.dev", "name": "Alice Nguyen", "role": "member", "days_ago": 25},
            {"email": "bob@agentforge.dev", "name": "Bob Tran", "role": "member", "days_ago": 20},
            {"email": "carol@agentforge.dev", "name": "Carol Le", "role": "member", "days_ago": 10},
        ]

        fake_users: list[User] = []
        for m in fake_members_data:
            # Check if user already exists
            existing = await session.execute(
                select(User).where(User.email == m["email"])
            )
            user = existing.scalar_one_or_none()

            if not user:
                user = User(
                    id=str(uuid.uuid4()),
                    email=m["email"],
                    name=m["name"],
                    password_hash="$2b$12$fakehashnotusedforlogin000000000000000000000000000000",
                    tier="free",
                    credits=100,
                    is_active=True,
                )
                session.add(user)
                await session.flush()

            # Set active_org_id on fake member
            user.active_org_id = org.id
            fake_users.append(user)

            # Add as org member
            member = OrgMember(
                id=str(uuid.uuid4()),
                org_id=org.id,
                user_id=user.id,
                role=m["role"],
                joined_at=now - timedelta(days=m["days_ago"]),
            )
            session.add(member)

        print(f"Added {len(fake_members_data)} members (+ owner).")

        # ── Create pending invitations ───────────────────────────
        invitations_data = [
            {"email": "david@company.com", "days_until_expire": 5},
            {"email": "emma@startup.io", "days_until_expire": 3},
        ]

        for inv in invitations_data:
            invitation = OrgInvitation(
                id=str(uuid.uuid4()),
                org_id=org.id,
                email=inv["email"],
                role="member",
                token=secrets.token_urlsafe(48),
                invited_by=owner.id,
                expires_at=now + timedelta(days=inv["days_until_expire"]),
            )
            session.add(invitation)

        print(f"Created {len(invitations_data)} pending invitations.")

        # ── Assign agents to members ─────────────────────────────
        agents_result = await session.execute(
            select(Agent).where(Agent.user_id == owner.id).limit(4)
        )
        agents = agents_result.scalars().all()

        assignment_count = 0
        for i, agent in enumerate(agents):
            # Assign each agent to 1-2 members
            members_to_assign = fake_users[:min(i + 1, len(fake_users))]
            for user in members_to_assign:
                assignment = AgentAssignment(
                    id=str(uuid.uuid4()),
                    org_id=org.id,
                    agent_id=agent.id,
                    user_id=user.id,
                )
                session.add(assignment)
                assignment_count += 1

        print(f"Created {assignment_count} agent assignments across {len(agents)} agents.")

        await session.commit()
        print(f"\nOrg seed complete!")
        print(f"  Organization: {org.name} ({org.slug})")
        print(f"  Members: {len(fake_members_data) + 1} (including owner)")
        print(f"  Pending invitations: {len(invitations_data)}")
        print(f"  Agent assignments: {assignment_count}")
        print(f"  Org credits: {org.credits}")
        print(f"  Org tier: {org.tier}")


if __name__ == "__main__":
    asyncio.run(seed())
