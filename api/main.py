"""FastAPI app. Run locally with: uvicorn api.main:app --reload

Endpoints:
  POST /invoices                 upload a file; processing is queued and this returns at once
  GET  /invoices/{id}            full extracted invoice with line items
  GET  /invoices/{id}/status     queued | processing | done | needs_review
  GET  /review                   invoices waiting for a person
  POST /invoices/{id}/approve    a person accepts a flagged invoice
  GET  /stats                    counts, review rate and approved totals

Authentication (Cognito, Step 14) is not in place yet, so these endpoints are open.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from api.models import InvoiceRecord
from api.responses import ApproveOut, InvoiceOut, ReviewItemOut, StatsOut
from api.runtime import get_runtime
from api.service import (
    InvalidState,
    approve_invoice,
    compute_stats,
    register_upload,
    review_queue,
)
from worker.jobs import enqueue_processing

app = FastAPI(title="Invoice AI")


def get_db() -> Iterator[Session]:
    with get_runtime().session_factory() as session:
        yield session


DbSession = Annotated[Session, Depends(get_db)]


def _get_or_404(session: Session, invoice_id: int) -> InvoiceRecord:
    record = session.get(InvoiceRecord, invoice_id)
    if record is None:
        raise HTTPException(status_code=404, detail="invoice not found")
    return record


@app.post("/invoices", status_code=202)
def upload_invoice(file: UploadFile, session: DbSession) -> dict:
    """Store the file and queue processing. Returns right away with status queued."""
    runtime = get_runtime()
    data = file.file.read()
    record = register_upload(session, runtime.store, data, file.filename or "upload")
    enqueue_processing(runtime.queue, record.id)
    return {"id": record.id, "status": record.status}


@app.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: int, session: DbSession) -> InvoiceRecord:
    return _get_or_404(session, invoice_id)


@app.get("/invoices/{invoice_id}/status")
def invoice_status(invoice_id: int, session: DbSession) -> dict:
    record = _get_or_404(session, invoice_id)
    return {"id": record.id, "status": record.status}


@app.get("/review", response_model=list[ReviewItemOut])
def list_review(session: DbSession, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[InvoiceRecord]:
    return review_queue(session, limit)


@app.post("/invoices/{invoice_id}/approve", response_model=ApproveOut)
def approve(invoice_id: int, session: DbSession) -> InvoiceRecord:
    record = _get_or_404(session, invoice_id)
    try:
        return approve_invoice(session, record)
    except InvalidState as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/stats", response_model=StatsOut)
def stats(session: DbSession) -> dict:
    return compute_stats(session)
