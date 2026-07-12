"""Redis session adapter: the two properties that justify choosing Redis."""

import asyncio

import pytest

from app.authentication.persistence.session_redis import SessionRedisPersistenceService
from app.config import settings


@pytest.fixture
def redis_sessions():
    return SessionRedisPersistenceService(settings.redis_url, ttl_seconds=2)


def test_token_resolves_to_its_user(redis_sessions):
    async def run():
        token = await redis_sessions.create(external_id=7)
        assert await redis_sessions.resolve(token) == 7

    asyncio.run(run())


def test_session_expires_on_its_own(redis_sessions):
    """Redis evicts the key via TTL: no cleanup job anywhere in our code."""

    async def run():
        token = await redis_sessions.create(external_id=7)
        assert await redis_sessions.ttl(token) is not None
        await asyncio.sleep(3)  # ttl_seconds = 2
        assert await redis_sessions.resolve(token) is None

    asyncio.run(run())


def test_delete_is_idempotent(redis_sessions):
    async def run():
        token = await redis_sessions.create(external_id=7)
        assert await redis_sessions.delete(token) is True
        assert await redis_sessions.delete(token) is False

    asyncio.run(run())


def test_sessions_are_shared_across_instances(redis_sessions):
    """A second process/worker sees the same session: this is what lets the API
    scale horizontally, which an in-memory dict could never do."""

    async def run():
        token = await redis_sessions.create(external_id=99)
        other_worker = SessionRedisPersistenceService(settings.redis_url, ttl_seconds=2)
        assert await other_worker.resolve(token) == 99

    asyncio.run(run())
