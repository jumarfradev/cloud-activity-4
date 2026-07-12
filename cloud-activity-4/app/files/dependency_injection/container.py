"""Dependency-injection container for the files app.

Composition root. The object store is chosen from configuration, so the S3/MinIO
adapter and the local-disk adapter are fully interchangeable (STORAGE_BACKEND=
s3|local) without touching the domain.
"""

from dependency_injector import containers, providers

from app.config import settings

from ..domain.controllers import (
    CreateFileController,
    DeleteFileController,
    GetFileController,
    ListFilesController,
    MergeFilesController,
    UploadFileContentController,
)
from ..persistence.auth_http import HttpAuthenticationService
from ..persistence.file_postgres import FilePostgresPersistenceService
from ..persistence.file_storage_local import LocalFileStorageService
from ..persistence.file_storage_s3 import S3FileStorageService
from ..persistence.pdf_merger import PypdfMergerService


class FilesContainer(containers.DeclarativeContainer):
    file_persistence = providers.Singleton(FilePostgresPersistenceService)
    authentication = providers.Singleton(HttpAuthenticationService, base_url=settings.auth_base_url)
    pdf_merger = providers.Singleton(PypdfMergerService)

    # S3/MinIO by default; local disk remains available as a drop-in fallback.
    file_storage = providers.Singleton(
        providers.Selector(
            lambda: settings.storage_backend,
            s3=providers.Singleton(
                S3FileStorageService,
                bucket=settings.s3_bucket,
                endpoint_url=settings.s3_endpoint_url,
                public_endpoint_url=settings.s3_public_endpoint_url,
                access_key=settings.s3_access_key,
                secret_key=settings.s3_secret_key,
                region=settings.s3_region,
            ),
            local=providers.Singleton(LocalFileStorageService, storage_dir=settings.storage_dir),
        )
    )

    _ttl = settings.presigned_url_ttl_seconds

    list_files_controller = providers.Singleton(
        ListFilesController,
        authentication=authentication,
        file_persistence=file_persistence,
        file_storage=file_storage,
        url_ttl=_ttl,
    )
    create_file_controller = providers.Singleton(
        CreateFileController, authentication=authentication, file_persistence=file_persistence
    )
    get_file_controller = providers.Singleton(
        GetFileController,
        authentication=authentication,
        file_persistence=file_persistence,
        file_storage=file_storage,
        url_ttl=_ttl,
    )
    upload_content_controller = providers.Singleton(
        UploadFileContentController,
        authentication=authentication,
        file_persistence=file_persistence,
        file_storage=file_storage,
    )
    delete_file_controller = providers.Singleton(
        DeleteFileController,
        authentication=authentication,
        file_persistence=file_persistence,
        file_storage=file_storage,
    )
    merge_files_controller = providers.Singleton(
        MergeFilesController,
        authentication=authentication,
        file_persistence=file_persistence,
        file_storage=file_storage,
        pdf_merger=pdf_merger,
        url_ttl=_ttl,
    )


container = FilesContainer()
