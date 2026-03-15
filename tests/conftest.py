"""
Shared fixtures for all tests.

Uses SQLite (aiosqlite) for DB and fakeredis for Redis so no external
services are needed to run the test suite.
"""

import asyncio
import uuid
from typing import AsyncGenerator

import fakeredis.aioredis
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.database import Base
from app.dependencies import get_db
from app.models import Link, User  # noqa: F401 — register models
from app.redis import get_redis

# ───────── In-memory SQLite engine ─────────
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(TEST_DATABASE_URL, echo=False)
TestSession = async_sessionmaker(
    test_engine, class_=AsyncSession, expire_on_commit=False
)

# ───────── Fake Redis ─────────
fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)


# ───────── Dependency overrides ─────────
async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
    async with TestSession() as session:
        yield session


def override_get_redis():
    return fake_redis


# ───────── Session-scoped event loop ─────────
@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ───────── Create / drop tables once per session ─────────
@pytest_asyncio.fixture(scope="session", autouse=True)
async def setup_database():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await test_engine.dispose()


# ───────── Clean tables between tests ─────────
@pytest_asyncio.fixture(autouse=True)
async def clean_tables():
    """Delete all rows after each test to ensure isolation."""
    yield
    async with TestSession() as session:
        for table in reversed(Base.metadata.sorted_tables):
            await session.execute(table.delete())
        await session.commit()
    await fake_redis.flushall()


# ───────── Async HTTP client ─────────
@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    # Import app here to avoid import-time side-effects
    from app.main import app
    import app.redis as redis_module

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis

    # Patch redis_client at module level so direct get_redis() calls
    # in routers (not going through Depends()) return fake_redis.
    original_redis_client = redis_module.redis_client
    redis_module.redis_client = fake_redis

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    redis_module.redis_client = original_redis_client
    app.dependency_overrides.clear()


# ───────── Helper: register + login → headers ─────────
@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient) -> dict[str, str]:
    username = f"testuser_{uuid.uuid4().hex[:8]}"
    password = "testpass123"
    await client.post(
        "/auth/register",
        json={"username": username, "password": password},
    )
    resp = await client.post(
        "/auth/login",
        data={"username": username, "password": password},
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ───────── Helper: create a link (authenticated) ─────────
@pytest_asyncio.fixture
async def created_link(client: AsyncClient, auth_headers: dict):
    resp = await client.post(
        "/links/shorten",
        json={"original_url": "https://example.com/test-page"},
        headers=auth_headers,
    )
    return resp.json()
