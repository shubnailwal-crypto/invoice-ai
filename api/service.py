"""Upload and save flow: hash the bytes, store the file, record the invoice and its line items."""

from __future__ import annotations

import mimetypes
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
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


class InvalidState(Exception):
    """Raised when an action does not apply to the invoice's current status."""


def approve_invoice(session: Session, record: InvoiceRecord, now: datetime | None = None) -> InvoiceRecord:
    """A person accepts a flagged invoice. Only needs_review invoices with extracted data can be approved."""
    if record.status != Status.NEEDS_REVIEW:
        raise InvalidState(f"invoice is {record.status}; only needs_review invoices can be approved")
    if record.total is None:
        raise InvalidState("invoice has no extracted data to approve")
    record.status = Status.DONE
    record.reviewed_at = now or datetime.now(UTC)
    session.commit()
    return record


def review_queue(session: Session, limit: int) -> list[InvoiceRecord]:
    stmt = (
        select(InvoiceRecord)
        .where(InvoiceRecord.status == Status.NEEDS_REVIEW)
        .order_by(InvoiceRecord.id)
        .limit(limit)
    )
    return list(session.scalars(stmt))


def compute_stats(session: Session) -> dict:
    """Counts by status, auto-approval, and approved totals per currency.

    auto_approved = done with no human review. approved_totals_by_currency sums
    the totals of done invoices, one currency at a time.
    """
    total = session.scalar(select(func.count(InvoiceRecord.id))) or 0
    by_status = {
        status: count
        for status, count in session.execute(
            select(InvoiceRecord.status, func.count(InvoiceRecord.id)).group_by(InvoiceRecord.status)
        ).all()
    }
    auto_approved = session.scalar(
        select(func.count(InvoiceRecord.id)).where(
            InvoiceRecord.status == Status.DONE, InvoiceRecord.reviewed_at.is_(None)
        )
    ) or 0
    totals = session.execute(
        select(InvoiceRecord.currency, func.sum(InvoiceRecord.total))
        .where(InvoiceRecord.status == Status.DONE, InvoiceRecord.total.is_not(None))
        .group_by(InvoiceRecord.currency)
    ).all()
    review_count = by_status.get(Status.NEEDS_REVIEW, 0)
    return {
        "total_invoices": total,
        "by_status": by_status,
        "auto_approved": auto_approved,
        "review_rate": round(review_count / total, 4) if total else 0.0,
        "approved_totals_by_currency": {cur: Decimal(str(s)) for cur, s in totals if cur is not None},
    }
