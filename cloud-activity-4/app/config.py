"""Typed application configuration (pydantic-settings).

Every backend is selectable from the environment. That is what makes the
persistence services *interchangeable*: the dependency-injection containers read
these flags and wire either Redis or the in-memory store, either S3/MinIO or the
local disk, without a single change in the domain.
"""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- PostgreSQL (users + file metadata) -------------------------------
    postgres_user: str = "cloud"
    postgres_password: str = "cloud"
    postgres_db: str = "cloud"
    postgres_host: str = "db"
    postgres_port: int = 5432

    # --- Redis (session tokens) -------------------------------------------
    session_backend: Literal["redis", "memory"] = "redis"
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_db: int = 0
    session_ttl_seconds: int = 3600  # Redis expires sessions on its own

    # --- Object storage (file contents) -----------------------------------
    storage_backend: Literal["s3", "local"] = "s3"
    s3_bucket: str = "files"
    s3_region: str = "us-east-1"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    # Endpoint the API uses (inside the compose network). Leave empty for real AWS S3.
    s3_endpoint_url: str | None = "http://minio:9000"
    # Endpoint embedded in pre-signed URLs, i.e. the one the user's browser can reach.
    s3_public_endpoint_url: str | None = "http://localhost:9000"
    presigned_url_ttl_seconds: int = 3600

    # Only used by the local-disk storage adapter.
    storage_dir: str = "storage/files"

    # --- Inter-service ----------------------------------------------------
    auth_base_url: str = "http://localhost:8000"

    # Dev/test convenience: create tables on startup instead of via Aerich.
    generate_schemas: bool = False

    @property
    def database_url(self) -> str:
        return (
            f"postgres://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


settings = Settings()
