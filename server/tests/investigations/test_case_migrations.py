"""Migrations 0007 (case data class) and 0008 (case scope) round trip on a throwaway database: upgrade to head,
downgrade to 0006, upgrade again; the columns and their checks go and come back."""

from __future__ import annotations

import secrets
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
COLUMNS = text(
    "SELECT column_name FROM information_schema.columns WHERE table_schema = 'inv' AND table_name = 'cases' "
    "AND column_name IN ('data_class', 'entity_ids', 'market_id') ORDER BY column_name"
)
CHECKS = text(
    "SELECT conname FROM pg_constraint WHERE conname IN ('ck_cases_data_class', 'ck_cases_entity_ids_array') "
    "ORDER BY conname"
)


def test_case_migrations_round_trip(database_url: str) -> None:
    name = f"xray_mig_{secrets.token_hex(4)}"
    url = database_url.rsplit("/", 1)[0] + f"/{name}"
    admin = create_engine(database_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(ROOT / "src" / "xray" / "db" / "migrations"))
        cfg.attributes["database_url"] = url
        engine = create_engine(url)

        def state() -> tuple[list[str], list[str]]:
            with engine.connect() as conn:
                return list(conn.execute(COLUMNS).scalars()), list(conn.execute(CHECKS).scalars())

        try:
            command.upgrade(cfg, "head")
            assert state() == (
                ["data_class", "entity_ids", "market_id"],
                ["ck_cases_data_class", "ck_cases_entity_ids_array"],
            )
            command.downgrade(cfg, "0006")
            assert state() == ([], [])
            command.upgrade(cfg, "head")
            assert state()[0] == ["data_class", "entity_ids", "market_id"]
            with engine.connect() as conn:
                default = conn.execute(
                    text(
                        "SELECT column_default FROM information_schema.columns WHERE table_schema = 'inv' "
                        "AND table_name = 'cases' AND column_name = 'entity_ids'"
                    )
                ).scalar_one()
            assert default == "'[]'::jsonb"
        finally:
            engine.dispose()
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()
