"""Tortoise ORM configuration.

This ``TORTOISE_ORM`` dict is the single source of truth for both the running
application (see ``app.main``) and the Aerich migration tool (see the
``[tool.aerich]`` section in ``pyproject.toml``). ``aerich.models`` is included
so Aerich can track applied migrations in its own table.
"""

from app.config import settings

TORTOISE_ORM = {
    "connections": {"default": settings.database_url},
    "apps": {
        "models": {
            "models": [
                "app.authentication.models",
                "app.files.models",
                "aerich.models",
            ],
            "default_connection": "default",
        }
    },
}
