"""Object storage through the S3 API. MinIO locally, S3 in AWS: same code, different endpoint."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Protocol


class ObjectStore(Protocol):
    def put_bytes(self, key: str, data: bytes, content_type: str) -> None: ...

    def get_bytes(self, key: str) -> bytes: ...


class S3ObjectStore:
    """Thin wrapper over a boto3 S3 client. Pass a client in tests; otherwise one is created from settings."""

    def __init__(self, bucket: str, client: Any = None, endpoint_url: str | None = None,
                 region_name: str | None = None) -> None:
        self._bucket = bucket
        if client is None:
            import boto3
            from botocore.config import Config

            # MinIO needs path-style addressing (http://localhost:9000/bucket/key).
            config = Config(s3={"addressing_style": "path"}) if endpoint_url else None
            client = boto3.client("s3", endpoint_url=endpoint_url, region_name=region_name, config=config)
        self._client = client

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self._client.put_object(Bucket=self._bucket, Key=key, Body=data, ContentType=content_type)

    def get_bytes(self, key: str) -> bytes:
        return self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sanitize_filename(name: str) -> str:
    base = Path(name.replace("\\", "/")).name  # drop any directory part
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return safe[:200] or "upload"


def upload_key(sha256: str, filename: str) -> str:
    return f"uploads/{sha256}/{sanitize_filename(filename)}"
