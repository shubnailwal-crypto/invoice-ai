import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from api.db import make_engine, make_session_factory
from api.models import Base, InvoiceRecord, Status
from api.schemas import Invoice
from api.service import register_upload, save_extraction
from api.storage import sha256_hex

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


class MemoryStore:
    def __init__(self):
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put_bytes(self, key, data, content_type):
        self.objects[key] = (data, content_type)

    def get_bytes(self, key):
        return self.objects[key][0]


@pytest.fixture
def session(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'svc.db'}")
    Base.metadata.create_all(engine)
    with make_session_factory(engine)() as s:
        yield s


def _sample_invoice(stem: str) -> Invoice:
    data = json.loads((SAMPLES / f"{stem}.json").read_text(encoding="utf-8"))
    return Invoice.model_validate(data["invoice"])


def test_register_upload_stores_bytes_and_queues_a_row(session):
    store = MemoryStore()
    pdf = (SAMPLES / "de-de-01.pdf").read_bytes()

    record = register_upload(session, store, pdf, "de-de-01.pdf")

    assert record.id is not None
    assert record.status == Status.QUEUED
    assert record.file_sha256 == sha256_hex(pdf)
    assert record.storage_key == f"uploads/{record.file_sha256}/de-de-01.pdf"
    stored, content_type = store.objects[record.storage_key]
    assert stored == pdf
    assert content_type == "application/pdf"
    assert session.get(InvoiceRecord, record.id) is not None


def test_same_bytes_map_to_the_same_storage_key(session):
    store = MemoryStore()
    pdf = (SAMPLES / "en-us-01.pdf").read_bytes()
    first = register_upload(session, store, pdf, "en-us-01.pdf")
    second = register_upload(session, store, pdf, "en-us-01.pdf")
    assert first.storage_key == second.storage_key
    assert first.file_sha256 == second.file_sha256


def test_save_extraction_writes_invoice_and_line_items(session):
    store = MemoryStore()
    record = register_upload(session, store, b"%PDF-1.4 fake", "de-de-01.pdf")

    saved = save_extraction(session, record, _sample_invoice("de-de-01"), needs_review=[])

    assert saved.status == Status.DONE
    assert saved.total == Decimal("1207.57")
    assert saved.currency == "EUR"
    assert saved.invoice_date == date(2026, 3, 2)
    assert [(li.position, li.description) for li in saved.line_items] == [
        (0, "Bürostuhl ergonomisch"), (1, "Druckerpapier A4 (5 Pakete)"),
    ]


def test_flagged_invoice_is_saved_as_needs_review(session):
    store = MemoryStore()
    record = register_upload(session, store, b"%PDF-1.4 fake", "x.pdf")
    saved = save_extraction(session, record, _sample_invoice("en-us-02"), needs_review=["vendor_name"])
    assert saved.status == Status.NEEDS_REVIEW
    assert saved.needs_review == ["vendor_name"]


def test_missing_invoice_is_saved_as_needs_review_without_line_items(session):
    store = MemoryStore()
    record = register_upload(session, store, b"%PDF-1.4 fake", "x.pdf")
    saved = save_extraction(session, record, None, needs_review=["total"])
    assert saved.status == Status.NEEDS_REVIEW
    assert saved.line_items == []
    assert saved.total is None
