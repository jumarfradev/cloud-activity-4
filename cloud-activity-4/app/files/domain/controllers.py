"""Files controllers (use cases).

Each controller verifies the token through the ``AuthenticationPort``, performs
the ownership/consistency checks, and delegates to the injected ports. They know
nothing about FastAPI, Tortoise, boto3 or Redis — which is exactly why the same
code runs against local disk or S3 with no modification.
"""

from app.shared.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    UnsupportedMediaTypeError,
)

from .business_objects import FileBO
from .ports import AuthenticationPort, FilePersistencePort, FileStoragePort, PdfMergerPort

PDF_MEDIA_TYPE = "application/pdf"


class _AuthenticatedController:
    """Resolves the caller from the ``Auth`` token via the authentication service."""

    def __init__(self, authentication: AuthenticationPort) -> None:
        self._auth = authentication

    async def _owner_id(self, token: str) -> int:
        owner_id = await self._auth.introspect(token)
        if owner_id is None:
            raise UnauthorizedError("Invalid or expired session token.")
        return owner_id


async def _get_owned(files: FilePersistencePort, file_id: int, owner_id: int) -> FileBO:
    """Fetch a file ensuring it exists (404) and belongs to the caller (403)."""
    record = await files.get(file_id)
    if record is None:
        raise NotFoundError("File not found.")
    if record.owner_id != owner_id:
        raise ForbiddenError("This file does not belong to you.")
    return record


async def _enrich(file: FileBO, storage: FileStoragePort, ttl: int) -> FileBO:
    """Attach size and a pre-signed download URL from the object store."""
    if file.content_key:
        file.size_bytes = await storage.size(file.content_key)
        file.download_url = await storage.download_url(file.content_key, expires_in=ttl)
    return file


class ListFilesController(_AuthenticatedController):
    def __init__(
        self,
        authentication: AuthenticationPort,
        file_persistence: FilePersistencePort,
        file_storage: FileStoragePort,
        url_ttl: int = 3600,
    ) -> None:
        super().__init__(authentication)
        self._files = file_persistence
        self._storage = file_storage
        self._ttl = url_ttl

    async def __call__(self, token: str) -> list[FileBO]:
        owner_id = await self._owner_id(token)
        files = await self._files.list_by_owner(owner_id)
        return [await _enrich(f, self._storage, self._ttl) for f in files]


class CreateFileController(_AuthenticatedController):
    def __init__(
        self, authentication: AuthenticationPort, file_persistence: FilePersistencePort
    ) -> None:
        super().__init__(authentication)
        self._files = file_persistence

    async def __call__(self, token: str, filename: str, description: str | None) -> FileBO:
        owner_id = await self._owner_id(token)
        return await self._files.create(filename, description, owner_id)


class GetFileController(_AuthenticatedController):
    def __init__(
        self,
        authentication: AuthenticationPort,
        file_persistence: FilePersistencePort,
        file_storage: FileStoragePort,
        url_ttl: int = 3600,
    ) -> None:
        super().__init__(authentication)
        self._files = file_persistence
        self._storage = file_storage
        self._ttl = url_ttl

    async def __call__(self, token: str, file_id: int) -> FileBO:
        owner_id = await self._owner_id(token)
        record = await _get_owned(self._files, file_id, owner_id)
        return await _enrich(record, self._storage, self._ttl)


class UploadFileContentController(_AuthenticatedController):
    def __init__(
        self,
        authentication: AuthenticationPort,
        file_persistence: FilePersistencePort,
        file_storage: FileStoragePort,
    ) -> None:
        super().__init__(authentication)
        self._files = file_persistence
        self._storage = file_storage

    async def __call__(
        self,
        token: str,
        file_id: int,
        data: bytes,
        original_filename: str,
        content_type: str | None,
    ) -> None:
        owner_id = await self._owner_id(token)
        record = await _get_owned(self._files, file_id, owner_id)
        # Replacing content: drop the previous object so we leave no orphans.
        if record.content_key:
            await self._storage.delete(record.content_key)
        key = await self._storage.save(data, original_filename, content_type)
        await self._files.set_content(file_id, key, content_type)


class DeleteFileController(_AuthenticatedController):
    def __init__(
        self,
        authentication: AuthenticationPort,
        file_persistence: FilePersistencePort,
        file_storage: FileStoragePort,
    ) -> None:
        super().__init__(authentication)
        self._files = file_persistence
        self._storage = file_storage

    async def __call__(self, token: str, file_id: int) -> None:
        owner_id = await self._owner_id(token)
        record = await _get_owned(self._files, file_id, owner_id)
        # Delete the object from the store as well as the metadata row.
        if record.content_key:
            await self._storage.delete(record.content_key)
        await self._files.delete(file_id)


class MergeFilesController(_AuthenticatedController):
    def __init__(
        self,
        authentication: AuthenticationPort,
        file_persistence: FilePersistencePort,
        file_storage: FileStoragePort,
        pdf_merger: PdfMergerPort,
        url_ttl: int = 3600,
    ) -> None:
        super().__init__(authentication)
        self._files = file_persistence
        self._storage = file_storage
        self._pdf = pdf_merger
        self._ttl = url_ttl

    async def __call__(self, token: str, file_ids: list[int]) -> FileBO:
        owner_id = await self._owner_id(token)
        if len(file_ids) < 2:
            raise BadRequestError("At least two files are required to merge.")

        documents: list[bytes] = []
        for file_id in file_ids:
            record = await _get_owned(self._files, file_id, owner_id)
            if not record.content_key:
                raise BadRequestError(f"File {file_id} has no content to merge.")
            if record.content_type != PDF_MEDIA_TYPE:
                raise UnsupportedMediaTypeError(f"File {file_id} is not a PDF.")
            documents.append(await self._storage.read(record.content_key))

        merged = await self._pdf.merge(documents)
        key = await self._storage.save(merged, "merged.pdf", PDF_MEDIA_TYPE)

        ids = "_".join(map(str, file_ids))
        new_file = await self._files.create(
            filename=f"merged_{ids}.pdf",
            description=f"Merge of files {', '.join(map(str, file_ids))}.",
            owner_id=owner_id,
        )
        record = await self._files.set_content(new_file.id, key, PDF_MEDIA_TYPE)
        return await _enrich(record, self._storage, self._ttl)
