"""Database tables. Money is NUMERIC, never float (CLAUDE.md rule 1)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

MONEY = Numeric(14, 2)
RATE = Numeric(14, 4)  # quantities and unit prices can carry more decimal places


class Status:
    QUEUED = "queued"
    PROCESSING = "processing"
    DONE = "done"
    NEEDS_REVIEW = "needs_review"


class Base(DeclarativeBase):
    pass


class InvoiceRecord(Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    file_sha256: Mapped[str] = mapped_column(String(64), index=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(512))
    status: Mapped[str] = mapped_column(String(32), default=Status.QUEUED, index=True)
    pipeline_version: Mapped[str] = mapped_column(String(32))

    vendor_name: Mapped[str | None] = mapped_column(String(255))
    vendor_tax_id: Mapped[str | None] = mapped_column(String(64))
    invoice_number: Mapped[str | None] = mapped_column(String(128))
    invoice_date: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str | None] = mapped_column(String(3))
    tax: Mapped[Decimal | None] = mapped_column(MONEY)
    freight: Mapped[Decimal | None] = mapped_column(MONEY)
    handling: Mapped[Decimal | None] = mapped_column(MONEY)
    total: Mapped[Decimal | None] = mapped_column(MONEY)
    incoterms: Mapped[str | None] = mapped_column(String(32))

    needs_review: Mapped[list[str]] = mapped_column(JSON, default=list)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    line_items: Mapped[list[LineItemRecord]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="LineItemRecord.position",
    )


class LineItemRecord(Base):
    __tablename__ = "line_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(String(512))
    quantity: Mapped[Decimal] = mapped_column(RATE)
    unit_price: Mapped[Decimal] = mapped_column(RATE)
    line_total: Mapped[Decimal] = mapped_column(MONEY)

    invoice: Mapped[InvoiceRecord] = relationship(back_populates="line_items")
