"""PostgreSQL adapter for user persistence (Tortoise ORM).

Concrete implementation of ``UserPersistencePort``. It is the only place that
knows about the Tortoise ``User`` model; it converts rows into domain
``UserBO`` objects so nothing outside this file depends on the ORM.
"""

from ..domain.business_objects import UserBO
from ..domain.ports import UserPersistencePort
from ..models import User


class UserVOPostgresPersistenceService(UserPersistencePort):
    async def exists(self, email: str) -> bool:
        return await User.exists(email=email)

    async def create(
        self, email: str, password_hash: str, name: str | None, address: str | None
    ) -> UserBO:
        user = await User.create(
            email=email, password_hash=password_hash, name=name, address=address
        )
        return self._to_bo(user)

    async def get_by_email(self, email: str) -> UserBO | None:
        user = await User.get_or_none(email=email)
        return self._to_bo(user) if user else None

    async def get_by_external_id(self, external_id: int) -> UserBO | None:
        user = await User.get_or_none(external_id=external_id)
        return self._to_bo(user) if user else None

    @staticmethod
    def _to_bo(user: User) -> UserBO:
        return UserBO(
            external_id=user.external_id,
            email=user.email,
            password_hash=user.password_hash,
            name=user.name,
            address=user.address,
        )
