"""Response models. Money is serialized as a JSON string (for example "1207.57"), never as a float."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class LineItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    position: int
    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    original_filename: str
    file_sha256: str
    vendor_name: str | None
    vendor_tax_id: str | None
    invoice_number: str | None
    invoice_date: date | None
    currency: str | None
    tax: Decimal | None
    freight: Decimal | None
    handling: Decimal | None
    total: Decimal | None
    incoterms: str | None
    needs_review: list[str]
    reviewed_at: datetime | None
    line_items: list[LineItemOut]


class ReviewItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    vendor_name: str | None
    invoice_number: str | None
    total: Decimal | None
    needs_review: list[str]


class ApproveOut(BaseModel):
    id: int
    status: str
    reviewed_at: datetime


class StatsOut(BaseModel):
    total_invoices: int
    by_status: dict[str, int]
    auto_approved: int
    review_rate: float
    approved_totals_by_currency: dict[str, Decimal]
