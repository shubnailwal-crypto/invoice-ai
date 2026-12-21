"""Extraction flow: cache check, then OCR, then mapping, then optional gap filling, then cache write.

OCR and gap filling are passed in as functions. The real Textract client (Step 6)
and the Ollama client (Step 8) plug in here. Tests use fakes that count calls.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from api.schemas import Invoice
from api.storage import sha256_hex
from worker.cache import ExtractionCache
from worker.textract_map import MappingResult, map_expense_response

OcrFn = Callable[[bytes], dict]
FillGapsFn = Callable[[bytes, MappingResult], MappingResult]


@dataclass(frozen=True)
class Outcome:
    invoice: Invoice | None
    needs_review: list[str]
    gaps: list[str]
    source: str  # "cache" or "ocr"


def _encode(outcome: Outcome) -> dict:
    return {
        "invoice": outcome.invoice.model_dump(mode="json") if outcome.invoice else None,
        "needs_review": outcome.needs_review,
        "gaps": outcome.gaps,
    }


def _decode(data: dict, source: str) -> Outcome:
    invoice = Invoice.model_validate(data["invoice"]) if data["invoice"] else None
    return Outcome(invoice=invoice, needs_review=list(data["needs_review"]),
                   gaps=list(data["gaps"]), source=source)


def extract(
    data: bytes,
    cache: ExtractionCache,
    ocr: OcrFn,
    fill_gaps: FillGapsFn | None = None,
) -> Outcome:
    file_sha256 = sha256_hex(data)
    cached = cache.get(file_sha256)  # checked before any OCR or LLM call
    if cached is not None:
        return _decode(cached, source="cache")

    mapping = map_expense_response(ocr(data))
    if fill_gaps is not None and mapping.gaps:
        mapping = fill_gaps(data, mapping)

    outcome = Outcome(invoice=mapping.invoice, needs_review=mapping.needs_review,
                      gaps=mapping.gaps, source="ocr")
    cache.set(file_sha256, _encode(outcome))
    return outcome
