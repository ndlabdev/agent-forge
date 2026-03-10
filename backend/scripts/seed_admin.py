"""
Seed script to create a default admin user.

Usage:
    cd backend
    python -m scripts.seed_admin
"""

import asyncio

from sqlalchemy import select

from app.core.database import AsyncSessionFactory, engine
from app.models.user import User
from app.utils.security import hash_password

ADMIN_EMAIL = "admin@agentforge.dev"
ADMIN_PASSWORD = "Admin@123"


async def main() -> None:
    async with AsyncSessionFactory() as session:
        existing = await session.scalar(select(User).where(User.email == ADMIN_EMAIL))

        if existing:
            if existing.is_admin:
                print(f"Admin user already exists: {ADMIN_EMAIL}")
            else:
                existing.is_admin = True
                await session.commit()
                print(f"Updated existing user to admin: {ADMIN_EMAIL}")
            return

        user = User(
            email=ADMIN_EMAIL,
            password_hash=hash_password(ADMIN_PASSWORD),
            name="Admin",
            tier="pro",
            credits=99999,
            is_verified=True,
            is_admin=True,
            is_active=True,
        )
        session.add(user)
        await session.commit()
        print(f"Created admin user: {ADMIN_EMAIL} / {ADMIN_PASSWORD}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
