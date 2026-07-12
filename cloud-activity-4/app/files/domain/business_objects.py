"""Business object for the files domain."""

from dataclasses import dataclass


@dataclass
class FileBO:
    id: int
    filename: str
    description: str | None
    owner_id: int
    content_key: str | None = None
    content_type: str | None = None

    # View-only fields, filled in by the controllers from the storage port.
    size_bytes: int | None = None
    download_url: str | None = None

    @property
    def has_content(self) -> bool:
        return self.content_key is not None
