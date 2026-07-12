"""PostgreSQL adapter for file-metadata persistence (Tortoise ORM)."""

from ..domain.business_objects import FileBO
from ..domain.ports import FilePersistencePort
from ..models import File


class FilePostgresPersistenceService(FilePersistencePort):
    async def list_by_owner(self, owner_id: int) -> list[FileBO]:
        rows = await File.filter(owner_id=owner_id)
        return [self._to_bo(r) for r in rows]

    async def create(self, filename: str, description: str | None, owner_id: int) -> FileBO:
        row = await File.create(filename=filename, description=description, owner_id=owner_id)
        return self._to_bo(row)

    async def get(self, file_id: int) -> FileBO | None:
        row = await File.get_or_none(id=file_id)
        return self._to_bo(row) if row else None

    async def set_content(self, file_id: int, content_key: str, content_type: str | None) -> FileBO:
        row = await File.get(id=file_id)
        row.content_key = content_key
        row.content_type = content_type
        await row.save()
        return self._to_bo(row)

    async def delete(self, file_id: int) -> None:
        await File.filter(id=file_id).delete()

    @staticmethod
    def _to_bo(row: File) -> FileBO:
        return FileBO(
            id=row.id,
            filename=row.filename,
            description=row.description,
            owner_id=row.owner_id,
            content_key=row.content_key,
            content_type=row.content_type,
        )
