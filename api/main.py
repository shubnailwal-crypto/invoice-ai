"""FastAPI app. Run locally with: uvicorn api.main:app --reload"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, UploadFile
from sqlalchemy.orm import Session

from api.models import InvoiceRecord
from api.runtime import get_runtime
from api.service import register_upload
from worker.jobs import enqueue_processing

app = FastAPI(title="Invoice AI")


def get_db() -> Iterator[Session]:
    with get_runtime().session_factory() as session:
        yield session


@app.post("/invoices", status_code=202)
def upload_invoice(file: UploadFile, session: Annotated[Session, Depends(get_db)]) -> dict:
    """Store the file and queue processing. Returns right away with status queued."""
    runtime = get_runtime()
    data = file.file.read()
    record = register_upload(session, runtime.store, data, file.filename or "upload")
    enqueue_processing(runtime.queue, record.id)
    return {"id": record.id, "status": record.status}


@app.get("/invoices/{invoice_id}/status")
def invoice_status(invoice_id: int, session: Annotated[Session, Depends(get_db)]) -> dict:
    record = session.get(InvoiceRecord, invoice_id)
    if record is None:
        raise HTTPException(status_code=404, detail="invoice not found")
    return {"id": record.id, "status": record.status}
