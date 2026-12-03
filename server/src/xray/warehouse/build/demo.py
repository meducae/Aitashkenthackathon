"""Demo datasets (decision 53): labelled synthetic data where real data is missing.

An owner writes a deterministic generator in its own module and registers it in
`xray.modules.sources.catalog.DEMO_GENERATORS`. The snapshot builder runs every registered generator after the real
stages, so a generator may read the real tables already written:

    def generate(con: duckdb.DuckDBPyConnection, ctx: DemoContext) -> list[DemoOut]: ...

A generator writes only its own rows: price-shaped rows into obs.price_observations through observed.write_prices
with class synthetic_evaluation, or rows in the owner's own contract tables. It never writes meta.datasets,
meta.dataset_demo or publication rows. The builder writes those for every dataset the generator returns:
- meta.datasets with source `demo:<generator id>`, class synthetic_evaluation, and notes led by "Namuna ma’lumot";
- meta.dataset_demo (contract 2.5.0): generator, version and seed;
- a synthetic publication row (no publication date).

Each generator runs in its own transaction. If it raises or breaks a rule below, everything it wrote is rolled back,
the build goes on without it, and the reason is in the build stats under "demo". The rules:
- it returns only datasets it declared, each once;
- every row it puts in an obs.* table carries a declared, returned dataset id and class synthetic_evaluation;
- it does not touch rows of any other dataset in obs.*;
- the rows it reports equal the rows in obs.* where it wrote there.

Determinism: no wall clock, no network, no unseeded random. Use `ctx.rng(*parts)` and `ctx.anchor`, the newest
receipt date of the snapshot's input files. The generators' ids, versions and seeds and the anchor are part of the
snapshot's inputs hash. Owners test a generator with `check_generator()`: two calls return the same fingerprints.

Readers call demo_info() / demo_datasets(). They return nothing for snapshots built before contract 2.5.0.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import logging
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import duckdb

from xray.core.schemas import is_demo_dataset
from xray.core.timeutil import TASHKENT
from xray.modules.sources import catalog as source_catalog
from xray.modules.sources.catalog import DEMO_CLASS, DEMO_LABEL, DEMO_PREFIX, Dataset, DemoGenerator
from xray.modules.sources.ingest import FileRow
from xray.warehouse.build import observed

log = logging.getLogger(__name__)

DEMO_TABLE = "meta.dataset_demo"
# The anchor of a snapshot that has no input files at all (a fresh database): a stated date, never the build day.
FALLBACK_ANCHOR = date(2026, 11, 30)
OBS_TABLES = ("obs.price_observations", "obs.supply_observations", "obs.factor_observations")


@dataclass(frozen=True)
class DemoContext:
    generator: DemoGenerator
    anchor: (
        date  # the newest receipt date (Tashkent) of the snapshot's input files; periods end on or before it
    )

    def rng(self, *parts: str) -> random.Random:
        """Numbers seeded from the generator's id, version and seed and the given parts: the same in every build."""
        key = "\x1f".join((self.generator.id, self.generator.version, self.generator.seed, *parts))
        return random.Random(int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big"))  # noqa: S311

    def dataset(self, dataset_id: str) -> Dataset:
        """The declared catalog dataset (label, observation kind, frequency)."""
        for d in self.generator.datasets:
            if d.id == dataset_id:
                return d
        raise KeyError(f"{self.generator.id} declares no dataset {dataset_id}")


@dataclass(frozen=True)
class DemoOut:
    """One dataset a generator wrote. `rows` is its row count; the period is its first and last date, if dated."""

    dataset_id: str
    rows: int
    period_start: date | None = None
    period_end: date | None = None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class DemoInfo:
    dataset_id: str
    generator: str
    generator_version: str
    seed: str


Generate = Callable[[duckdb.DuckDBPyConnection, DemoContext], list[DemoOut]]


class DemoRuleError(ValueError):
    """A generator broke a rule of the demo stage; its writes are rolled back."""


# ------------------------------------------------------------------------------------------------- registry, inputs
def validate(generators: Sequence[DemoGenerator]) -> None:
    """The registry's rules, checked before any generator runs (and by the catalog test)."""
    source_datasets = {d.id for s in source_catalog.SOURCES for d in s.datasets}
    ids: set[str] = set()
    dataset_ids: set[str] = set()
    problems: list[str] = []
    for g in generators:
        if g.id in ids:
            problems.append(f"{g.id}: registered twice")
        ids.add(g.id)
        if not g.version or not g.seed or not g.owner or not g.description:
            problems.append(f"{g.id}: version, seed, owner and description are required")
        module, _, function = g.entry.partition(":")
        if not module or not function:
            problems.append(f"{g.id}: entry must be 'module:function', got {g.entry!r}")
        if not g.datasets:
            problems.append(f"{g.id}: declares no dataset")
        for d in g.datasets:
            if not d.demo or not is_demo_dataset(d.id, DEMO_CLASS):
                problems.append(
                    f"{g.id}: dataset {d.id} must have demo=True and an id starting with {DEMO_PREFIX!r} "
                    "(or ending in '_demo')"
                )
            if d.id in dataset_ids or d.id in source_datasets:
                problems.append(f"{g.id}: dataset id {d.id} is already used")
            dataset_ids.add(d.id)
    if problems:
        raise ValueError("demo generator registry: " + "; ".join(problems))


def anchor_for(files: Mapping[str, Sequence[FileRow]]) -> date:
    """The newest receipt date (Tashkent) of the snapshot's input files: moves only when the inputs move."""
    received = [f.received_at for rows in files.values() for f in rows]
    return max(received).astimezone(TASHKENT).date() if received else FALLBACK_ANCHOR


def describe(generators: Sequence[DemoGenerator], anchor: date) -> dict[str, Any]:
    """The demo part of a snapshot's inputs: a new generator version or a moved anchor is a new input."""
    return {
        "anchor": anchor.isoformat(),
        "generators": [{"id": g.id, "version": g.version, "seed": g.seed} for g in generators],
    }


def resolve(entry: str) -> Generate:
    module, _, function = entry.partition(":")
    fn: Generate = getattr(importlib.import_module(module), function)
    return fn


# ------------------------------------------------------------------------------------------------------------- build
def run(
    con: duckdb.DuckDBPyConnection, generators: Sequence[DemoGenerator], anchor: date
) -> tuple[list[observed.DatasetOut], dict[str, Any]]:
    """Run every generator in its own transaction; returns the datasets written and per-generator stats."""
    validate(generators)
    if generators and not has_demo_table(con):
        raise RuntimeError(f"{DEMO_TABLE} is missing: demo datasets need snapshot contract 2.5.0")
    written: list[observed.DatasetOut] = []
    stats: dict[str, Any] = {"anchor": anchor.isoformat()}
    for g in generators:
        before = _foreign_counts(con, g)
        con.execute("BEGIN TRANSACTION")
        try:
            outs = resolve(g.entry)(con, DemoContext(g, anchor))
            datasets = _register(con, g, outs, before)
        except Exception as exc:
            con.execute("ROLLBACK")
            log.warning("demo generator %s v%s failed: %s", g.id, g.version, exc, exc_info=True)
            stats[g.id] = {
                "status": "failed",
                "version": g.version,
                "error": f"{type(exc).__name__}: {exc}"[:500],
            }
            continue
        con.execute("COMMIT")
        written.extend(datasets)
        stats[g.id] = {
            "status": "ok",
            "version": g.version,
            "datasets": {d.dataset_id: d.rows for d in datasets},
        }
    return written, stats


def _foreign_counts(con: duckdb.DuckDBPyConnection, g: DemoGenerator) -> dict[str, int]:
    """Rows of every other dataset in obs.*: a generator must leave them as they are."""
    own = [d.id for d in g.datasets]
    marks = ", ".join("?" * len(own))
    out = {}
    for table in OBS_TABLES:
        row = con.execute(f"SELECT count(*) FROM {table} WHERE dataset_id NOT IN ({marks})", own).fetchone()
        out[table] = row[0] if row else 0
    return out


def _register(
    con: duckdb.DuckDBPyConnection, g: DemoGenerator, outs: list[DemoOut], before: dict[str, int]
) -> list[observed.DatasetOut]:
    declared = {d.id: d for d in g.datasets}
    returned = [o.dataset_id for o in outs]
    unknown = sorted(set(returned) - declared.keys())
    if unknown:
        raise DemoRuleError(f"returned undeclared datasets {unknown}")
    if len(set(returned)) != len(returned):
        raise DemoRuleError("returned a dataset twice")
    if _foreign_counts(con, g) != before:
        raise DemoRuleError("changed rows of other datasets in obs.*")
    marks = ", ".join("?" * len(declared))
    in_obs: dict[str, int] = {}
    for table in OBS_TABLES:
        for dataset_id, data_class, n in con.execute(
            f"SELECT dataset_id, data_class, count(*) FROM {table} WHERE dataset_id IN ({marks}) GROUP BY ALL",
            list(declared),
        ).fetchall():
            if dataset_id not in returned:
                raise DemoRuleError(f"wrote rows under {dataset_id} in {table} without returning it")
            if data_class != DEMO_CLASS:
                raise DemoRuleError(f"{dataset_id} rows in {table} have class {data_class}, not {DEMO_CLASS}")
            in_obs[dataset_id] = in_obs.get(dataset_id, 0) + n
    if returned:
        taken = con.execute(
            f"SELECT dataset_id FROM meta.datasets WHERE dataset_id IN ({', '.join('?' * len(returned))})",
            returned,
        ).fetchall()
        if taken:
            raise DemoRuleError(
                f"meta.datasets already has {sorted(r[0] for r in taken)}: the builder writes it"
            )
    datasets = []
    for o in outs:
        if o.dataset_id in in_obs and in_obs[o.dataset_id] != o.rows:
            raise DemoRuleError(f"{o.dataset_id}: reported {o.rows} rows, obs.* holds {in_obs[o.dataset_id]}")
        spec = declared[o.dataset_id]
        notes = [
            f"{DEMO_LABEL}: {g.description}",
            f"Generator {g.id} v{g.version}, seed {g.seed}. Haqiqiy kuzatuv emas; kuzatilgan ma’lumot bilan "
            "aralashtirilmaydi.",
            *spec.notes,
            *o.notes,
        ]
        d = observed.DatasetOut(
            o.dataset_id,
            f"demo:{g.id}",
            spec.label,
            DEMO_CLASS,
            spec.observation_kind,
            spec.freq,
            notes,
            rows=o.rows,
        )
        con.execute(
            "INSERT INTO meta.datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [d.dataset_id, d.source_id, d.label, d.data_class, d.observation_kind, o.period_start, o.period_end,
             d.rows, json.dumps(notes, ensure_ascii=False), None],
        )  # fmt: skip
        con.execute(
            f"INSERT INTO {DEMO_TABLE} (dataset_id, generator, generator_version, seed) VALUES (?, ?, ?, ?)",
            [d.dataset_id, g.id, g.version, g.seed],
        )
        observed.write_publication(con, d)
        datasets.append(d)
    return datasets


def intl_generate(con: duckdb.DuckDBPyConnection, ctx: DemoContext) -> list[DemoOut]:
    """The entry for intl's benchmark demo (xray.modules.intl.demo.write_demo, which returns a record, not DemoOut)."""
    from xray.modules.intl import demo as intl_demo

    out = intl_demo.write_demo(con, ctx)  # type: ignore[arg-type]  # its Protocol declares anchor settable
    return [
        DemoOut(
            out["dataset_id"], out["rows"], out["coverage_start"], out["coverage_end"], tuple(out["notes"])
        )
    ]


# ----------------------------------------------------------------------------------------------------------- readers
def has_demo_table(con: duckdb.DuckDBPyConnection) -> bool:
    row = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'meta' AND table_name = 'dataset_demo'"
    ).fetchone()
    return bool(row and row[0])


def demo_datasets(con: duckdb.DuckDBPyConnection) -> dict[str, DemoInfo]:
    """Every demo dataset of a snapshot, by id; empty for snapshots older than contract 2.5.0."""
    if not has_demo_table(con):
        return {}
    rows = con.execute(
        f"SELECT dataset_id, generator, generator_version, seed FROM {DEMO_TABLE} ORDER BY dataset_id"
    ).fetchall()
    return {r[0]: DemoInfo(*r) for r in rows}


def demo_info(con: duckdb.DuckDBPyConnection, dataset_id: str) -> DemoInfo | None:
    """The generator behind a demo dataset, or None for a real dataset (and for snapshots older than 2.5.0)."""
    if not has_demo_table(con):
        return None
    row = con.execute(
        f"SELECT dataset_id, generator, generator_version, seed FROM {DEMO_TABLE} WHERE dataset_id = ?",
        [dataset_id],
    ).fetchone()
    return DemoInfo(*row) if row else None


# ------------------------------------------------------------------------------------------------------ owner tests
def check_generator(generator: DemoGenerator, anchor: date = FALLBACK_ANCHOR) -> dict[str, str]:
    """Run one generator into a fresh in-memory snapshot (contract tables and dimensions, no real data) through the
    same stage the builder uses, and return a sha256 per non-empty contract table. Raises if the stage refused the
    generator. Owners assert that two calls give the same fingerprints and that their datasets are present."""
    from xray.warehouse.build.snapshot import _load_dimensions  # the builder imports this module
    from xray.warehouse.contract import contract_tables, create_contract_tables

    con = duckdb.connect(":memory:")
    try:
        con.execute("SET threads = 1")
        con.execute("SET preserve_insertion_order = true")
        create_contract_tables(con)
        _load_dimensions(con)
        _, stats = run(con, [generator], anchor)
        if stats[generator.id]["status"] != "ok":
            raise DemoRuleError(f"{generator.id}: {stats[generator.id]['error']}")
        out = {}
        for table in contract_tables():
            rows = con.execute(f"SELECT * FROM {table} ORDER BY ALL").fetchall()
            if rows:
                out[table] = hashlib.sha256(repr(rows).encode()).hexdigest()
        return out
    finally:
        con.close()
