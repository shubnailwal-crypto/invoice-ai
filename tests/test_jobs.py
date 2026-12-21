import pytest

from api.models import InvoiceRecord, Status
from api.service import register_upload
from worker.jobs import enqueue_processing, process_invoice


def _upload(runtime, store, data: bytes, name: str) -> int:
    with runtime.session_factory() as session:
        return register_upload(session, store, data, name).id


def test_enqueue_returns_without_running_the_job(runtime, ocr, store, sample_pdf_bytes):
    invoice_id = _upload(runtime, store, sample_pdf_bytes, "de-de-01.pdf")

    enqueue_processing(runtime.queue, invoice_id)

    assert ocr.calls == 0  # nothing has run yet
    assert runtime.queue.count == 1
    with runtime.session_factory() as session:
        assert session.get(InvoiceRecord, invoice_id).status == Status.QUEUED


def test_worker_takes_an_upload_from_queued_to_done(runtime, store, sample_pdf_bytes, run_worker):
    invoice_id = _upload(runtime, store, sample_pdf_bytes, "de-de-01.pdf")
    enqueue_processing(runtime.queue, invoice_id)

    run_worker()

    with runtime.session_factory() as session:
        done = session.get(InvoiceRecord, invoice_id)
        assert done.status == Status.DONE
        assert done.total is not None
        assert len(done.line_items) == 2  # the balanced fake response has two lines


def test_flagged_invoice_ends_as_needs_review(runtime, store, sample_pdf_bytes, us_fixture_response, ocr,
                                              run_worker):
    ocr.response = us_fixture_response  # ambiguous date and currency, so it needs review
    invoice_id = _upload(runtime, store, sample_pdf_bytes, "x.pdf")
    enqueue_processing(runtime.queue, invoice_id)

    run_worker()

    with runtime.session_factory() as session:
        record = session.get(InvoiceRecord, invoice_id)
        assert record.status == Status.NEEDS_REVIEW
        assert "invoice_date" in record.needs_review


def test_process_invoice_for_unknown_id_raises(runtime):
    with pytest.raises(LookupError):
        process_invoice(999)


def test_second_job_for_the_same_bytes_uses_the_cache(runtime, store, sample_pdf_bytes, ocr, run_worker):
    first = _upload(runtime, store, sample_pdf_bytes, "de-de-01.pdf")
    second = _upload(runtime, store, sample_pdf_bytes, "de-de-01.pdf")
    enqueue_processing(runtime.queue, first)
    enqueue_processing(runtime.queue, second)

    run_worker()

    assert ocr.calls == 1  # the second job is served from the cache and never reaches OCR
    with runtime.session_factory() as session:
        assert session.get(InvoiceRecord, second).status == Status.DONE
