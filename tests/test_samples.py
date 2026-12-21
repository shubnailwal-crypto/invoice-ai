import json
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent.parent / "samples"

REQUIRED_INVOICE_FIELDS = {
    "vendor_name", "vendor_tax_id", "invoice_number", "invoice_date", "currency",
    "line_items", "tax", "freight", "handling", "incoterms", "total",
}


def _pdfs():
    return sorted(SAMPLES.glob("*.pdf"))


def test_at_least_20_samples_across_6_languages():
    pdfs = _pdfs()
    assert len(pdfs) >= 20
    languages = {json.loads(p.with_suffix(".json").read_text(encoding="utf-8"))["language"]
                 for p in pdfs}
    assert len(languages) >= 6


def test_every_sample_has_an_expected_json_next_to_it():
    for pdf in _pdfs():
        expected = pdf.with_suffix(".json")
        assert expected.exists(), f"missing expected answer for {pdf.name}"


def test_expected_json_has_schema_fields_and_decimal_money():
    from decimal import Decimal

    for pdf in _pdfs():
        data = json.loads(pdf.with_suffix(".json").read_text(encoding="utf-8"))
        assert data["file"] == pdf.name
        assert data["synthetic"] is True
        invoice = data["invoice"]
        assert REQUIRED_INVOICE_FIELDS <= set(invoice), pdf.name
        for key in ("tax", "freight", "handling", "total"):
            Decimal(invoice[key])  # raises if not a valid decimal string
        for item in invoice["line_items"]:
            for key in ("quantity", "unit_price", "line_total"):
                Decimal(item[key])
