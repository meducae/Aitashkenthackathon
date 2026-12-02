"""Column helpers so every table uses the same types for the same concepts."""

from __future__ import annotations

from sqlalchemy import Column, DateTime, Numeric, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID

MONEY = Numeric(18, 2)  # so'm and other currencies, exact
QTY = Numeric(18, 3)  # quantities in the unit of measure
RATE = Numeric(18, 6)  # exchange rates, ratios stored exactly


def uuid_pk() -> Column:
    return Column("id", UUID(as_uuid=True), primary_key=True)


def created_at() -> Column:
    return Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now())


def updated_at() -> Column:
    return Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now())


def jsonb(name: str, nullable: bool = False, default: str = "'{}'::jsonb") -> Column:
    return Column(name, JSONB, nullable=nullable, server_default=text(default) if not nullable else None)


def enum_check(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


def text_col(name: str, nullable: bool = True) -> Column:
    return Column(name, Text, nullable=nullable)
