"""Local-disk adapter for object storage.

Implements the *same* ``FileStoragePort`` as the S3 adapter, so the two are
fully interchangeable through dependency injection (flip STORAGE_BACKEND in the
environment; no other line of code changes). It is kept as the offline/dev
fallback.

The one thing a filesystem cannot do is issue pre-signed URLs, so
``download_url`` honestly returns ``None`` rather than faking one.
"""

import asyncio
import os
import uuid

from ..domain.ports import FileStoragePort


class LocalFileStorageService(FileStoragePort):
    def __init__(self, storage_dir: str) -> None:
        self._dir = storage_dir
        os.makedirs(self._dir, exist_ok=True)

    def _path(self, key: str) -> str:
        return os.path.join(self._dir, key)

    async def save(self, data: bytes, original_filename: str, content_type: str | None) -> str:
        extension = os.path.splitext(original_filename or "")[1]
        key = f"{uuid.uuid4()}{extension}"
        await asyncio.to_thread(self._write, self._path(key), data)
        return key

    @staticmethod
    def _write(path: str, data: bytes) -> None:
        with open(path, "wb") as handle:
            handle.write(data)

    async def read(self, key: str) -> bytes:
        return await asyncio.to_thread(lambda: open(self._path(key), "rb").read())

    async def delete(self, key: str) -> None:
        path = self._path(key)
        if os.path.exists(path):
            await asyncio.to_thread(os.remove, path)

    async def size(self, key: str) -> int | None:
        path = self._path(key)
        return os.path.getsize(path) if os.path.exists(path) else None

    async def download_url(self, key: str, expires_in: int = 3600) -> str | None:
        return None  # a plain filesystem cannot hand out signed, public URLs
