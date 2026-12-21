from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Numeric, create_engine, inspect

from api.db import make_engine
from api.models import Base, InvoiceRecord, LineItemRecord

ROOT = Path(__file__).resolve().parent.parent


def test_money_columns_are_numeric_not_float():
    money_columns = {
        "invoices": ["tax", "freight", "handling", "total"],
        "line_items": ["quantity", "unit_price", "line_total"],
    }
    for table_name, columns in money_columns.items():
        table = Base.metadata.tables[table_name]
        for column in columns:
            assert isinstance(table.c[column].type, Numeric), f"{table_name}.{column} is not NUMERIC"


def test_decimal_money_round_trips_through_the_database(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    from sqlalchemy.orm import Session

    with Session(engine) as session:
        record = InvoiceRecord(file_sha256="a" * 64, original_filename="x.pdf",
                               storage_key="uploads/x", pipeline_version="1",
                               total=Decimal("1207.57"))
        record.line_items.append(LineItemRecord(position=0, description="Bolt", quantity=Decimal(3),
                                                unit_price=Decimal("289.0000"), line_total=Decimal("867.00")))
        session.add(record)
        session.commit()
        session.expire_all()
        loaded = session.get(InvoiceRecord, record.id)
        assert loaded.total == Decimal("1207.57")
        assert loaded.line_items[0].line_total == Decimal("867.00")
        assert loaded.line_items[0].unit_price == Decimal("289.0000")


def test_migrations_produce_the_same_schema_as_the_models(tmp_path, monkeypatch):
    db_path = tmp_path / "migrated.db"
    url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", url)

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(cfg, "head")

    engine = create_engine(url)
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert diff == []

    tables = set(inspect(engine).get_table_names())
    assert {"invoices", "line_items", "alembic_version"} <= tables
