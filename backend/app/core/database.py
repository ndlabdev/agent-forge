from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.config import get_settings

settings = get_settings()

# ---------------------------------------------------------------------------
# Pool configuration
# When PgBouncer is enabled we use NullPool because PgBouncer manages its own
# connection pool; holding connections open in SQLAlchemy would fight it.
#
# Without PgBouncer the per-process pool is sized conservatively: with N=4
# uvicorn workers + N=4 celery workers, max concurrent connections is
# (5 + 10) * 8 = 120 — still over Postgres default `max_connections=100`, so
# PgBouncer is strongly recommended for production. See PRODUCTION_AUDIT DB-1.
# ---------------------------------------------------------------------------
_pool_kwargs: dict[str, object] = (
    {"poolclass": NullPool}
    if settings.PGBOUNCER_ENABLED
    else {
        "pool_size": 5,
        "max_overflow": 10,
        "pool_pre_ping": True,
        "pool_recycle": 1800,
        "pool_timeout": 10,
    }
)

# ---------------------------------------------------------------------------
# Primary (write) engine & session factory
# ---------------------------------------------------------------------------
engine = create_async_engine(
    settings.DATABASE_URL,
    **_pool_kwargs,
)

AsyncSessionFactory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

# ---------------------------------------------------------------------------
# Read-replica engine & session factory
# Falls back to the primary DATABASE_URL when no dedicated replica is set.
# ---------------------------------------------------------------------------
_read_url = settings.DATABASE_READ_URL or settings.DATABASE_URL

read_engine = create_async_engine(
    _read_url,
    **_pool_kwargs,
)

ReadAsyncSessionFactory = async_sessionmaker(
    read_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionFactory() as session:
        yield session


async def get_read_db() -> AsyncIterator[AsyncSession]:
    async with ReadAsyncSessionFactory() as session:
        yield session
