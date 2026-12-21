"""Redis cache for extraction results.

Key = SHA-256 of the file bytes + pipeline version (CLAUDE.md rule 4).
Never key by meaning: identical bytes hit, any byte difference misses, and
bumping PIPELINE_VERSION invalidates every older entry.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Protocol

logger = logging.getLogger("invoice_ai.cache")


class KeyValueClient(Protocol):
    def get(self, key: str) -> bytes | str | None: ...

    def set(self, key: str, value: str) -> Any: ...


class ExtractionCache:
    def __init__(self, client: KeyValueClient, pipeline_version: str) -> None:
        self._client = client
        self._version = pipeline_version

    @property
    def pipeline_version(self) -> str:
        return self._version

    def key(self, file_sha256: str) -> str:
        return f"extraction:v{self._version}:{file_sha256}"

    def get(self, file_sha256: str) -> dict | None:
        raw = self._client.get(self.key(file_sha256))
        if raw is None:
            logger.info("cache miss sha256=%s pipeline_version=%s", file_sha256, self._version)
            return None
        logger.info("cache hit sha256=%s pipeline_version=%s", file_sha256, self._version)
        return json.loads(raw)

    def set(self, file_sha256: str, value: dict) -> None:
        self._client.set(self.key(file_sha256), json.dumps(value))
