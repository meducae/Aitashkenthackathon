"""Migration 0010 (hypotheses runs) round trip on a throwaway database: upgrade to head, downgrade to 0009, upgrade
again; the five columns go and come back with their nullability."""

from __future__ import annotations

import secrets
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
COLUMNS = text(
    "SELECT table_name || '.' || column_name || ':' || is_nullable FROM information_schema.columns"
    " WHERE table_schema = 'hyp' AND (table_name, column_name) IN (('market_events', 'available_from'),"
    " ('hypothesis_runs', 'ownership_links'), ('hypothesis_runs', 'ownership_links_sha256'),"
    " ('hypothesis_runs', 'graph'), ('hypothesis_runs', 'reason')) ORDER BY 1"
)
AT_HEAD = [
    "hypothesis_runs.graph:NO",
    "hypothesis_runs.ownership_links:NO",
    "hypothesis_runs.ownership_links_sha256:NO",
    "hypothesis_runs.reason:YES",
    "market_events.available_from:NO",
]


def test_hypotheses_runs_migration_round_trip(database_url: str) -> None:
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

        def columns() -> list[str]:
            with engine.connect() as conn:
                return list(conn.execute(COLUMNS).scalars())

        try:
            command.upgrade(cfg, "head")
            assert columns() == AT_HEAD
            command.downgrade(cfg, "0009")
            assert columns() == []
            command.upgrade(cfg, "head")
            assert columns() == AT_HEAD
        finally:
            engine.dispose()
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()
