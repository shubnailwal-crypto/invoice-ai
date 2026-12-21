import logging

import fakeredis
import pytest

from worker.cache import ExtractionCache
from worker.pipeline import extract


def _textract_response(total: str = "49,20 €") -> dict:
    """Saved-shape AnalyzeExpense response whose totals balance, so the invoice maps without gap filling."""
    def field(kind, text):
        return {"Type": {"Text": kind, "Confidence": 99.0},
                "ValueDetection": {"Text": text, "Confidence": 99.0}}

    def line(desc, qty, unit, price):
        return {"LineItemExpenseFields": [field("ITEM", desc), field("QUANTITY", qty),
                                          field("UNIT_PRICE", unit), field("PRICE", price)]}

    return {"ExpenseDocuments": [{
        "SummaryFields": [field("VENDOR_NAME", "Test Vendor GmbH"), field("INVOICE_RECEIPT_ID", "T-1"),
                          field("INVOICE_RECEIPT_DATE", "02.03.2026"), field("TOTAL", total),
                          field("TAX", "8,20 €")],
        "LineItemGroups": [{"LineItems": [line("Widget", "3", "10,00 €", "30,00 €"),
                                          line("Gadget", "2", "5,50 €", "11,00 €")]}],
    }]}


class CountingOcr:
    def __init__(self, response: dict):
        self.response = response
        self.calls = 0

    def __call__(self, data: bytes) -> dict:
        self.calls += 1
        return self.response


class CountingLlm:
    def __init__(self):
        self.calls = 0

    def __call__(self, data, mapping):
        self.calls += 1
        return mapping  # a real LLM would fill freight, handling and incoterms here


@pytest.fixture
def redis_client():
    return fakeredis.FakeRedis()


def test_second_upload_of_the_same_file_makes_no_ocr_or_llm_calls(redis_client):
    cache = ExtractionCache(redis_client, pipeline_version="1")
    ocr, llm = CountingOcr(_textract_response()), CountingLlm()
    pdf = b"%PDF-1.4 same bytes"

    first = extract(pdf, cache, ocr, llm)
    second = extract(pdf, cache, ocr, llm)

    assert first.source == "ocr"
    assert second.source == "cache"
    assert ocr.calls == 1  # the second upload never reaches OCR
    assert llm.calls == 1  # and never reaches the LLM either


def test_cached_result_is_identical_to_the_original(redis_client):
    cache = ExtractionCache(redis_client, pipeline_version="1")
    original = extract(b"bytes-a", cache, CountingOcr(_textract_response()))
    cached = extract(b"bytes-a", cache, CountingOcr(_textract_response()))
    assert cached.invoice == original.invoice
    assert cached.needs_review == original.needs_review
    assert cached.gaps == original.gaps


def test_any_byte_difference_is_a_cache_miss(redis_client):
    cache = ExtractionCache(redis_client, pipeline_version="1")
    ocr = CountingOcr(_textract_response())
    extract(b"%PDF-1.4 version one", cache, ocr)
    extract(b"%PDF-1.4 version two", cache, ocr)
    assert ocr.calls == 2  # keyed by bytes, not by meaning


def test_bumping_the_pipeline_version_invalidates_old_results(redis_client):
    ocr = CountingOcr(_textract_response())
    pdf = b"%PDF-1.4 same bytes"
    extract(pdf, ExtractionCache(redis_client, pipeline_version="1"), ocr)
    outcome = extract(pdf, ExtractionCache(redis_client, pipeline_version="2"), ocr)
    assert outcome.source == "ocr"
    assert ocr.calls == 2


def test_key_is_sha256_plus_pipeline_version(redis_client):
    cache = ExtractionCache(redis_client, pipeline_version="7")
    key = cache.key("abc123")
    assert key == "extraction:v7:abc123"
    assert ExtractionCache(redis_client, pipeline_version="8").key("abc123") != key


def test_hits_and_misses_are_logged(redis_client, caplog):
    cache = ExtractionCache(redis_client, pipeline_version="1")
    ocr = CountingOcr(_textract_response())
    with caplog.at_level(logging.INFO, logger="invoice_ai.cache"):
        extract(b"log me", cache, ocr)
        extract(b"log me", cache, ocr)
    messages = [r.getMessage() for r in caplog.records]
    assert any(m.startswith("cache miss") for m in messages)
    assert any(m.startswith("cache hit") for m in messages)

