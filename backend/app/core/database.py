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
# Celery workers pool too: tasks run on one long-lived event loop per worker
# process (app/workers/loop.py), so pooled asyncpg connections stay on the
# loop they were made on. (Workers used NullPool while each task had its own
# asyncio.run() loop — and paid a new connection, with its SSL context and
# SCRAM-SHA-256 handshake, for every session: the largest CPU cost of a run.)
#
# Connection budget without PgBouncer (Postgres max_connections = 100),
# each pool = DB_POOL_SIZE + DB_MAX_OVERFLOW per process:
#   API      WEB_CONCURRENCY (3) × (5 + 5)                  = 30
#   worker   1 process × (app 4+4 + task 12+4)                ≤ 24
#            + step checkpointer (core/checkpointer.py)        ≤ 4
#   worker-default 2 processes × small pools                  ≤ 16
# PgBouncer remains the recommendation for larger deployments (DB-1).
# ---------------------------------------------------------------------------
_pool_kwargs: dict[str, object] = (
    {"poolclass": NullPool}
    if settings.PGBOUNCER_ENABLED
    else {
        # Per process: with several uvicorn workers the total is
        # WEB_CONCURRENCY × (DB_POOL_SIZE + DB_MAX_OVERFLOW).
        "pool_size": settings.DB_POOL_SIZE,
        "max_overflow": settings.DB_MAX_OVERFLOW,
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
# Without a replica, reads share the primary engine — a second pool to the
# same database would double each process's connections for nothing.
read_engine = (
    create_async_engine(settings.DATABASE_READ_URL, **_pool_kwargs)
    if settings.DATABASE_READ_URL and settings.DATABASE_READ_URL != settings.DATABASE_URL
    else engine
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
