import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from api.schemas import Invoice, passes_math

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def _base_invoice(**overrides) -> dict:
    data = {
        "vendor_name": "Test Vendor GmbH",
        "vendor_tax_id": "DE 123 456 789",
        "invoice_number": "T-1",
        "invoice_date": "2026-03-02",
        "currency": "EUR",
        "line_items": [
            {"description": "Widget", "quantity": "3", "unit_price": "10.00", "line_total": "30.00"},
            {"description": "Gadget", "quantity": "2", "unit_price": "5.50", "line_total": "11.00"},
        ],
        "tax": "8.20",
        "freight": "5.00",
        "handling": "1.80",
        "incoterms": None,
        "total": "56.00",  # 30.00 + 11.00 + 8.20 + 5.00 + 1.80
    }
    data.update(overrides)
    return data


def test_valid_invoice_passes_math():
    invoice = Invoice.model_validate(_base_invoice())
    assert passes_math(invoice) is True


def test_money_is_decimal_not_float():
    invoice = Invoice.model_validate(_base_invoice())
    assert isinstance(invoice.total, Decimal)
    assert isinstance(invoice.line_items[0].line_total, Decimal)


def test_total_off_by_more_than_a_cent_fails_math():
    invoice = Invoice.model_validate(_base_invoice(total="56.02"))
    assert passes_math(invoice) is False


def test_total_off_by_exactly_a_cent_passes_math():
    low = Invoice.model_validate(_base_invoice(total="55.99"))
    high = Invoice.model_validate(_base_invoice(total="56.01"))
    assert passes_math(low) is True
    assert passes_math(high) is True


def test_decimal_arithmetic_avoids_float_drift():
    # 0.1 + 0.2 is not exactly 0.3 in float. Decimal gets it right.
    invoice = Invoice.model_validate(_base_invoice(
        line_items=[
            {"description": "a", "quantity": "1", "unit_price": "0.10", "line_total": "0.10"},
            {"description": "b", "quantity": "1", "unit_price": "0.20", "line_total": "0.20"},
        ],
        tax="0", freight="0", handling="0", total="0.30",
    ))
    assert passes_math(invoice) is True


def test_float_money_is_rejected():
    with pytest.raises(ValidationError, match="never a float"):
        Invoice.model_validate(_base_invoice(total=56.0))


def test_unknown_currency_is_rejected():
    with pytest.raises(ValidationError, match="ISO 4217"):
        Invoice.model_validate(_base_invoice(currency="EURO"))


def test_lowercase_currency_is_rejected():
    with pytest.raises(ValidationError, match="ISO 4217"):
        Invoice.model_validate(_base_invoice(currency="eur"))


def test_invoice_needs_at_least_one_line_item():
    with pytest.raises(ValidationError):
        Invoice.model_validate(_base_invoice(line_items=[]))


def test_extra_fields_are_rejected():
    with pytest.raises(ValidationError):
        Invoice.model_validate(_base_invoice(made_up_field="x"))


def test_optional_money_fields_default_to_zero():
    data = _base_invoice(total="41.00")
    del data["tax"], data["freight"], data["handling"]
    invoice = Invoice.model_validate(data)
    assert invoice.tax == Decimal(0)
    assert passes_math(invoice) is True


@pytest.mark.parametrize("pdf", sorted(SAMPLES.glob("*.pdf")), ids=lambda p: p.stem)
def test_every_sample_expected_answer_is_valid_and_passes_math(pdf):
    expected = json.loads(pdf.with_suffix(".json").read_text(encoding="utf-8"))
    invoice = Invoice.model_validate(expected["invoice"])
    assert passes_math(invoice) is True
