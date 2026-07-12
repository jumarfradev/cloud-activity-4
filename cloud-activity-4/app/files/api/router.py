"""Files API router.

Thin HTTP layer: it maps requests to domain controllers (resolved from the DI
container) and shapes the responses. Static routes (``/files/merge``) are
declared before dynamic ones (``/files/{file_id}``) so FastAPI does not capture
"merge" as an id.
"""

from fastapi import APIRouter, Depends, File, Header, UploadFile, status
from pydantic import BaseModel, Field

from ..dependency_injection.container import container
from ..domain.business_objects import FileBO

router = APIRouter(prefix="/files", tags=["files"])


class FileCreateRequest(BaseModel):
    filename: str
    description: str | None = None


class FileCreatedResponse(BaseModel):
    id: int


class FileInfo(BaseModel):
    id: int
    filename: str
    description: str | None = None
    owner_id: int
    content_type: str | None = None
    has_content: bool = False
    size_bytes: int | None = None
    download_url: str | None = Field(
        default=None,
        description=(
            "Pre-signed, time-limited URL to download the object straight from "
            "the object store (S3/MinIO), bypassing this API. Null when the "
            "local-disk backend is in use or no content has been uploaded."
        ),
    )


class MergeRequest(BaseModel):
    # The "at least two files" rule is enforced in the domain (400), where the
    # activity places consistency checks.
    file_ids: list[int] = Field(..., description="Two or more file ids to merge.")


class MessageResponse(BaseModel):
    message: str


def _auth_header(auth: str = Header(..., alias="Auth", description="Session token.")) -> str:
    return auth


def _to_info(bo: FileBO) -> FileInfo:
    return FileInfo(
        id=bo.id,
        filename=bo.filename,
        description=bo.description,
        owner_id=bo.owner_id,
        content_type=bo.content_type,
        has_content=bo.has_content,
        size_bytes=bo.size_bytes,
        download_url=bo.download_url,
    )


@router.get("", response_model=list[FileInfo], summary="List the caller's files")
async def list_files(auth: str = Depends(_auth_header)) -> list[FileInfo]:
    files = await container.list_files_controller()(token=auth)
    return [_to_info(f) for f in files]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=FileCreatedResponse,
    summary="Create a file (metadata only)",
)
async def create_file(
    payload: FileCreateRequest, auth: str = Depends(_auth_header)
) -> FileCreatedResponse:
    file = await container.create_file_controller()(
        token=auth, filename=payload.filename, description=payload.description
    )
    return FileCreatedResponse(id=file.id)


@router.post(
    "/merge",
    status_code=status.HTTP_201_CREATED,
    response_model=FileInfo,
    summary="Merge several PDFs into a new file",
    responses={
        400: {"description": "Fewer than two files, or a file has no content."},
        403: {"description": "The caller does not own one of the files."},
        404: {"description": "One of the files does not exist."},
        415: {"description": "A source file is not a PDF."},
    },
)
async def merge_files(payload: MergeRequest, auth: str = Depends(_auth_header)) -> FileInfo:
    file = await container.merge_files_controller()(token=auth, file_ids=payload.file_ids)
    return _to_info(file)


@router.get(
    "/{file_id}",
    response_model=FileInfo,
    summary="Get a file's information (and a pre-signed download URL)",
    responses={403: {"description": "Not the owner."}, 404: {"description": "Not found."}},
)
async def get_file(file_id: int, auth: str = Depends(_auth_header)) -> FileInfo:
    file = await container.get_file_controller()(token=auth, file_id=file_id)
    return _to_info(file)


@router.post(
    "/{file_id}",
    response_model=MessageResponse,
    summary="Upload the file content into the object store",
    responses={403: {"description": "Not the owner."}, 404: {"description": "Not found."}},
)
async def upload_content(
    file_id: int,
    file: UploadFile = File(..., description="Raw content (multipart/form-data)."),
    auth: str = Depends(_auth_header),
) -> MessageResponse:
    data = await file.read()
    await container.upload_content_controller()(
        token=auth,
        file_id=file_id,
        data=data,
        original_filename=file.filename or "",
        content_type=file.content_type,
    )
    return MessageResponse(message="Content uploaded successfully.")


@router.delete(
    "/{file_id}",
    response_model=MessageResponse,
    summary="Delete a file (metadata row and stored object)",
    responses={403: {"description": "Not the owner."}, 404: {"description": "Not found."}},
)
async def delete_file(file_id: int, auth: str = Depends(_auth_header)) -> MessageResponse:
    await container.delete_file_controller()(token=auth, file_id=file_id)
    return MessageResponse(message="File deleted successfully.")
