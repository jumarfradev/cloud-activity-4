"""Ports (interfaces) for the files domain.

The files domain depends only on these abstractions:

* ``FilePersistencePort``  — metadata persistence (PostgreSQL adapter).
* ``FileStoragePort``      — object storage for the physical bytes. Implemented
                             by an S3/MinIO adapter and by a local-disk adapter;
                             they are interchangeable through dependency
                             injection without touching a line of the domain.
* ``PdfMergerPort``        — PDF merging.
* ``AuthenticationPort``   — token validation over HTTP.

Note the storage port speaks **keys and bytes**, never filesystem paths: an
object store has no filesystem, so a path-based contract would have leaked the
local-disk implementation into the domain and made S3 impossible to plug in.
"""

import abc

from .business_objects import FileBO


class FilePersistencePort(abc.ABC):
    @abc.abstractmethod
    async def list_by_owner(self, owner_id: int) -> list[FileBO]: ...

    @abc.abstractmethod
    async def create(self, filename: str, description: str | None, owner_id: int) -> FileBO: ...

    @abc.abstractmethod
    async def get(self, file_id: int) -> FileBO | None: ...

    @abc.abstractmethod
    async def set_content(
        self, file_id: int, content_key: str, content_type: str | None
    ) -> FileBO: ...

    @abc.abstractmethod
    async def delete(self, file_id: int) -> None: ...


class FileStoragePort(abc.ABC):
    """Object-storage contract (S3/MinIO adapter, local-disk adapter)."""

    @abc.abstractmethod
    async def save(self, data: bytes, original_filename: str, content_type: str | None) -> str:
        """Store ``data`` and return the object key."""

    @abc.abstractmethod
    async def read(self, key: str) -> bytes:
        """Return the bytes stored under ``key``."""

    @abc.abstractmethod
    async def delete(self, key: str) -> None: ...

    @abc.abstractmethod
    async def size(self, key: str) -> int | None:
        """Size in bytes, or ``None`` if the object does not exist."""

    @abc.abstractmethod
    async def download_url(self, key: str, expires_in: int = 3600) -> str | None:
        """Pre-signed, time-limited URL so clients download straight from the
        object store instead of streaming through our server. Adapters that
        cannot offer this (local disk) return ``None``."""


class PdfMergerPort(abc.ABC):
    @abc.abstractmethod
    async def merge(self, documents: list[bytes]) -> bytes:
        """Merge the given PDFs (as bytes) and return the resulting document."""


class AuthenticationPort(abc.ABC):
    @abc.abstractmethod
    async def introspect(self, token: str) -> int | None:
        """Return the owner's external_id for a valid token, else ``None``."""
