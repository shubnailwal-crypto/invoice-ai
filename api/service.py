"""Upload and save flow: hash the bytes, store the file, record the invoice and its line items."""

from __future__ import annotations

import mimetypes

from sqlalchemy.orm import Session

from api.config import PIPELINE_VERSION
from api.models import InvoiceRecord, LineItemRecord, Status
from api.schemas import Invoice
from api.storage import ObjectStore, sha256_hex, upload_key


def register_upload(
    session: Session,
    store: ObjectStore,
    data: bytes,
    filename: str,
    pipeline_version: str = PIPELINE_VERSION,
) -> InvoiceRecord:
    """Store the original bytes under their hash, then create a queued invoice row."""
    sha = sha256_hex(data)
    key = upload_key(sha, filename)
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    store.put_bytes(key, data, content_type)

    record = InvoiceRecord(
        file_sha256=sha,
        original_filename=filename,
        storage_key=key,
        status=Status.QUEUED,
        pipeline_version=pipeline_version,
    )
    session.add(record)
    session.commit()
    return record


def save_extraction(
    session: Session,
    record: InvoiceRecord,
    invoice: Invoice | None,
    needs_review: list[str],
) -> InvoiceRecord:
    """Write extracted fields and line items. Status is done, or needs_review if anything is flagged."""
    if invoice is not None:
        record.vendor_name = invoice.vendor_name
        record.vendor_tax_id = invoice.vendor_tax_id
        record.invoice_number = invoice.invoice_number
        record.invoice_date = invoice.invoice_date
        record.currency = invoice.currency
        record.tax = invoice.tax
        record.freight = invoice.freight
        record.handling = invoice.handling
        record.total = invoice.total
        record.incoterms = invoice.incoterms
        record.line_items = [
            LineItemRecord(
                position=i,
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.line_total,
            )
            for i, item in enumerate(invoice.line_items)
        ]
    record.needs_review = list(needs_review)
    record.status = Status.NEEDS_REVIEW if needs_review or invoice is None else Status.DONE
    session.commit()
    return record
