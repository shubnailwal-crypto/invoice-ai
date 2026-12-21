"""Wiring for the API and the RQ worker: database, object store, cache, queue, OCR and gap filling.

The API and the worker both call get_runtime(). Tests replace it with set_runtime(),
which lets them use fakes in place of MinIO, Redis, Textract and Ollama.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from api import config
from api.db import make_engine, make_session_factory
from api.storage import ObjectStore, S3ObjectStore
from worker.cache import ExtractionCache
from worker.pipeline import FillGapsFn, OcrFn


def _ocr_not_wired(data: bytes) -> dict:
    raise RuntimeError("Textract is not wired yet (Step 6). Set a runtime with a real OCR function.")


@dataclass
class Runtime:
    session_factory: sessionmaker[Session]
    store: ObjectStore
    cache: ExtractionCache
    queue: Any  # rq.Queue; typed loosely so tests can pass a fake
    ocr: OcrFn
    fill_gaps: FillGapsFn | None = None


_runtime: Runtime | None = None


def set_runtime(runtime: Runtime | None) -> None:
    global _runtime
    _runtime = runtime


def get_runtime() -> Runtime:
    global _runtime
    if _runtime is None:
        _runtime = build_runtime_from_env()
    return _runtime


def build_runtime_from_env() -> Runtime:
    from redis import Redis
    from rq import Queue

    redis_conn = Redis.from_url(config.redis_url())
    engine = make_engine(config.database_url())
    store = S3ObjectStore(
        config.s3_bucket(),
        endpoint_url=config.s3_endpoint_url(),
        region_name=config.aws_region(),
    )
    return Runtime(
        session_factory=make_session_factory(engine),
        store=store,
        cache=ExtractionCache(redis_conn, config.PIPELINE_VERSION),
        queue=Queue("invoices", connection=redis_conn),
        ocr=_ocr_not_wired,
        fill_gaps=None,
    )
