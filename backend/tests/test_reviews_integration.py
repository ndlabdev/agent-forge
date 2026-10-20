"""Integration tests for marketplace review endpoints.

Uses an in-memory SQLite database (via aiosqlite) with dependency overrides
for auth, DB session, org lookup, and rate limiting so we can exercise the
full API layer without external services.
"""

import uuid
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db
from app.api.deps import get_current_user, get_active_org
from app.models.review import Review  # noqa: F401 -- ensures table is registered
from app.models.agent import Agent  # noqa: F401
from app.models.user import User

# ---------------------------------------------------------------------------
# Test database setup (in-memory SQLite)
# ---------------------------------------------------------------------------

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

engine = create_async_engine(TEST_DB_URL, echo=False)


@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragma(dbapi_conn, _):
    """Enable WAL mode and foreign keys for SQLite."""
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestSessionFactory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# ---------------------------------------------------------------------------
# Fake users for auth override
# ---------------------------------------------------------------------------

USER1_ID = str(uuid.uuid4())  # The reviewer
USER2_ID = str(uuid.uuid4())  # The agent owner

FAKE_USER1 = User(
    id=USER1_ID,
    email="reviewer@example.com",
    name="Reviewer",
    tier="free",
    credits=100,
    is_active=True,
    is_admin=False,
    is_verified=True,
    active_org_id=None,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _create_tables():
    """Create all tables once per test session."""

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
    except Exception:
        pass


@pytest_asyncio.fixture()
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a transactional DB session that rolls back after each test."""
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)

        # Insert the two users so FK constraints pass
        for uid, email, name in [
            (USER1_ID, "reviewer@example.com", "Reviewer"),
            (USER2_ID, "owner@example.com", "Agent Owner"),
        ]:
            await session.execute(
                text(
                    "INSERT OR IGNORE INTO users (id, email, name, tier, credits, is_active, is_admin, is_verified, email_notifications, email_digest) "
                    "VALUES (:id, :email, :name, :tier, :credits, :is_active, :is_admin, :is_verified, :email_notifications, :email_digest)"
                ),
                {
                    "id": uid,
                    "email": email,
                    "name": name,
                    "tier": "free",
                    "credits": 100,
                    "is_active": True,
                    "is_admin": False,
                    "is_verified": True,
                    "email_notifications": True,
                    "email_digest": "off",
                },
            )
        await session.flush()

        yield session

        await session.close()
        await trans.rollback()


@pytest_asyncio.fixture()
async def public_agent_id(db_session: AsyncSession) -> str:
    """Create a public agent owned by USER2 (not the reviewer)."""
    agent_id = str(uuid.uuid4())
    await db_session.execute(
        text(
            "INSERT INTO agents (id, user_id, name, system_prompt, model_preference, tools, max_steps, max_budget, is_active, is_public, clone_count, avg_rating, review_count, version, total_runs, success_rate) "
            "VALUES (:id, :user_id, :name, :system_prompt, :model_preference, :tools, :max_steps, :max_budget, :is_active, :is_public, :clone_count, :avg_rating, :review_count, :version, :total_runs, :success_rate)"
        ),
        {
            "id": agent_id,
            "user_id": USER2_ID,
            "name": "Test Public Agent",
            "system_prompt": "You are a test agent.",
            "model_preference": "auto",
            "tools": "[]",
            "max_steps": 10,
            "max_budget": 0.50,
            "is_active": True,
            "is_public": True,
            "clone_count": 0,
            "avg_rating": 0,
            "review_count": 0,
            "version": 1,
            "total_runs": 0,
            "success_rate": 0,
        },
    )
    await db_session.flush()
    await _used_by_reviewer(db_session, agent_id)
    return agent_id


async def _used_by_reviewer(db_session: AsyncSession, agent_id: str) -> None:
    """Reviews come from people who used the agent (api/v1/reviews.REVIEW_AFTER_RUNS):
    the reviewer's clone of it, with that many successful runs."""
    from app.api.v1.reviews import REVIEW_AFTER_RUNS
    from app.models.agent import Agent
    from app.models.run import Run
    clone = Agent(user_id=USER1_ID, name="Clone", system_prompt="x", source_agent_id=agent_id)
    db_session.add(clone)
    await db_session.flush()
    db_session.add_all(Run(agent_id=clone.id, user_id=USER1_ID, task="t", status="success")
                       for _ in range(REVIEW_AFTER_RUNS))
    await db_session.flush()


@pytest_asyncio.fixture()
async def own_agent_id(db_session: AsyncSession) -> str:
    """Create a public agent owned by USER1 (the reviewer) for self-review tests."""
    agent_id = str(uuid.uuid4())
    await db_session.execute(
        text(
            "INSERT INTO agents (id, user_id, name, system_prompt, model_preference, tools, max_steps, max_budget, is_active, is_public, clone_count, avg_rating, review_count, version, total_runs, success_rate) "
            "VALUES (:id, :user_id, :name, :system_prompt, :model_preference, :tools, :max_steps, :max_budget, :is_active, :is_public, :clone_count, :avg_rating, :review_count, :version, :total_runs, :success_rate)"
        ),
        {
            "id": agent_id,
            "user_id": USER1_ID,
            "name": "My Own Agent",
            "system_prompt": "You are my own agent.",
            "model_preference": "auto",
            "tools": "[]",
            "max_steps": 10,
            "max_budget": 0.50,
            "is_active": True,
            "is_public": True,
            "clone_count": 0,
            "avg_rating": 0,
            "review_count": 0,
            "version": 1,
            "total_runs": 0,
            "success_rate": 0,
        },
    )
    await db_session.flush()
    return agent_id


@pytest_asyncio.fixture()
async def private_agent_id(db_session: AsyncSession) -> str:
    """Create a private (non-public) agent owned by USER2."""
    agent_id = str(uuid.uuid4())
    await db_session.execute(
        text(
            "INSERT INTO agents (id, user_id, name, system_prompt, model_preference, tools, max_steps, max_budget, is_active, is_public, clone_count, avg_rating, review_count, version, total_runs, success_rate) "
            "VALUES (:id, :user_id, :name, :system_prompt, :model_preference, :tools, :max_steps, :max_budget, :is_active, :is_public, :clone_count, :avg_rating, :review_count, :version, :total_runs, :success_rate)"
        ),
        {
            "id": agent_id,
            "user_id": USER2_ID,
            "name": "Private Agent",
            "system_prompt": "You are a private agent.",
            "model_preference": "auto",
            "tools": "[]",
            "max_steps": 10,
            "max_budget": 0.50,
            "is_active": True,
            "is_public": False,
            "clone_count": 0,
            "avg_rating": 0,
            "review_count": 0,
            "version": 1,
            "total_runs": 0,
            "success_rate": 0,
        },
    )
    await db_session.flush()
    return agent_id


@pytest_asyncio.fixture()
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Build an httpx AsyncClient with dependency overrides."""
    from app import create_app

    app = create_app()

    async def _override_get_db():
        yield db_session

    async def _override_get_current_user():
        return FAKE_USER1

    async def _override_get_active_org(current_user=None, db=None):
        return None

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_get_current_user
    app.dependency_overrides[get_active_org] = _override_get_active_org

    # Patch rate limiter to be a no-op -- must patch both the source module
    # and the reviews module which imports the function directly.
    from app.core import rate_limit as _rl_mod
    from app.api.v1 import reviews as _reviews_mod
    _orig_core = _rl_mod.check_rate_limit
    _orig_reviews = _reviews_mod.check_rate_limit

    async def _noop_rate_limit(*a, **kw):
        pass

    _rl_mod.check_rate_limit = _noop_rate_limit
    _reviews_mod.check_rate_limit = _noop_rate_limit

    transport = ASGITransport(app=app)  # type: ignore[arg-type]
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    _rl_mod.check_rate_limit = _orig_core
    _reviews_mod.check_rate_limit = _orig_reviews
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

BASE_URL = "/api/v1/marketplace"


def _auth_headers() -> dict[str, str]:
    """Return a fake bearer token header (the dep override ignores it)."""
    return {"Authorization": "Bearer fake-token-for-tests"}


# ===========================================================================
# Tests
# ===========================================================================


@pytest.mark.asyncio
async def test_create_review(client: AsyncClient, public_agent_id: str):
    """POST /api/v1/marketplace/{agent_id}/reviews creates a review -- 201."""
    resp = await client.post(
        f"{BASE_URL}/{public_agent_id}/reviews",
        json={"rating": 5, "comment": "Excellent agent!"},
        headers=_auth_headers(),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "success"
    data = body["data"]
    assert data["rating"] == 5
    assert data["comment"] == "Excellent agent!"
    assert data["agent_id"] == public_agent_id
    assert data["is_mine"] is True and "user_id" not in data
    assert data["reviewer_name"] == "Reviewer"
    assert data["is_edited"] is False
    assert "id" in data


@pytest.mark.asyncio
async def test_list_reviews(client: AsyncClient, public_agent_id: str):
    """GET /api/v1/marketplace/{agent_id}/reviews returns a list."""
    # Create a review first
    await client.post(
        f"{BASE_URL}/{public_agent_id}/reviews",
        json={"rating": 4, "comment": "Good agent"},
        headers=_auth_headers(),
    )

    resp = await client.get(
        f"{BASE_URL}/{public_agent_id}/reviews",
        headers=_auth_headers(),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "success"
    assert isinstance(body["data"], list)
    assert len(body["data"]) >= 1
    assert "meta" in body
    # Check review structure
    review = body["data"][0]
    assert "rating" in review
    assert "comment" in review
    assert "reviewer_name" in review


@pytest.mark.asyncio
async def test_get_review_summary(client: AsyncClient, public_agent_id: str):
    """GET /api/v1/marketplace/{agent_id}/reviews/summary returns distribution."""
    # Create a review first
    await client.post(
        f"{BASE_URL}/{public_agent_id}/reviews",
        json={"rating": 3, "comment": "Average"},
        headers=_auth_headers(),
    )

    resp = await client.get(
        f"{BASE_URL}/{public_agent_id}/reviews/summary",
        headers=_auth_headers(),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "success"
    data = body["data"]
    assert "avg_rating" in data
    assert "review_count" in data
    assert "distribution" in data
    assert data["review_count"] >= 1
    # Distribution should have keys "1" through "5"
    for i in range(1, 6):
        assert str(i) in data["distribution"]


@pytest.mark.asyncio
async def test_get_my_review(client: AsyncClient, public_agent_id: str):
    """GET /api/v1/marketplace/{agent_id}/reviews/mine returns the user's review."""
    # Create a review first
    await client.post(
        f"{BASE_URL}/{public_agent_id}/reviews",
        json={"rating": 4, "comment": "Nice!"},
        headers=_auth_headers(),
    )

    resp = await client.get(
        f"{BASE_URL}/{public_agent_id}/reviews/mine",
        headers=_auth_headers(),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "success"
    data = body["data"]
    assert data is not None
    assert data["rating"] == 4
    assert data["comment"] == "Nice!"
    assert data["is_mine"] is True and "user_id" not in data


@pytest.mark.asyncio
async def test_get_my_review_none(client: AsyncClient, public_agent_id: str):
    """GET /api/v1/marketplace/{agent_id}/reviews/mine returns null when no review exists."""
    resp = await client.get(
        f"{BASE_URL}/{public_agent_id}/reviews/mine",
        headers=_auth_headers(),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "success"
    assert body["data"] is None


@pytest.mark.asyncio
async def test_update_my_review(client: AsyncClient, public_agent_id: str):
    """PUT /api/v1/marketplace/{agent_id}/reviews/mine updates rating/comment."""
    # Create a review first
    await client.post(
        f"{BASE_URL}/{public_agent_id}/reviews",
        json={"rating": 3, "comment": "OK"},
        headers=_auth_headers(),
    )

    # Update it
    resp = await client.put(
        f"{BASE_URL}/{public_agent_id}/reviews/mine",
        json={"rating": 5, "comment": "Actually great!"},
        headers=_auth_headers(),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "success"
    data = body["data"]
    assert data["rating"] == 5
    assert data["comment"] == "Actually great!"
    assert data["is_edited"] is True


@pytest.mark.asyncio
async def test_delete_my_review(client: AsyncClient, public_agent_id: str):
    """DELETE /api/v1/marketplace/{agent_id}/reviews/mine -- 204."""
    # Create a review first
    await client.post(
        f"{BASE_URL}/{public_agent_id}/reviews",
        json={"rating": 2, "comment": "Not great"},
        headers=_auth_headers(),
    )

    resp = await client.delete(
        f"{BASE_URL}/{public_agent_id}/reviews/mine",
        headers=_auth_headers(),
    )
    assert resp.status_code == 204

    # Verify it is gone
    mine_resp = await client.get(
        f"{BASE_URL}/{public_agent_id}/reviews/mine",
        headers=_auth_headers(),
    )
    assert mine_resp.status_code == 200
    assert mine_resp.json()["data"] is None


@pytest.mark.asyncio
async def test_cannot_review_own_agent(client: AsyncClient, own_agent_id: str):
    """POST review on own agent returns 403 SELF_REVIEW."""
    resp = await client.post(
        f"{BASE_URL}/{own_agent_id}/reviews",
        json={"rating": 5, "comment": "I love my own agent"},
        headers=_auth_headers(),
    )
    assert resp.status_code == 403, resp.text
    detail = resp.json()["detail"]
    assert detail["code"] == "SELF_REVIEW"


@pytest.mark.asyncio
async def test_cannot_create_duplicate_review(client: AsyncClient, public_agent_id: str):
    """Creating two reviews for the same agent returns 409 ALREADY_REVIEWED."""
    payload = {"rating": 4, "comment": "First review"}
    resp1 = await client.post(
        f"{BASE_URL}/{public_agent_id}/reviews",
        json=payload,
        headers=_auth_headers(),
    )
    assert resp1.status_code == 201

    resp2 = await client.post(
        f"{BASE_URL}/{public_agent_id}/reviews",
        json={"rating": 3, "comment": "Second review"},
        headers=_auth_headers(),
    )
    assert resp2.status_code == 409, resp2.text
    detail = resp2.json()["detail"]
    assert detail["code"] == "ALREADY_REVIEWED"


@pytest.mark.asyncio
async def test_rating_validation_rejects_out_of_range(client: AsyncClient, public_agent_id: str):
    """Ratings < 1 or > 5 are rejected with 422."""
    for rating in [0, -1, 6, 100]:
        resp = await client.post(
            f"{BASE_URL}/{public_agent_id}/reviews",
            json={"rating": rating, "comment": "Bad rating"},
            headers=_auth_headers(),
        )
        assert resp.status_code == 422, (
            f"Expected 422 for rating={rating}, got {resp.status_code}: {resp.text}"
        )


@pytest.mark.asyncio
async def test_review_for_non_public_agent(client: AsyncClient, private_agent_id: str):
    """Reviewing a non-public agent returns 404."""
    resp = await client.post(
        f"{BASE_URL}/{private_agent_id}/reviews",
        json={"rating": 5, "comment": "Should fail"},
        headers=_auth_headers(),
    )
    assert resp.status_code == 404, resp.text
    detail = resp.json()["detail"]
    assert detail["code"] == "AGENT_NOT_FOUND"


@pytest.mark.asyncio
async def test_review_for_nonexistent_agent(client: AsyncClient):
    """Reviewing a non-existent agent returns 404."""
    fake_id = str(uuid.uuid4())
    resp = await client.post(
        f"{BASE_URL}/{fake_id}/reviews",
        json={"rating": 5, "comment": "Should fail"},
        headers=_auth_headers(),
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.asyncio
async def test_full_review_lifecycle(client: AsyncClient, public_agent_id: str):
    """End-to-end: create -> get mine -> update -> list -> summary -> delete."""
    # 1. Create
    create_resp = await client.post(
        f"{BASE_URL}/{public_agent_id}/reviews",
        json={"rating": 4, "comment": "Great agent"},
        headers=_auth_headers(),
    )
    assert create_resp.status_code == 201
    review_data = create_resp.json()["data"]
    assert review_data["rating"] == 4

    # 2. Get mine
    mine_resp = await client.get(
        f"{BASE_URL}/{public_agent_id}/reviews/mine",
        headers=_auth_headers(),
    )
    assert mine_resp.status_code == 200
    mine_data = mine_resp.json()["data"]
    assert mine_data is not None
    assert mine_data["rating"] == 4
    assert mine_data["comment"] == "Great agent"

    # 3. Update
    update_resp = await client.put(
        f"{BASE_URL}/{public_agent_id}/reviews/mine",
        json={"rating": 5, "comment": "Updated: even better!"},
        headers=_auth_headers(),
    )
    assert update_resp.status_code == 200
    updated_data = update_resp.json()["data"]
    assert updated_data["rating"] == 5
    assert updated_data["comment"] == "Updated: even better!"
    assert updated_data["is_edited"] is True

    # 4. List -- should contain the review
    list_resp = await client.get(
        f"{BASE_URL}/{public_agent_id}/reviews",
        headers=_auth_headers(),
    )
    assert list_resp.status_code == 200
    reviews = list_resp.json()["data"]
    assert len(reviews) >= 1
    review_ids = [r["id"] for r in reviews]
    assert review_data["id"] in review_ids

    # 5. Summary -- should reflect the updated rating
    summary_resp = await client.get(
        f"{BASE_URL}/{public_agent_id}/reviews/summary",
        headers=_auth_headers(),
    )
    assert summary_resp.status_code == 200
    summary = summary_resp.json()["data"]
    assert summary["review_count"] >= 1
    assert summary["avg_rating"] > 0
    # The distribution should have at least 1 review in the "5" bucket
    assert summary["distribution"]["5"] >= 1

    # 6. Delete
    del_resp = await client.delete(
        f"{BASE_URL}/{public_agent_id}/reviews/mine",
        headers=_auth_headers(),
    )
    assert del_resp.status_code == 204

    # Verify gone
    gone_resp = await client.get(
        f"{BASE_URL}/{public_agent_id}/reviews/mine",
        headers=_auth_headers(),
    )
    assert gone_resp.status_code == 200
    assert gone_resp.json()["data"] is None
