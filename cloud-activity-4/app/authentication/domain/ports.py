"""Ports (interfaces) for the authentication domain.

Following the Dependency Inversion Principle, the domain depends on these
abstractions, never on concrete implementations. The persistence layer provides
the concrete adapters (a PostgreSQL adapter for users, an in-memory adapter for
sessions). Swapping an implementation (e.g. moving sessions to Redis) means
writing a new adapter that honours the same contract — no domain change.
"""

import abc

from .business_objects import UserBO


class UserPersistencePort(abc.ABC):
    """Persistence contract for users."""

    @abc.abstractmethod
    async def exists(self, email: str) -> bool: ...

    @abc.abstractmethod
    async def create(
        self, email: str, password_hash: str, name: str | None, address: str | None
    ) -> UserBO: ...

    @abc.abstractmethod
    async def get_by_email(self, email: str) -> UserBO | None: ...

    @abc.abstractmethod
    async def get_by_external_id(self, external_id: int) -> UserBO | None: ...


class SessionPersistencePort(abc.ABC):
    """Persistence contract for sessions (tokens).

    Tokens are deliberately NOT stored in the relational database (a design
    note stressed in class; they will move to Redis later). The in-memory
    adapter is the current implementation.
    """

    @abc.abstractmethod
    async def create(self, external_id: int) -> str: ...

    @abc.abstractmethod
    async def resolve(self, token: str) -> int | None: ...

    @abc.abstractmethod
    async def delete(self, token: str) -> bool: ...
