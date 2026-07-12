"""In-memory adapter for session persistence.

Tokens are intentionally kept out of the relational database (they will move to
Redis in a later stage). This adapter honours ``SessionPersistencePort`` with a
plain dictionary; replacing it with a Redis adapter would require no change in
the domain.
"""

import uuid

from ..domain.ports import SessionPersistencePort


class SessionInMemoryPersistenceService(SessionPersistencePort):
    def __init__(self) -> None:
        self._sessions: dict[str, int] = {}

    async def create(self, external_id: int) -> str:
        token = str(uuid.uuid4())
        self._sessions[token] = external_id
        return token

    async def resolve(self, token: str) -> int | None:
        return self._sessions.get(token)

    async def delete(self, token: str) -> bool:
        return self._sessions.pop(token, None) is not None
