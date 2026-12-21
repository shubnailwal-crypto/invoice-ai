"""Map a Textract AnalyzeExpense response onto the Invoice schema.

Nothing here calls AWS. The input is the JSON dict that AnalyzeExpense returns.

Result terms:
- needs_review: field names that are below CONFIDENCE_THRESHOLD, missing,
  or could not be parsed. Rule 5: low confidence goes to review.
- gaps: fields that Textract never returns or that could not be resolved
  from the totals. The LLM step (Step 8) fills these.
- invoice: an Invoice, or None when required data is missing or cannot be
  resolved. An invoice is never built with a guessed value.

Freight and handling are set to zero only when the totals already balance,
meaning total == sum(line totals) + tax. Otherwise they are gaps, because
Textract cannot tell which part of an unexplained difference is freight and
which is handling.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ValidationError

from api.schemas import ISO_4217_CODES, Invoice, LineItem

CONFIDENCE_THRESHOLD = 0.8  # Textract reports 0-100; we store 0-1

SUMMARY_FIELDS = {
    "VENDOR_NAME": "vendor_name",
    "TAX_PAYER_ID": "vendor_tax_id",
    "INVOICE_RECEIPT_ID": "invoice_number",
    "INVOICE_RECEIPT_DATE": "invoice_date",
    "TOTAL": "total",
    "TAX": "tax",
}

LINE_FIELDS = {
    "ITEM": "description",
    "QUANTITY": "quantity",
    "UNIT_PRICE": "unit_price",
    "PRICE": "line_total",
}

_SYMBOL_CURRENCIES = {"€": "EUR", "£": "GBP"}  # "$" is ambiguous (USD, AUD, CAD, ...)


@dataclass
class MappingResult:
    invoice: Invoice | None
    values: dict[str, Any] = field(default_factory=dict)
    confidences: dict[str, float] = field(default_factory=dict)
    needs_review: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# ---------- value parsing --------------------------------------------------

def parse_money(text: str) -> Decimal | None:
    """Parse '1.207,57 €', '$1,234.56', '1 234,56' or '-5,00' into Decimal.

    Returns None when the separators are ambiguous, for example '1,234' or '1.234'.
    """
    s = re.sub(r"[A-Za-z€£$¥₹]+", "", text)
    s = s.replace("\u00a0", "").replace("\u202f", "").replace(" ", "").replace("'", "")
    if not re.fullmatch(r"-?\d+(?:[.,]\d+)*", s):
        return None
    sign = "-" if s.startswith("-") else ""
    s = s.lstrip("-")
    seps = {c for c in s if c in ".,"}

    if not seps:
        value = s
    elif len(seps) == 2:  # both present: the rightmost separator is the decimal point
        decimal_at = max(s.rfind("."), s.rfind(","))
        whole = s[:decimal_at].replace(".", "").replace(",", "")
        value = f"{whole}.{s[decimal_at + 1:]}"
    else:
        sep = seps.pop()
        if s.count(sep) > 1:  # grouping only, for example 1.234.567
            value = s.replace(sep, "")
        else:
            whole, fraction = s.split(sep)
            if len(fraction) not in (1, 2):
                return None  # '1,234' or '1.234' is ambiguous
            value = f"{whole}.{fraction}"
    try:
        return Decimal(sign + value)
    except InvalidOperation:
        return None


_ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_SLASH_DATE = re.compile(r"(\d{1,2})([./-])(\d{1,2})\2(\d{4})")


def parse_date(text: str) -> date | None:
    """Parse ISO dates and day/month/year dates.

    A dot separator (02.03.2026) is read as day.month.year. Other separators
    are read as day-first or month-first only when one reading is impossible.
    If both readings are valid and differ, the date is ambiguous and None is returned.
    """
    text = text.strip()
    iso = _ISO_DATE.fullmatch(text)
    if iso:
        return _make_date(int(iso[1]), int(iso[2]), int(iso[3]))

    m = _SLASH_DATE.fullmatch(text)
    if not m:
        return None
    first, sep, second, year = int(m[1]), m[2], int(m[3]), int(m[4])
    if sep == ".":
        return _make_date(year, second, first)  # day.month.year
    day_first = _make_date(year, second, first)
    month_first = _make_date(year, first, second)
    if day_first and month_first:
        return day_first if day_first == month_first else None
    return day_first or month_first


def _make_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def detect_currency(text: str) -> str | None:
    """Return an ISO 4217 code from the text, or None if it cannot be determined."""
    for code in re.findall(r"\b[A-Z]{3}\b", text):
        if code in ISO_4217_CODES:
            return code
    for symbol, code in _SYMBOL_CURRENCIES.items():
        if symbol in text:
            return code
    return None


def _clean_text(text: str) -> str:
    return " ".join(text.split())


# ---------- mapping --------------------------------------------------------

def _best_values(fields: list[dict], wanted: set[str]) -> dict[str, tuple[str, float]]:
    """For each wanted type, keep the highest-confidence non-empty value."""
    best: dict[str, tuple[str, float]] = {}
    for item in fields:
        kind = (item.get("Type") or {}).get("Text")
        if kind not in wanted:
            continue
        value = item.get("ValueDetection") or {}
        text = (value.get("Text") or "").strip()
        if not text:
            continue
        conf = float(value.get("Confidence", 0.0)) / 100
        if kind not in best or conf > best[kind][1]:
            best[kind] = (text, conf)
    return best


def map_expense_response(response: dict) -> MappingResult:
    review: list[str] = []
    gaps: list[str] = []
    errors: list[str] = []
    values: dict[str, Any] = {}
    confidences: dict[str, float] = {}
    hard_fail = False

    def flag(name: str) -> None:
        if name not in review:
            review.append(name)

    documents = response.get("ExpenseDocuments") or []
    if not documents:
        return MappingResult(invoice=None, needs_review=["document"], errors=["no ExpenseDocuments"])
    doc = documents[0]
    summary = _best_values(doc.get("SummaryFields", []), set(SUMMARY_FIELDS))

    def read(kind: str, name: str, parse: Callable[[str], Any], required: bool) -> Any | None:
        nonlocal hard_fail
        if kind not in summary:
            if required:
                flag(name)
                hard_fail = True
            return None
        text, conf = summary[kind]
        confidences[name] = conf
        if conf < CONFIDENCE_THRESHOLD:
            flag(name)
        parsed = parse(text)
        if parsed is None:
            flag(name)
            hard_fail = True
            return None
        values[name] = parsed
        return parsed

    vendor_name = read("VENDOR_NAME", "vendor_name", _clean_text, required=True)
    vendor_tax_id = read("TAX_PAYER_ID", "vendor_tax_id", _clean_text, required=False)
    invoice_number = read("INVOICE_RECEIPT_ID", "invoice_number", _clean_text, required=True)
    invoice_date = read("INVOICE_RECEIPT_DATE", "invoice_date", parse_date, required=True)
    total = read("TOTAL", "total", parse_money, required=True)
    tax_present = "TAX" in summary
    tax = read("TAX", "tax", parse_money, required=False)

    currency = None
    if "TOTAL" in summary:
        currency = detect_currency(summary["TOTAL"][0])
        if currency is None:
            flag("currency")
            hard_fail = True
        else:
            values["currency"] = currency

    # Line items
    rows: list[dict[str, Any]] = []
    lines_ok = True
    index = 0
    for group in doc.get("LineItemGroups", []):
        for item in group.get("LineItems", []):
            index += 1
            best = _best_values(item.get("LineItemExpenseFields", []), set(LINE_FIELDS))
            row: dict[str, Any] = {}
            for kind, name in LINE_FIELDS.items():
                label = f"line_items[{index - 1}].{name}"
                if kind not in best:
                    flag(label)
                    lines_ok = False
                    continue
                text, conf = best[kind]
                if conf < CONFIDENCE_THRESHOLD:
                    flag(label)
                if name == "description":
                    row[name] = _clean_text(text)
                    continue
                parsed = parse_money(text)
                if parsed is None:
                    flag(label)
                    lines_ok = False
                else:
                    row[name] = parsed
            rows.append(row)
    if not rows:
        flag("line_items")
        lines_ok = False
    if not lines_ok:
        hard_fail = True

    # Freight and handling: only zero when the totals already balance.
    # This runs whenever the line items and totals are readable, even if
    # another field (for example the date) is ambiguous, so the gaps are complete.
    freight: Decimal | None = None
    handling: Decimal | None = None
    base_tax = tax if tax is not None else Decimal(0)
    if total is not None and lines_ok and (tax is not None or not tax_present):
        lines_sum = sum((r["line_total"] for r in rows), Decimal(0))
        unexplained = total - lines_sum - base_tax
        if unexplained == 0:
            freight = handling = Decimal(0)
        else:
            gaps.extend(["freight", "handling"])
            if not tax_present:
                gaps.append("tax")  # absent tax is unverified when the totals do not balance
            hard_fail = True
    gaps.append("incoterms")

    invoice = None
    if not hard_fail:
        try:
            invoice = Invoice(
                vendor_name=vendor_name,
                vendor_tax_id=vendor_tax_id,
                invoice_number=invoice_number,
                invoice_date=invoice_date,
                currency=currency,
                line_items=[LineItem(**row) for row in rows],
                tax=base_tax,
                freight=freight,
                handling=handling,
                incoterms=None,
                total=total,
            )
        except ValidationError as exc:
            errors.append(str(exc))
            flag("invoice")

    return MappingResult(
        invoice=invoice,
        values=values,
        confidences=confidences,
        needs_review=review,
        gaps=gaps,
        errors=errors,
    )
