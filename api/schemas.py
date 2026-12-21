"""Invoice schema and the math check.

Money is always Decimal. Floats are rejected at the boundary so a float can
never silently lose precision. Database columns for these values are NUMERIC.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

# Tolerance for passes_math(): the sum must match the total within one cent.
MATH_TOLERANCE = Decimal("0.01")

# ISO 4217 active currency codes. Compiled from the standard by hand, not from
# a live source; check it against the current ISO list before relying on it.
ISO_4217_CODES = frozenset(["AED", "AFN", "ALL", "AMD", "ANG", "AOA", "ARS", "AUD", "AWG", "AZN", "BAM", "BBD", "BDT", "BGN", "BHD", "BIF", "BMD", "BND", "BOB", "BOV", "BRL", "BSD", "BTN", "BWP", "BYN", "BZD", "CAD", "CDF", "CHE", "CHF", "CHW", "CLF", "CLP", "CNY", "COP", "COU", "CRC", "CUC", "CUP", "CVE", "CZK", "DJF", "DKK", "DOP", "DZD", "EGP", "ERN", "ETB", "EUR", "FJD", "FKP", "GBP", "GEL", "GHS", "GIP", "GMD", "GNF", "GTQ", "GYD", "HKD", "HNL", "HTG", "HUF", "IDR", "ILS", "INR", "IQD", "IRR", "ISK", "JMD", "JOD", "JPY", "KES", "KGS", "KHR", "KMF", "KPW", "KRW", "KWD", "KYD", "KZT", "LAK", "LBP", "LKR", "LRD", "LSL", "LYD", "MAD", "MDL", "MGA", "MKD", "MMK", "MNT", "MOP", "MRU", "MUR", "MVR", "MWK", "MXN", "MXV", "MYR", "MZN", "NAD", "NGN", "NIO", "NOK", "NPR", "NZD", "OMR", "PAB", "PEN", "PGK", "PHP", "PKR", "PLN", "PYG", "QAR", "RON", "RSD", "RUB", "RWF", "SAR", "SBD", "SCR", "SDG", "SEK", "SGD", "SHP", "SLE", "SLL", "SOS", "SRD", "SSP", "STN", "SVC", "SYP", "SZL", "THB", "TJS", "TMT", "TND", "TOP", "TRY", "TTD", "TWD", "TZS", "UAH", "UGX", "USD", "USN", "UYI", "UYU", "UYW", "UZS", "VED", "VES", "VND", "VUV", "WST", "XAF", "XAG", "XAU", "XBA", "XBB", "XBC", "XBD", "XCD", "XDR", "XOF", "XPD", "XPF", "XPT", "XSU", "XTS", "XUA", "XXX", "YER", "ZAR", "ZMW", "ZWL"])


def _reject_float(value: Any) -> Any:
    if isinstance(value, float):
        # ValueError, not TypeError: pydantic only converts ValueError into ValidationError.
        raise ValueError("money must be a string or Decimal, never a float")  # noqa: TRY004
    return value


def _check_currency(value: str) -> str:
    if value not in ISO_4217_CODES:
        raise ValueError(f"unknown ISO 4217 currency code: {value!r}")
    return value


Money = Annotated[Decimal, BeforeValidator(_reject_float)]
Currency = Annotated[str, AfterValidator(_check_currency)]


class LineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1)
    quantity: Money = Field(gt=0)
    unit_price: Money = Field(ge=0)
    line_total: Money


class Invoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vendor_name: str = Field(min_length=1)
    vendor_tax_id: str | None = None
    invoice_number: str = Field(min_length=1)
    invoice_date: date
    currency: Currency
    line_items: list[LineItem] = Field(min_length=1)
    tax: Money = Decimal(0)
    freight: Money = Decimal(0)
    handling: Money = Decimal(0)
    incoterms: str | None = None
    total: Money


def passes_math(invoice: Invoice) -> bool:
    """True when line totals + tax + freight + handling equal the total within 0.01."""
    lines_sum = sum((item.line_total for item in invoice.line_items), Decimal(0))
    computed = lines_sum + invoice.tax + invoice.freight + invoice.handling
    return abs(computed - invoice.total) <= MATH_TOLERANCE
