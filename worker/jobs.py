"""Background job: process one uploaded invoice. Runs in the RQ worker, not in the request.

Status flow: queued (set at upload) -> processing -> done or needs_review.
"""

from __future__ import annotations

import logging
from typing import Any

from api.models import InvoiceRecord, Status
from api.runtime import get_runtime
from api.service import save_extraction
from worker.pipeline import extract

logger = logging.getLogger("invoice_ai.jobs")


def process_invoice(invoice_id: int) -> str:
    """Run extraction for one invoice and return its final status."""
    runtime = get_runtime()
    with runtime.session_factory() as session:
        record = session.get(InvoiceRecord, invoice_id)
        if record is None:
            raise LookupError(f"invoice {invoice_id} does not exist")
        record.status = Status.PROCESSING
        session.commit()

        data = runtime.store.get_bytes(record.storage_key)
        outcome = extract(data, runtime.cache, runtime.ocr, runtime.fill_gaps)
        save_extraction(session, record, outcome.invoice, outcome.needs_review)
        logger.info("invoice %s finished with status %s (source=%s)", invoice_id, record.status, outcome.source)
        return record.status


def enqueue_processing(queue: Any, invoice_id: int) -> Any:
    """Put the job on the queue and return straight away. Nothing runs in this call."""
    return queue.enqueue(process_invoice, invoice_id)
