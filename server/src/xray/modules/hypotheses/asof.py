"""As-of view (scenario 13). A run pins its snapshot; inside it, the engine copies into an in-memory DuckDB only the
rows available by `as_of` (the event's product across datasets, factors, supply, entities, the calendar up to as_of)
and runs every reused method on that copy. A reused loader without an end date can then neither read a later row nor
switch its price type because one exists (audit cases a and b).

Availability has one definition, xray.warehouse.asof (data 2.4.0), over meta.dataset_publication. A stated or
observed lag gives obs_date + publication_lag_days. A lower bound or an unknown lag (or no row) gives the later of the
bound and the end of the observation's own period, and is retrospective. A file received after as_of
(meta.source_file_receipts) makes the result a retrospective reconstruction."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from typing import Any

import duckdb

from xray.warehouse.asof import KNOWN_KINDS, UNKNOWN_BASIS, available_from_sql
from xray.warehouse.contract import create_contract_tables

PERIOD_END_REASON_UZ = UNKNOWN_BASIS
LOWER_BOUND_REASON_UZ = "nashr kechikishi quyi chegara sifatida berilgan"
RETRIEVED_LATER_REASON_UZ = "fayl as-of sanasidan keyin olingan: retrospektiv qayta tiklash"


@dataclass(frozen=True)
class Publication:
    lag_days: int | None
    lag_kind: str  # stated | observed | lower_bound | unknown (no row reads as unknown, never as 0)
    basis: str | None = None

    @property
    def retrospective_reason(self) -> str | None:
        if self.lag_kind in KNOWN_KINDS and self.lag_days is not None:
            return None
        if self.lag_kind == "lower_bound":
            return LOWER_BOUND_REASON_UZ
        return PERIOD_END_REASON_UZ


@dataclass
class AsOfContext:
    """An AnalyticsContext over the as-of copy (same snapshot id: the copy is a view of that snapshot)."""

    snapshot_id: str
    con: duckdb.DuckDBPyConnection
    user_id: str | None = None
    permissions: frozenset[str] = frozenset({"market.read", "signals.read"})
    extras: dict[str, Any] = field(default_factory=dict)

    def duck(self) -> duckdb.DuckDBPyConnection:
        return self.con

    def close(self) -> None:
        self.con.close()


@dataclass
class AsOfView:
    as_of: date
    snapshot_id: str
    context: AsOfContext
    publications: dict[str, Publication]
    retrieved: dict[str, date | None]  # source file id -> retrieval date (None: not stored in this snapshot)

    @property
    def con(self) -> duckdb.DuckDBPyConnection:
        return self.context.con

    def publication(self, dataset_id: str) -> Publication:
        return self.publications.get(dataset_id, Publication(None, "unknown"))

    def retrospective_reasons(self, dataset_ids: set[str], file_ids: set[str]) -> list[str]:
        reasons: set[str] = set()
        for dataset_id in sorted(dataset_ids):
            reason = self.publication(dataset_id).retrospective_reason
            if reason:
                reasons.add(f"{dataset_id}: {reason}")
        for file_id in sorted(file_ids):
            retrieved = self.retrieved.get(file_id)
            if retrieved is not None and retrieved > self.as_of:
                reasons.add(f"{file_id}: {RETRIEVED_LATER_REASON_UZ}")
        return sorted(reasons)

    def close(self) -> None:
        self.context.close()


def _has_table(con: duckdb.DuckDBPyConnection, catalog: str, schema: str, table: str) -> bool:
    row = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_catalog = ? AND table_schema = ?"
        " AND table_name = ?",
        [catalog, schema, table],
    ).fetchone()
    return bool(row and row[0])


def _has_column(con: duckdb.DuckDBPyConnection, catalog: str, schema: str, table: str, column: str) -> bool:
    row = con.execute(
        "SELECT count(*) FROM information_schema.columns WHERE table_catalog = ? AND table_schema = ?"
        " AND table_name = ? AND column_name = ?",
        [catalog, schema, table, column],
    ).fetchone()
    return bool(row and row[0])


def _columns(con: duckdb.DuckDBPyConnection, catalog: str, table: str) -> list[str]:
    schema, name = table.split(".")
    rows = con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_catalog = ? AND table_schema = ?"
        " AND table_name = ? ORDER BY ordinal_position",
        [catalog, schema, name],
    ).fetchall()
    return [str(r[0]) for r in rows]


def _copy(
    con: duckdb.DuckDBPyConnection, table: str, where: str = "", params: list[Any] | None = None
) -> None:
    """Copy the columns both sides have (a retired snapshot of an older contract lacks newer columns, which stay
    NULL). `table` is an internal contract table name and `where` a fixed clause over alias p, never user input."""
    own = _columns(con, "memory", table)
    src = set(_columns(con, "src", table))
    cols = [c for c in own if c in src]
    names = ", ".join(f'"{c}"' for c in cols)
    picked = ", ".join(f'p."{c}"' for c in cols)
    join = (
        " LEFT JOIN meta.dataset_publication lag ON lag.dataset_id = p.dataset_id" if "lag." in where else ""
    )
    clause = f" WHERE {where}" if where else ""
    con.execute(
        f"INSERT INTO {table} ({names}) SELECT {picked} FROM src.{table} p{join}{clause}", params or []
    )


_COPY_ALL = (
    "meta.snapshot",
    "meta.dataset_publication",
    "meta.source_file_receipts",
    "meta.datasets",
    "meta.source_files",
    "meta.quality_rules",
    "meta.quality_findings",
    "norm.regions",
    "norm.products",
    "norm.product_keys",
    "obs.entities",
    "obs.monitored_products",
)


COPIED = frozenset(
    {
        *_COPY_ALL,
        "obs.price_observations",
        "obs.supply_observations",
        "obs.factor_observations",
        "obs.trading_calendar",
    }
)


def _drop_uncopied(con: duckdb.DuckDBPyConnection) -> None:
    """Remove every contract table the view does not fill: a reused method that reads one fails loudly
    (CatalogException, the evaluator is FAILED) instead of silently reading an empty table or falling back."""
    rows = con.execute(
        "SELECT table_schema, table_name FROM information_schema.tables WHERE table_catalog = 'memory'"
        " AND table_type = 'BASE TABLE'"
    ).fetchall()
    for schema, name in rows:
        if f"{schema}.{name}" not in COPIED:
            con.execute(f'DROP TABLE "{schema}"."{name}"')  # names from the catalog, not input


def build_view(
    path: str,
    snapshot_id: str,
    as_of: date,
    product_id: str,
    *,
    observation_end: date | None = None,
    ownership_links: list[tuple[str, str, str]] | None = None,
) -> AsOfView:
    """Copy what was available by `as_of` for one product (all its keys and datasets), every factor and the
    reference tables into a fresh in-memory database. The source file is attached read-only and detached again.

    `observation_end` (the event's end) also cuts every observed series: the target and its drivers end on the same
    day, so a driver period never holds post-event days (review N4). `ownership_links` are the links frozen for the
    run (known by as_of, not retracted by then); reused methods receive them through the context's extras and never
    read ref.ownership_links live (review N1). The data context's as-of date is the run's as_of (meta.snapshot's
    built_at is set to it inside the copy, review N3)."""
    cut = min(as_of, observation_end) if observation_end is not None else as_of
    con = duckdb.connect()
    try:  # a missing or unreadable file closes the in-memory copy before the error leaves (code review 9)
        create_contract_tables(con)
        con.execute("ATTACH ? AS src (READ_ONLY)", [path])
    except BaseException:
        con.close()
        raise
    try:
        for table in _COPY_ALL:  # meta.dataset_publication first: the availability filter joins the copy
            if _has_table(con, "src", *table.split(".")):
                _copy(con, table)
        available = available_from_sql("p.obs_date", "p.freq", "lag")
        _copy(
            con,
            "obs.price_observations",
            f"p.product_id = ? AND {available} <= ? AND p.obs_date <= ?",
            [product_id, as_of, cut],
        )
        _copy(
            con,
            "obs.supply_observations",
            "p.product_key IN (SELECT DISTINCT product_key FROM src.obs.price_observations WHERE product_id = ?)"
            f" AND {available} <= ? AND p.obs_date <= ?",
            [product_id, as_of, cut],
        )
        _copy(con, "obs.factor_observations", f"{available} <= ? AND p.obs_date <= ?", [as_of, cut])
        con.execute(
            "INSERT INTO obs.trading_calendar BY NAME SELECT calendar_id, cal_date, is_trading_day, basis"
            " FROM src.obs.trading_calendar WHERE cal_date <= ?",
            [cut],
        )
        con.execute("UPDATE meta.datasets SET coverage_end = ? WHERE coverage_end > ?", [cut, cut])
        con.execute("UPDATE meta.snapshot SET built_at = ?", [datetime.combine(as_of, time.min, UTC)])
        publications = {
            str(r[0]): Publication(
                None if r[1] is None else int(r[1]), str(r[2]), None if r[3] is None else str(r[3])
            )
            for r in con.execute(
                "SELECT dataset_id, publication_lag_days, lag_kind, basis FROM meta.dataset_publication"
            ).fetchall()
        }
        retrieved: dict[str, date | None] = {}
        if _has_table(con, "src", "meta", "source_file_receipts"):
            for file_id, at in con.execute(
                "SELECT file_id, received_at FROM src.meta.source_file_receipts"
            ).fetchall():
                retrieved[str(file_id)] = at.date() if at is not None else None
        elif _has_column(con, "src", "meta", "source_files", "retrieved_at"):
            for file_id, at in con.execute(
                "SELECT file_id, retrieved_at FROM src.meta.source_files"
            ).fetchall():
                retrieved[str(file_id)] = at.date() if hasattr(at, "date") and at is not None else at
        con.execute("DETACH src")
        _drop_uncopied(con)
    except BaseException:
        con.close()
        raise
    context = AsOfContext(snapshot_id, con, extras={"ownership_links": sorted(ownership_links or [])})
    return AsOfView(as_of, snapshot_id, context, publications, retrieved)
