import json
from pathlib import Path

import fakeredis
import pytest
from rq import Queue, SimpleWorker

from api.db import make_engine, make_session_factory
from api.models import Base
from api.runtime import Runtime, set_runtime
from worker.cache import ExtractionCache

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "textract"


class MemoryStore:
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def put_bytes(self, key, data, content_type):
        self.objects[key] = data

    def get_bytes(self, key):
        return self.objects[key]


class CountingOcr:
    """Stands in for Textract. Counts calls and returns a fixed AnalyzeExpense-shaped response."""

    def __init__(self, response: dict):
        self.response = response
        self.calls = 0

    def __call__(self, data: bytes) -> dict:
        self.calls += 1
        return self.response


def balanced_textract_response() -> dict:
    """A response whose totals balance, so the invoice maps without gap filling."""
    def field(kind, text, conf=99.0):
        return {"Type": {"Text": kind, "Confidence": conf},
                "ValueDetection": {"Text": text, "Confidence": conf}}

    def line(desc, qty, unit, price):
        return {"LineItemExpenseFields": [field("ITEM", desc), field("QUANTITY", qty),
                                          field("UNIT_PRICE", unit), field("PRICE", price)]}

    return {"ExpenseDocuments": [{
        "SummaryFields": [field("VENDOR_NAME", "Test Vendor GmbH"), field("INVOICE_RECEIPT_ID", "T-1"),
                          field("INVOICE_RECEIPT_DATE", "02.03.2026"), field("TOTAL", "49,20 €"),
                          field("TAX", "8,20 €")],
        "LineItemGroups": [{"LineItems": [line("Widget", "3", "10,00 €", "30,00 €"),
                                          line("Gadget", "2", "5,50 €", "11,00 €")]}],
    }]}


@pytest.fixture
def fake_redis():
    return fakeredis.FakeRedis()


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def ocr():
    return CountingOcr(balanced_textract_response())


@pytest.fixture
def runtime(tmp_path, fake_redis, store, ocr):
    engine = make_engine(f"sqlite:///{tmp_path / 'app.db'}")
    Base.metadata.create_all(engine)
    rt = Runtime(
        session_factory=make_session_factory(engine),
        store=store,
        cache=ExtractionCache(fake_redis, pipeline_version="1"),
        queue=Queue("invoices", connection=fake_redis),
        ocr=ocr,
        fill_gaps=None,
    )
    set_runtime(rt)
    yield rt
    set_runtime(None)


@pytest.fixture
def run_worker(runtime, fake_redis):
    """Run every queued job in this process, then stop. Stands in for `rq worker invoices --burst`."""
    def _run():
        SimpleWorker([runtime.queue], connection=fake_redis).work(burst=True)
    return _run


@pytest.fixture
def sample_pdf_bytes():
    return (SAMPLES / "de-de-01.pdf").read_bytes()


@pytest.fixture
def us_fixture_response():
    return json.loads((FIXTURES / "en-us-01.json").read_text(encoding="utf-8"))
