import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from api.schemas import passes_math
from worker.textract_map import (
    detect_currency,
    map_expense_response,
    parse_date,
    parse_money,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "textract"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def _field(kind: str, text: str, conf: float = 99.0) -> dict:
    return {"Type": {"Text": kind, "Confidence": conf},
            "ValueDetection": {"Text": text, "Confidence": conf}}


def _line(desc: str, qty: str, unit: str, price: str, conf: float = 99.0) -> dict:
    return {"LineItemExpenseFields": [
        _field("ITEM", desc, conf), _field("QUANTITY", qty, conf),
        _field("UNIT_PRICE", unit, conf), _field("PRICE", price, conf),
    ]}


def _response(summary: list[dict], lines: list[dict]) -> dict:
    return {"ExpenseDocuments": [{
        "SummaryFields": summary,
        "LineItemGroups": [{"LineItemGroupIndex": 1, "LineItems": lines}],
    }]}


def _balanced_response(**overrides) -> dict:
    """A response whose totals balance (total = lines + tax), so no freight gap."""
    summary = {
        "VENDOR_NAME": "Test Vendor GmbH",
        "INVOICE_RECEIPT_ID": "T-1",
        "INVOICE_RECEIPT_DATE": "02.03.2026",
        "TOTAL": "49,20 €",
        "TAX": "8,20 €",
    }
    summary.update(overrides)
    return _response(
        [_field(k, v, 99.0) for k, v in summary.items()],
        [_line("Widget", "3", "10,00 €", "30,00 €"), _line("Gadget", "2", "5,50 €", "11,00 €")],
    )


# ---------- fixtures (saved Textract-shaped responses, no live calls) -----

def test_us_fixture_flags_ambiguous_date_unknown_currency_and_low_confidence_unit_price():
    result = map_expense_response(_load("en-us-01"))
    assert result.invoice is None
    assert "invoice_date" in result.needs_review  # 02/03/2026 could be Feb 3 or Mar 2
    assert "currency" in result.needs_review  # "$" alone does not identify USD vs AUD
    assert "line_items[1].unit_price" in result.needs_review  # confidence 76 < 80
    assert result.values["total"] == Decimal("311.89")
    assert result.confidences["total"] == pytest.approx(0.99)


def test_us_fixture_lists_freight_and_handling_as_gaps_for_the_llm_step():
    result = map_expense_response(_load("en-us-01"))
    # 311.89 - 235.00 lines - 19.39 tax = 57.50 unexplained, so freight/handling cannot be split
    assert "freight" in result.gaps
    assert "handling" in result.gaps
    assert "incoterms" in result.gaps


def test_eu_fixture_maps_dot_dates_and_comma_decimals():
    result = map_expense_response(_load("de-de-01"))
    assert result.values["invoice_date"] == date(2026, 3, 2)
    assert result.values["total"] == Decimal("1207.57")
    assert result.values["tax"] == Decimal("187.07")
    assert result.values["currency"] == "EUR"
    assert result.needs_review == []  # every confidence is at or above 0.8
    assert result.invoice is None  # 1207.57 - 984.60 - 187.07 = 35.90 freight/handling, unresolved
    assert "freight" in result.gaps and "handling" in result.gaps


# ---------- mapping behaviour ---------------------------------------------

def test_balanced_invoice_maps_fully_to_schema():
    result = map_expense_response(_balanced_response())
    assert result.invoice is not None
    assert result.invoice.total == Decimal("49.20")
    assert result.invoice.freight == Decimal(0)
    assert result.invoice.handling == Decimal(0)
    assert result.invoice.currency == "EUR"
    assert result.invoice.invoice_date == date(2026, 3, 2)
    assert passes_math(result.invoice) is True
    assert result.needs_review == []
    assert result.gaps == ["incoterms"]


def test_low_confidence_field_goes_to_review_but_is_still_mapped():
    response = _balanced_response()
    response["ExpenseDocuments"][0]["SummaryFields"][0]["ValueDetection"]["Confidence"] = 60.0
    result = map_expense_response(response)
    assert result.needs_review == ["vendor_name"]
    assert result.invoice is not None  # review is a routing decision, not a discard


def test_missing_total_blocks_the_invoice():
    response = _balanced_response()
    response["ExpenseDocuments"][0]["SummaryFields"] = [
        f for f in response["ExpenseDocuments"][0]["SummaryFields"] if f["Type"]["Text"] != "TOTAL"
    ]
    result = map_expense_response(response)
    assert result.invoice is None
    assert "total" in result.needs_review


def test_missing_line_quantity_blocks_the_invoice():
    response = _balanced_response()
    fields = response["ExpenseDocuments"][0]["LineItemGroups"][0]["LineItems"][0]["LineItemExpenseFields"]
    response["ExpenseDocuments"][0]["LineItemGroups"][0]["LineItems"][0]["LineItemExpenseFields"] = [
        f for f in fields if f["Type"]["Text"] != "QUANTITY"
    ]
    result = map_expense_response(response)
    assert result.invoice is None
    assert "line_items[0].quantity" in result.needs_review


def test_empty_response_needs_review():
    result = map_expense_response({"ExpenseDocuments": []})
    assert result.invoice is None
    assert result.needs_review == ["document"]


def test_unparseable_total_blocks_the_invoice_and_is_flagged():
    result = map_expense_response(_balanced_response(TOTAL="1.234"))  # ambiguous separators
    assert result.invoice is None
    assert "total" in result.needs_review


# ---------- parsing helpers -----------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("1.207,57 €", Decimal("1207.57")),
    ("$1,234.56", Decimal("1234.56")),
    ("1\u00a0234,56 €", Decimal("1234.56")),  # French no-break space grouping
    ("289,00 €", Decimal("289.00")),
    ("12.50", Decimal("12.50")),
    ("1.234.567", Decimal(1234567)),  # dot grouping only
    ("-5,00", Decimal("-5.00")),
    ("3", Decimal(3)),
])
def test_parse_money_handles_locale_formats(text, expected):
    assert parse_money(text) == expected


@pytest.mark.parametrize("text", ["1,234", "1.234", "abc", "", "12,"])
def test_parse_money_returns_none_when_ambiguous_or_invalid(text):
    assert parse_money(text) is None


@pytest.mark.parametrize("text, expected", [
    ("2026-03-02", date(2026, 3, 2)),
    ("02.03.2026", date(2026, 3, 2)),  # dot means day.month.year
    ("19/01/2026", date(2026, 1, 19)),  # day > 12, so only one reading is valid
    ("04/25/2026", date(2026, 4, 25)),  # month > 12 in the day slot, so month-first
])
def test_parse_date_resolves_unambiguous_dates(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize("text", ["02/03/2026", "06-04-2026", "13/13/2026", "garbage"])
def test_parse_date_returns_none_when_ambiguous_or_invalid(text):
    assert parse_date(text) is None


@pytest.mark.parametrize("text, expected", [
    ("1.207,57 €", "EUR"),
    ("£1.00", "GBP"),
    ("EUR 12", "EUR"),
    ("USD 5", "USD"),
    ("$311.89", None),  # "$" alone is ambiguous
    ("XYZ 5", None),
])
def test_detect_currency(text, expected):
    assert detect_currency(text) == expected
