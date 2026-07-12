"""Dependency-injection container for the authentication app.

This is the composition root: the *only* place that names concrete classes. The
session store is selected from configuration, so Redis and the in-memory
implementation are completely interchangeable — the domain never learns which
one it got.
"""

from dependency_injector import containers, providers

from app.config import settings

from ..domain.controllers import (
    IntrospectController,
    LoginController,
    LogoutController,
    RegisterController,
)
from ..persistence.session_memory import SessionInMemoryPersistenceService
from ..persistence.session_redis import SessionRedisPersistenceService
from ..persistence.user_postgres import UserVOPostgresPersistenceService


class AuthenticationContainer(containers.DeclarativeContainer):
    user_persistence = providers.Singleton(UserVOPostgresPersistenceService)

    # Swap the session backend with a single environment variable
    # (SESSION_BACKEND=redis|memory). Nothing else in the codebase changes.
    session_persistence = providers.Singleton(
        providers.Selector(
            lambda: settings.session_backend,
            redis=providers.Singleton(
                SessionRedisPersistenceService,
                url=settings.redis_url,
                ttl_seconds=settings.session_ttl_seconds,
            ),
            memory=providers.Singleton(SessionInMemoryPersistenceService),
        )
    )

    register_controller = providers.Singleton(RegisterController, user_persistence=user_persistence)
    login_controller = providers.Singleton(
        LoginController,
        user_persistence=user_persistence,
        session_persistence=session_persistence,
    )
    logout_controller = providers.Singleton(
        LogoutController, session_persistence=session_persistence
    )
    introspect_controller = providers.Singleton(
        IntrospectController,
        user_persistence=user_persistence,
        session_persistence=session_persistence,
    )


container = AuthenticationContainer()
