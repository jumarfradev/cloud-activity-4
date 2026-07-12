"""S3 / MinIO adapter for object storage.

Implements ``FileStoragePort`` with boto3. It works unchanged against MinIO
(local, S3-compatible) and against real AWS S3: the only difference is the
endpoint URL, which comes from configuration.

Two implementation notes:

* **boto3 is synchronous.** Calling it directly inside an ``async def`` would
  block the event loop and stall every other request. Every call is therefore
  dispatched to a worker thread with ``asyncio.to_thread``.
* **Pre-signed URLs.** ``download_url`` returns a time-limited URL that lets the
  client fetch the object straight from the object store. The bytes never
  travel through our API, which is precisely the scalability win the activity
  points out.
"""

import asyncio
import os
import uuid

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from ..domain.ports import FileStoragePort


class S3FileStorageService(FileStoragePort):
    def __init__(
        self,
        bucket: str,
        endpoint_url: str | None = None,
        public_endpoint_url: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        region: str = "us-east-1",
    ) -> None:
        self._bucket = bucket
        # Signature v4 + path-style addressing keeps MinIO happy.
        self._cfg = dict(
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        self._endpoint = endpoint_url
        self._client = boto3.client("s3", endpoint_url=endpoint_url, **self._cfg)

        # A separate client bound to the *browser-reachable* endpoint. Inside
        # Docker the API reaches MinIO at http://minio:9000, but a pre-signed URL
        # built with that host would be useless to the user's browser, which must
        # use http://localhost:9000. Signing with the public endpoint fixes it.
        self._public_client = (
            boto3.client("s3", endpoint_url=public_endpoint_url, **self._cfg)
            if public_endpoint_url
            else self._client
        )

    # -- lifecycle ---------------------------------------------------------
    def ensure_bucket(self) -> None:
        """Create the bucket if it is not there yet (idempotent)."""
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except ClientError:
            try:
                self._client.create_bucket(Bucket=self._bucket)
            except ClientError:
                pass  # raced with another worker; fine either way

    # -- FileStoragePort ---------------------------------------------------
    async def save(self, data: bytes, original_filename: str, content_type: str | None) -> str:
        extension = os.path.splitext(original_filename or "")[1]
        key = f"{uuid.uuid4()}{extension}"
        extra = {"ContentType": content_type} if content_type else {}
        await asyncio.to_thread(
            self._client.put_object, Bucket=self._bucket, Key=key, Body=data, **extra
        )
        return key

    async def read(self, key: str) -> bytes:
        obj = await asyncio.to_thread(self._client.get_object, Bucket=self._bucket, Key=key)
        return obj["Body"].read()

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._client.delete_object, Bucket=self._bucket, Key=key)

    async def size(self, key: str) -> int | None:
        try:
            head = await asyncio.to_thread(self._client.head_object, Bucket=self._bucket, Key=key)
        except ClientError:
            return None
        return head["ContentLength"]

    async def download_url(self, key: str, expires_in: int = 3600) -> str | None:
        return await asyncio.to_thread(
            self._public_client.generate_presigned_url,
            "get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=expires_in,
        )
