"""pypdf adapter for PDF merging.

Works on **bytes**, not paths, so it is agnostic to where the documents live
(local disk, MinIO, S3). Isolating the library behind ``PdfMergerPort`` keeps
pypdf out of the domain.
"""

import io

from pypdf import PdfWriter

from ..domain.ports import PdfMergerPort


class PypdfMergerService(PdfMergerPort):
    async def merge(self, documents: list[bytes]) -> bytes:
        writer = PdfWriter()
        for document in documents:
            writer.append(io.BytesIO(document))
        buffer = io.BytesIO()
        writer.write(buffer)
        writer.close()
        return buffer.getvalue()
