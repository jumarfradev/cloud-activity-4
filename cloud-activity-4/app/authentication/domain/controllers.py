"""Authentication controllers (use cases).

Each controller encapsulates the logic of a single endpoint, receives its
dependencies through the constructor (dependency injection) and exposes the
operation through ``__call__`` — one class, one responsibility (SRP). The
controllers depend only on the domain *ports*, so they are unaware of Tortoise,
FastAPI or any concrete technology.
"""

import hashlib

from app.shared.exceptions import ConflictError, UnauthorizedError

from .business_objects import UserBO
from .ports import SessionPersistencePort, UserPersistencePort


def _hash_password(email: str, password: str) -> str:
    """SHA-256 of the password salted with the unique e-mail.

    The e-mail is a per-user salt, so equal passwords yield different digests.
    PRODUCTION NOTE: SHA-256 is fast and thus weak for passwords; a real system
    should use Argon2/bcrypt/scrypt (or PBKDF2 with a high iteration count).
    """
    return hashlib.sha256(f"{email}{password}".encode()).hexdigest()


class RegisterController:
    def __init__(self, user_persistence: UserPersistencePort) -> None:
        self._users = user_persistence

    async def __call__(
        self, email: str, password: str, name: str | None, address: str | None
    ) -> UserBO:
        if await self._users.exists(email):
            raise ConflictError("A user with this e-mail already exists.")
        return await self._users.create(
            email=email,
            password_hash=_hash_password(email, password),
            name=name,
            address=address,
        )


class LoginController:
    def __init__(
        self,
        user_persistence: UserPersistencePort,
        session_persistence: SessionPersistencePort,
    ) -> None:
        self._users = user_persistence
        self._sessions = session_persistence

    async def __call__(self, email: str, password: str) -> str:
        user = await self._users.get_by_email(email)
        # Uniform 401 (unknown user or wrong password) to avoid user enumeration.
        if user is None or user.password_hash != _hash_password(email, password):
            raise UnauthorizedError("Invalid credentials.")
        return await self._sessions.create(user.external_id)


class LogoutController:
    def __init__(self, session_persistence: SessionPersistencePort) -> None:
        self._sessions = session_persistence

    async def __call__(self, token: str) -> None:
        if not await self._sessions.delete(token):
            raise UnauthorizedError("Invalid session token.")


class IntrospectController:
    def __init__(
        self,
        user_persistence: UserPersistencePort,
        session_persistence: SessionPersistencePort,
    ) -> None:
        self._users = user_persistence
        self._sessions = session_persistence

    async def __call__(self, token: str) -> UserBO:
        external_id = await self._sessions.resolve(token)
        if external_id is None:
            raise UnauthorizedError("Invalid session token.")
        user = await self._users.get_by_external_id(external_id)
        if user is None:
            raise UnauthorizedError("Invalid session token.")
        return user
