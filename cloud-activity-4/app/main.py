"""Application entry-point.

Creates the FastAPI app, initialises Tortoise ORM, ensures the object-storage
bucket exists, wires both routers and maps domain errors to HTTP status codes.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from tortoise.contrib.fastapi import register_tortoise

from app.authentication.api.router import router as authentication_router
from app.config import settings
from app.database import TORTOISE_ORM
from app.files.api.router import router as files_router
from app.files.dependency_injection.container import container as files_container
from app.shared.exceptions import DomainError

app = FastAPI(
    title="Cloud Computing · Activity 4 · Redis cache + S3 object storage",
    description=(
        "Authentication and file-storage API built with SOLID principles and "
        "hexagonal architecture. Users and file metadata live in PostgreSQL "
        "(Tortoise ORM), session tokens in **Redis** (with TTL expiry), and file "
        "contents in **S3/MinIO** (served to clients through pre-signed URLs). "
        "Every persistence service is interchangeable via dependency injection. "
        "Session tokens travel in the `Auth` header."
    ),
    version="4.0.0",
)


@app.on_event("startup")
async def ensure_object_storage() -> None:
    """Create the bucket on boot so a fresh MinIO/S3 works out of the box."""
    storage = files_container.file_storage()
    ensure = getattr(storage, "ensure_bucket", None)
    if ensure:
        ensure()


@app.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


register_tortoise(
    app,
    config=TORTOISE_ORM,
    generate_schemas=settings.generate_schemas,
    add_exception_handlers=False,
)

app.include_router(authentication_router)
app.include_router(files_router)


@app.get("/", tags=["health"], summary="Health check")
def health() -> dict:
    return {"status": "ok"}
