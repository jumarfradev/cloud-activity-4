"""Redis adapter for session persistence.

Implements ``SessionPersistencePort`` on top of Redis. This is what the activity
asks for, and it buys two concrete things over the in-memory dictionary:

1. **Horizontal scaling.** Sessions live outside the process, so the API can run
   with several workers/replicas behind a load balancer and any of them can
   validate any token. With an in-process dict, a token issued by worker A would
   be unknown to worker B.
2. **Expiration for free.** Redis evicts keys itself via TTL (``SETEX``), so
   sessions expire without us writing any cleanup job.

Tokens are deliberately *not* stored in the relational database: they are
short-lived, high-churn, key-value data — exactly Redis's use case.
"""

import uuid

import redis.asyncio as aioredis

from ..domain.ports import SessionPersistencePort

KEY_PREFIX = "session:"


class SessionRedisPersistenceService(SessionPersistencePort):
    def __init__(self, url: str, ttl_seconds: int = 3600) -> None:
        self._redis = aioredis.from_url(url, decode_responses=True)
        self._ttl = ttl_seconds

    async def create(self, external_id: int) -> str:
        token = str(uuid.uuid4())
        # Store and expire in a single round-trip (`ex` = TTL in seconds).
        await self._redis.set(f"{KEY_PREFIX}{token}", str(external_id), ex=self._ttl)
        return token

    async def resolve(self, token: str) -> int | None:
        value = await self._redis.get(f"{KEY_PREFIX}{token}")
        return int(value) if value is not None else None

    async def delete(self, token: str) -> bool:
        # DEL returns the number of keys removed: 0 means the token was already
        # gone (logged out, or expired).
        return await self._redis.delete(f"{KEY_PREFIX}{token}") > 0

    async def ttl(self, token: str) -> int | None:
        """Remaining lifetime in seconds (useful for diagnostics/tests)."""
        remaining = await self._redis.ttl(f"{KEY_PREFIX}{token}")
        return remaining if remaining and remaining > 0 else None
