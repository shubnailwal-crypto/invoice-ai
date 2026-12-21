import copy
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from api.main import app
from tests.conftest import balanced_textract_response


@pytest.fixture
def client(runtime):
    return TestClient(app)


def _upload(client, data: bytes, name: str) -> int:
    return client.post("/invoices", files={"file": (name, data, "application/pdf")}).json()["id"]


def _low_confidence_response() -> dict:
    """Balanced invoice, but the vendor name is read at 60% confidence, so it goes to review."""
    response = copy.deepcopy(balanced_textract_response())
    response["ExpenseDocuments"][0]["SummaryFields"][0]["ValueDetection"]["Confidence"] = 60.0
    return response


def test_get_invoice_returns_full_detail_with_money_as_strings(client, sample_pdf_bytes, run_worker):
    invoice_id = _upload(client, sample_pdf_bytes, "de-de-01.pdf")
    run_worker()

    body = client.get(f"/invoices/{invoice_id}").json()

    assert body["status"] == "done"
    assert body["total"] == "49.20"  # money is a string, never a float
    assert isinstance(body["total"], str)
    assert body["currency"] == "EUR"
    assert body["invoice_date"] == "2026-03-02"
    assert body["reviewed_at"] is None
    assert [item["line_total"] for item in body["line_items"]] == ["30.00", "11.00"]


def test_get_invoice_unknown_id_is_404(client):
    assert client.get("/invoices/424242").status_code == 404


def test_review_lists_only_flagged_invoices(client, runtime, sample_pdf_bytes, us_fixture_response, ocr, run_worker):
    _upload(client, sample_pdf_bytes, "clean.pdf")  # balanced, so it finishes as done
    run_worker()
    ocr.response = us_fixture_response  # changed only after the first job has run
    flagged_id = _upload(client, b"%PDF-1.4 flagged", "flagged.pdf")
    run_worker()

    queue = client.get("/review").json()

    assert [item["id"] for item in queue] == [flagged_id]
    assert queue[0]["status"] == "needs_review"
    assert "invoice_date" in queue[0]["needs_review"]


def test_review_limit_is_validated(client):
    assert client.get("/review?limit=0").status_code == 422
    assert client.get("/review?limit=201").status_code == 422


def test_approve_moves_a_flagged_invoice_to_done(client, runtime, sample_pdf_bytes, ocr, run_worker):
    ocr.response = _low_confidence_response()
    invoice_id = _upload(client, sample_pdf_bytes, "x.pdf")
    run_worker()
    assert client.get(f"/invoices/{invoice_id}/status").json()["status"] == "needs_review"

    response = client.post(f"/invoices/{invoice_id}/approve")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "done"
    assert body["reviewed_at"] is not None
    assert all(item["id"] != invoice_id for item in client.get("/review").json())


def test_approve_a_done_invoice_is_409(client, sample_pdf_bytes, run_worker):
    invoice_id = _upload(client, sample_pdf_bytes, "x.pdf")
    run_worker()
    response = client.post(f"/invoices/{invoice_id}/approve")
    assert response.status_code == 409


def test_approve_without_extracted_data_is_409(client, sample_pdf_bytes, us_fixture_response, ocr, run_worker):
    ocr.response = us_fixture_response  # the mapper cannot build an invoice here, so there is nothing to approve
    invoice_id = _upload(client, sample_pdf_bytes, "x.pdf")
    run_worker()
    response = client.post(f"/invoices/{invoice_id}/approve")
    assert response.status_code == 409
    assert "no extracted data" in response.json()["detail"]


def test_approve_unknown_id_is_404(client):
    assert client.post("/invoices/424242/approve").status_code == 404


def test_stats_counts_statuses_review_rate_and_approved_totals(client, sample_pdf_bytes, ocr, run_worker):
    _upload(client, sample_pdf_bytes, "a.pdf")  # done, auto-approved
    _upload(client, sample_pdf_bytes, "b.pdf")  # same bytes, so a cache hit, still done and auto-approved
    run_worker()
    ocr.response = _low_confidence_response()
    _upload(client, b"%PDF-1.4 flagged", "c.pdf")  # new bytes, needs_review
    run_worker()

    stats = client.get("/stats").json()

    assert stats["total_invoices"] == 3
    assert stats["by_status"] == {"done": 2, "needs_review": 1}
    assert stats["auto_approved"] == 2
    assert stats["review_rate"] == pytest.approx(1 / 3, abs=1e-4)
    assert Decimal(stats["approved_totals_by_currency"]["EUR"]) == Decimal("98.40")


def test_stats_on_an_empty_database(client):
    stats = client.get("/stats").json()
    assert stats == {
        "total_invoices": 0,
        "by_status": {},
        "auto_approved": 0,
        "review_rate": 0.0,
        "approved_totals_by_currency": {},
    }


def test_every_endpoint_is_in_the_openapi_docs(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/invoices", "/invoices/{invoice_id}", "/invoices/{invoice_id}/status",
            "/review", "/invoices/{invoice_id}/approve", "/stats"} <= set(paths)
    assert client.get("/docs").status_code == 200
