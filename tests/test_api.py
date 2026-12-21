import time

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.models import InvoiceRecord


@pytest.fixture
def client(runtime):
    return TestClient(app)


def _upload(client, data: bytes, name: str):
    return client.post("/invoices", files={"file": (name, data, "application/pdf")})


def test_upload_returns_202_queued_and_well_under_a_second(client, sample_pdf_bytes):
    started = time.perf_counter()
    response = _upload(client, sample_pdf_bytes, "de-de-01.pdf")
    elapsed = time.perf_counter() - started

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued"
    assert isinstance(body["id"], int)
    assert elapsed < 1.0


def test_upload_stores_the_file_under_its_hash(client, runtime, sample_pdf_bytes):
    body = _upload(client, sample_pdf_bytes, "de-de-01.pdf").json()
    with runtime.session_factory() as session:
        record = session.get(InvoiceRecord, body["id"])
    assert runtime.store.get_bytes(record.storage_key) == sample_pdf_bytes


def test_status_goes_from_queued_to_done_after_the_worker_runs(client, sample_pdf_bytes, run_worker):
    invoice_id = _upload(client, sample_pdf_bytes, "de-de-01.pdf").json()["id"]
    assert client.get(f"/invoices/{invoice_id}/status").json() == {"id": invoice_id, "status": "queued"}

    run_worker()

    assert client.get(f"/invoices/{invoice_id}/status").json() == {"id": invoice_id, "status": "done"}


def test_status_reports_needs_review(client, runtime, sample_pdf_bytes, us_fixture_response, ocr, run_worker):
    ocr.response = us_fixture_response
    invoice_id = _upload(client, sample_pdf_bytes, "x.pdf").json()["id"]

    run_worker()

    assert client.get(f"/invoices/{invoice_id}/status").json()["status"] == "needs_review"


def test_status_for_unknown_invoice_is_404(client):
    response = client.get("/invoices/424242/status")
    assert response.status_code == 404


def test_openapi_docs_are_served(client):
    assert client.get("/docs").status_code == 200
    assert "/invoices" in client.get("/openapi.json").json()["paths"]
