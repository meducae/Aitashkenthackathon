"""Snapshot build orchestration: inputs, layers, meta, registration and promotion."""

from __future__ import annotations

import hashlib
import importlib
import json
import logging
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any

import duckdb
from sqlalchemy import Engine, func, select, update

from xray.core.db import get_engine
from xray.core.ids import short_id
from xray.core.objectstore import LocalObjectStore, sha256_file
from xray.core.timeutil import tashkent_today, utcnow
from xray.db.schema import ana, src
from xray.modules.sources import ingest, regions
from xray.modules.sources import products as catalog
from xray.modules.sources.adapters.uzex import ContractInfo
from xray.modules.sources.catalog import DEMO_GENERATORS
from xray.settings import REPO_ROOT, Settings, get_settings
from xray.warehouse.build import demo, exchange, observed, quality
from xray.warehouse.build import registry as registry_build
from xray.warehouse.build.profiles import profile_tables
from xray.warehouse.contract import CONTRACT_VERSION, contract_tables, create_contract_tables

log = logging.getLogger(__name__)

# Other modules' snapshot hooks (their own tables and datasets, registered by themselves): inputs gathered from
# PostgreSQL in gather_inputs, written after the observation stages. A hook that fails is reported in the build's
# stats and rolled back; the build goes on without it.
HOOKS: tuple[tuple[str, str], ...] = (
    ("retail", "xray.modules.retail.snapshot"),  # retail_authorized_export (fiscal)
    ("fiscal", "xray.modules.fiscal.snapshot"),  # fiscal_authorized_export, fiscal_receipt_check (fiscal)
    ("intl", "xray.modules.intl.snapshot"),  # the international benchmark sources (intl)
)

PUBLIC_SOURCES = (
    "uzex_monitoring",
    "uzex_weekly_quotes",
    "siat_3780",
    "narxtahlil_districts",
    "narxstat_weekly",
)


@dataclass
class BuildResult:
    snapshot_id: str
    path: str
    bytes: int
    seconds: float
    tables: dict[str, int]
    datasets: list[dict[str, Any]]
    stats: dict[str, Any] = field(default_factory=dict)


def code_version() -> str:
    try:
        version = importlib_metadata.version("xray")
    except importlib_metadata.PackageNotFoundError:
        version = "0"
    git = shutil.which("git")
    if git is None:
        return version
    try:
        sha = subprocess.run(  # noqa: S603 - fixed arguments, git resolved by shutil.which
            [git, "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        sha = ""
    return f"{version}+{sha}" if sha else version


@dataclass
class Inputs:
    files: dict[str, list[ingest.FileRow]]
    decisions: list[tuple[str, str, str | None, Any]]
    monitored: list[tuple[Any, ...]]
    reference_rates: list[tuple[str, Any, date, date | None, str, str | None]]
    decision_watermark: str | None
    # The latest decision per observation-dataset record: (dataset_id, record_id, decision, rule_id, at); quality.py
    observation_decisions: list[tuple[str, str, str, str | None, Any]] = field(default_factory=list)
    hooks: dict[str, Any] = field(default_factory=dict)  # HOOKS' gathered inputs, by name

    def describe(self) -> dict[str, Any]:
        return {
            "files": {
                source: [{"file_id": str(f.id), "name": f.original_name, "sha256": f.sha256} for f in rows]
                for source, rows in sorted(self.files.items())
            },
            "record_decisions": len(self.decisions),
            "observation_decisions": len(self.observation_decisions),
            "record_decision_watermark": self.decision_watermark,
            "monitored_products": len(self.monitored),
            "reference_rates": [
                {"rate_id": r[0], "effective_from": str(r[2]), "sha256": r[5]} for r in self.reference_rates
            ],
            "hooks": {name: _sizes(value) for name, value in sorted(self.hooks.items())},
            "demo": demo.describe(DEMO_GENERATORS, demo.anchor_for(self.files)),
        }


def _sizes(value: Any) -> dict[str, int]:
    """A hook's inputs in the snapshot's input description: the size of each list it gathered."""
    fields = getattr(value, "__dataclass_fields__", {})
    return {
        k: len(getattr(value, k))
        for k in sorted(fields)
        if isinstance(getattr(value, k), (list, tuple, dict))
    }


def gather_inputs(engine: Engine) -> Inputs:
    from xray.modules.regulatory import service as regulatory

    with engine.connect() as conn:
        files: dict[str, list[ingest.FileRow]] = {}
        for row in ingest.ingested_files(conn):
            files.setdefault(row.source_id, []).append(row)
        latest = (
            select(
                src.record_decisions.c.record_id,
                src.record_decisions.c.decision,
                src.record_decisions.c.rule_id,
                src.record_decisions.c.at,
                func.row_number()
                .over(
                    partition_by=src.record_decisions.c.record_id,
                    order_by=(src.record_decisions.c.at.desc(), src.record_decisions.c.id.desc()),
                )
                .label("rn"),
            )
            .where(src.record_decisions.c.dataset_id == registry_build.DATASET)
            .subquery()
        )
        decisions = [
            (r.record_id, r.decision, r.rule_id, r.at)
            for r in conn.execute(select(latest).where(latest.c.rn == 1).order_by(latest.c.record_id))
        ]
        per_record = (
            select(
                src.record_decisions.c.dataset_id,
                src.record_decisions.c.record_id,
                src.record_decisions.c.decision,
                src.record_decisions.c.rule_id,
                src.record_decisions.c.at,
                func.row_number()
                .over(
                    partition_by=(src.record_decisions.c.dataset_id, src.record_decisions.c.record_id),
                    order_by=(src.record_decisions.c.at.desc(), src.record_decisions.c.id.desc()),
                )
                .label("rn"),
            )
            .where(src.record_decisions.c.dataset_id != registry_build.DATASET)
            .subquery()
        )
        observation_decisions = [
            (r.dataset_id, r.record_id, r.decision, r.rule_id, r.at)
            for r in conn.execute(
                select(per_record)
                .where(per_record.c.rn == 1)
                .order_by(per_record.c.dataset_id, per_record.c.record_id)
            )
        ]
        watermark = conn.execute(select(func.max(src.record_decisions.c.at))).scalar()
        monitored = regulatory.monitored_products(conn)
        rates = regulatory.reference_rate_rows(conn)
        conn.rollback()  # reads only; each hook below reads in a transaction of its own
        hooks: dict[str, Any] = {}
        for name, module in HOOKS:
            try:
                hooks[name] = importlib.import_module(module).gather(conn)
            except Exception:  # a hook whose tables or module are not there is left out, never a failed build
                log.warning("snapshot hook %s: inputs not gathered", name, exc_info=True)
            finally:
                conn.rollback()
    return Inputs(
        files,
        decisions,
        monitored,
        rates,
        str(watermark) if watermark else None,
        observation_decisions,
        hooks,
    )


def _contracts_context(
    store: LocalObjectStore, inputs: Inputs, settings: Settings
) -> tuple[dict[str, ContractInfo], dict[str, observed.SourceFile]]:
    """Per contract: the published name and unit from the newest listing page that has it (uzex.uz ContractsSumNew)."""
    info, pages = ingest.contract_context(inputs.files.get("uzex_contracts", []), store, settings)
    parsed_listing = {
        str(row.id): observed.SourceFile(str(row.id), row.original_name, parsed, sha256=row.sha256)
        for row, parsed in pages
    }
    return info, parsed_listing


def _quarantine_notes(files: list[observed.SourceFile]) -> list[str]:
    """One note per quarantined file of a dataset: its name, how many records were held back and why."""
    return [
        f"{ingest.shown_name(f.sha256, f.name)}: {f.parsed.meta['quarantined_records']} ta yozuv kiritilmadi. "
        f"{f.parsed.meta['quarantined']}"
        for f in files
        if "quarantined" in f.parsed.meta
    ]


def _load_dimensions(con: duckdb.DuckDBPyConnection) -> None:
    con.executemany(
        "INSERT INTO norm.regions VALUES (?, ?, ?, ?, ?)",
        [(r.id, r.uz, r.ru, r.uz_cyr, r.iso) for r in regions.REGIONS],
    )
    con.executemany(
        "INSERT INTO norm.products VALUES (?, ?, ?, ?, ?, ?, NULL, NULL)",
        [
            (p.id, p.uz, p.ru, p.uz_cyr, p.tnved, p.group)
            for p in sorted(catalog.PRODUCTS, key=lambda p: p.id)
        ],
    )


def _registry_files(rows: list[ingest.FileRow], settings: Settings) -> list[registry_build.RegistryFile]:
    newest: dict[str, ingest.FileRow] = {}
    for row in rows:  # oldest first: a re-registered file of the same name replaces the earlier one
        newest[row.original_name] = row
    out = []
    for row in newest.values():
        path = ingest.registry_path(row, settings)
        if sha256_file(path) != row.sha256:
            raise ValueError(f"{row.original_name}: the file changed since it was registered (sha256)")
        out.append(registry_build.RegistryFile(str(row.id), row.file_kind, path, row.original_name))
    return out


def _source_file_rows(con: duckdb.DuckDBPyConnection, dataset_id: str, rows: list[ingest.FileRow]) -> None:
    for row in rows:
        con.execute(
            "INSERT OR IGNORE INTO meta.source_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [str(row.id), dataset_id, ingest.shown_name(row.sha256, row.original_name), row.sha256, row.bytes,
             row.row_count or 0,
             json.dumps(row.columns or [], ensure_ascii=False), "utf-8", row.origin_ref],
        )  # fmt: skip
        con.execute(
            "INSERT OR IGNORE INTO meta.source_file_receipts VALUES (?, ?, ?)",
            [str(row.id), row.received_at, row.origin],
        )


def _monitoring_contract_notes(
    con: duckdb.DuckDBPyConnection, d: observed.DatasetOut, stats: dict[str, Any]
) -> None:
    """How monitoring lot prices become series, the conflicts held back, and the mixed-contract check's result."""
    d.notes.append(
        "Monitoring narxi bir lot narxidir. Shartnomaning o‘lchov birligi va loti uzex.uz ro‘yxatida (ContractsSumNew) "
        "e’lon qilingan joyda narx bir birlikka keltiriladi; aks holda u o‘z shartnomasining kalitida, birlik "
        "ko‘rsatilmagan holda qoladi va boshqa shartnomalar bilan bitta qatorga qo‘shilmaydi."
    )
    if stats.get("per_contract_series"):
        d.notes.append(
            f"Alohida shartnoma qatorlari: {stats['per_contract_series']} ta. Bitta sotuvchining bir spetsifikatsiyadagi "
            "bir nechta shartnomasi har biri o‘z qatorida (e’lon qilingan birlikka, masalan so‘m/t ga keltirilgan); "
            "turli shartnomalar narxi bir kunda qo‘shilmaydi va o‘rtachalanmaydi."
        )
    if stats.get("conflicting_price"):
        d.notes.append(
            f"Zid narx: bitta shartnoma, kun va narx turi uchun ikki xil narx — {stats['conflicting_price']} ta kuzatuv "
            "karantinga olindi; ular o‘rtachalanmaydi."
        )
    jumps = observed.mixed_contract_jumps(con, d.dataset_id)
    stats["mixed_contract_jumps"] = len(jumps)
    if jumps:
        d.notes.append(
            f"Tekshiruv: {len(jumps)} ta qatorda ketma-ket ikki kuzatuv turli shartnomalardan va narxi kamida 10 "
            "barobar farq qiladi; bu shartnomalarning loti yoki birligi manbada noto‘g‘ri bo‘lishi mumkin."
        )


def _write_dataset(
    con: duckdb.DuckDBPyConnection, d: observed.DatasetOut, table: str = "obs.price_observations"
) -> None:
    date_col = "obs_date" if table.startswith("obs.") else "deal_date"
    span = con.execute(
        f"SELECT min({date_col}), max({date_col}) FROM {table} WHERE dataset_id = ?", [d.dataset_id]
    ).fetchone()
    assert span is not None
    con.execute(
        "INSERT INTO meta.datasets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [d.dataset_id, d.source_id, d.label, d.data_class, d.observation_kind, span[0], span[1], d.rows,
         json.dumps(d.notes, ensure_ascii=False), d.calendar_id],
    )  # fmt: skip
    observed.write_publication(con, d)


def build_into(
    path: Path,
    inputs: Inputs,
    *,
    snapshot_id: str,
    version: str,
    settings: Settings,
    progress: Callable[[str], None] = lambda _: None,
) -> dict[str, Any]:
    store = LocalObjectStore(settings.objects_dir)
    con = duckdb.connect(str(path))
    stats: dict[str, Any] = {"timings": {}}
    t0 = time.perf_counter()

    def mark(step: str) -> None:
        stats["timings"][step] = round(time.perf_counter() - t0, 2)
        progress(step)

    try:
        con.execute("SET preserve_insertion_order = true")
        con.execute(
            "SET threads = 1"
        )  # floating-point sums in a fixed order: the same inputs give the same bits
        create_contract_tables(con)
        con.execute(
            "INSERT INTO meta.snapshot VALUES (?, ?, ?, ?, ?, ?)",
            [snapshot_id, utcnow(), version, CONTRACT_VERSION, json.dumps(inputs.describe(), ensure_ascii=False),
             json.dumps({"builder": "warehouse.build", "registry_dataset": registry_build.DATASET})],
        )  # fmt: skip
        _load_dimensions(con)
        datasets: list[observed.DatasetOut] = []

        # Organizer registry (synthetic evaluation), when its files are registered.
        reg_rows = inputs.files.get(registry_build.SOURCE, [])
        if reg_rows:
            files = _registry_files(reg_rows, settings)
            stats["registry"] = registry_build.build(
                con, files, inputs.decisions, settings.require_pseudonym_key()
            )
            d = observed.dataset_for(registry_build.SOURCE)
            d.rows = stats["registry"]["reconciliation"]["deals"]
            observed.write_calendar(con, d, "norm.deals", "deal_date")
            _write_dataset(con, d, "norm.deals")
            _source_file_rows(con, d.dataset_id, reg_rows)
            datasets.append(d)
            mark("registry")

        contracts, listing = _contracts_context(store, inputs, settings)
        stats["uzex_contracts"] = {"pages": len(listing), "contracts": len(contracts)}
        for source_id in PUBLIC_SOURCES:
            rows = inputs.files.get(source_id, [])
            if not rows:
                continue
            files_parsed = [
                observed.SourceFile(
                    str(r.id),
                    r.original_name,
                    ingest.parse_stored(r, ingest.read_bytes(r, store, settings), contracts=contracts),
                    sha256=r.sha256,
                )
                for r in rows
            ]
            d = observed.dataset_for(source_id)
            stats[source_id] = observed.write_prices(
                con,
                d,
                observed._newest_wins(files_parsed),
                write_ref=True,
                flag_conflicts=source_id == "uzex_monitoring",
            )
            if source_id == "uzex_monitoring":
                _monitoring_contract_notes(con, d, stats[source_id])
            stats[source_id]["missing"] = observed.write_missing(con, files_parsed)
            if any(r.file_kind in ingest.OPEN_WINDOW_KINDS for r in rows):
                outside = sum(int(f.parsed.meta.get("outside_open_window", "0")) for f in files_parsed)
                stats[source_id]["outside_open_window"] = outside
                d.notes.append(
                    "Monitoring hujjatidan faqat u olingan kundan oldingi "
                    f"{ingest.MONITORING_OPEN_DAYS} kun ichidagi sanalar olinadi: uzex.uz eslatmasiga ko‘ra "
                    "(02.12.2026) so‘nggi 4 hafta ochiq, undan eskisi pulli obuna asosida. "
                    f"Bu snapshotga kiritilmagan eski qatorlar: {outside}; ular fayllarda o‘zgarishsiz saqlangan."
                )
            if d.freq == "day":
                # Per-contract monitoring covers only some sellers: a weekday without a row is missing (weekday_rule).
                observed.write_calendar(con, d, weekdays=source_id == "uzex_monitoring")
                if source_id == "uzex_monitoring":
                    d.notes.append(
                        "Savdo kalendari (weekday_rule): dushanba–juma va kuzatuv e’lon qilingan har qanday boshqa kun "
                        "(ko‘chirilgan ish shanbalari). Bayramlar belgilanmagan: tasdiqlangan birja jadvali saqlanmagan. "
                        "Faqat bitta sotuvchi savdo qilgan shanba boshqa sotuvchi uchun yetishmayotgan savdo kuni "
                        "sanaladi."
                    )
            d.notes.extend(_quarantine_notes(files_parsed))
            _write_dataset(con, d)
            _source_file_rows(con, d.dataset_id, rows)
            datasets.append(d)
        stats["exchange_coverage"] = exchange.write_exchange_coverage(
            con, inputs.files.get("uzex_contracts", []), listing
        )
        mark("public")

        for row in inputs.files.get("price_observation_csv", []):
            parsed = ingest.parse_stored(row, ingest.read_bytes(row, store, settings))
            f = observed.SourceFile(str(row.id), row.original_name, parsed, row.data_class, row.sha256)
            d = observed.upload_dataset(f)
            d.notes.extend(_quarantine_notes([f]))
            stats[d.dataset_id] = observed.write_prices(con, d, observed._newest_wins([f]), write_ref=False)
            observed.write_calendar(con, d, weekdays=True)  # an upload is a sample of sellers (2.3.0)
            _write_dataset(con, d)
            _source_file_rows(con, d.dataset_id, [row])
            datasets.append(d)
        mark("uploads")

        cbu_rows = inputs.files.get("cbu_rates", [])
        if cbu_rows:
            d = observed.dataset_for("cbu_rates")
            files_parsed = [
                observed.SourceFile(
                    str(r.id), r.original_name, ingest.parse_stored(r, ingest.read_bytes(r, store, settings))
                )
                for r in cbu_rows
            ]
            observed.write_factors(con, d, files_parsed)
            _write_dataset(con, d, "obs.factor_observations")
            _source_file_rows(con, d.dataset_id, cbu_rows)
            datasets.append(d)
        until_row = con.execute(
            "SELECT max(d) FROM (SELECT max(obs_date) AS d FROM obs.price_observations "
            "UNION ALL SELECT max(obs_date) FROM obs.factor_observations)"
        ).fetchone()
        until = until_row[0] if until_row and until_row[0] else None
        if until is not None:
            until = min(until, tashkent_today())
        if inputs.reference_rates and until:
            d = observed.dataset_for("cbu_base_rate")
            n, file_id = observed.write_base_rate(con, d, inputs.reference_rates, until)
            if n:
                d.notes.append(
                    "Manba: cbu.uz rasmiy jadvali (reg.reference_rates), sha256 meta.source_files da."
                )
                _write_dataset(con, d, "obs.factor_observations")
                sha = next((r[5] for r in inputs.reference_rates if r[0] == "cbu_base_rate"), None) or ""
                workbook = settings.reference_dir / "regulatory" / "cbu-base-rate.xlsx"
                size = workbook.stat().st_size if workbook.exists() and sha256_file(workbook) == sha else 0
                con.execute(
                    "INSERT INTO meta.source_files VALUES (?, 'cbu_base_rate', 'cbu-base-rate.xlsx', ?, ?, ?, '[]',"
                    " 'binary', ?)",
                    [file_id, sha, size, sum(1 for r in inputs.reference_rates if r[0] == "cbu_base_rate"),
                     next((r[4] for r in inputs.reference_rates if r[0] == "cbu_base_rate"), None)],
                )  # fmt: skip
                datasets.append(d)
        mark("factors")

        if inputs.monitored:
            con.executemany(
                "INSERT INTO obs.monitored_products VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (r[0], str(r[1]), str(r[2]), r[3], r[4], r[5], str(r[6]), r[7], r[8])
                    for r in inputs.monitored
                ],
            )
        stats["hooks"] = _run_hooks(con, inputs, store, settings)
        mark("hooks")
        # Demo datasets (decision 53): labelled synthetic data where real data is missing, after every real stage.
        demo_written, stats["demo"] = demo.run(con, DEMO_GENERATORS, demo.anchor_for(inputs.files))
        datasets.extend(demo_written)
        mark("demo")
        # The review queue (decision 69): decisions, then the guards' feeds, then their open findings.
        stats["quality"] = quality.apply(con, inputs.observation_decisions)
        mark("quality")
        check_classes(con)
        profile_tables(con)
        mark("meta")
        tables = {
            t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]  # type: ignore[index]
            for t in contract_tables()
        }
        tables.update(
            {
                f"raw.{t}": con.execute(f"SELECT count(*) FROM raw.{t}").fetchone()[0]  # type: ignore[index]
                for (t,) in con.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'raw' ORDER BY 1"
                ).fetchall()
            }
        )
        stats["tables"] = tables
        stats["datasets"] = [
            {"dataset_id": d.dataset_id, "class": d.data_class, "rows": d.rows, "calendar_id": d.calendar_id}
            for d in datasets
        ]
        con.execute("CHECKPOINT")
    finally:
        con.close()
    stats["seconds"] = round(time.perf_counter() - t0, 2)
    return stats


def _run_hooks(
    con: duckdb.DuckDBPyConnection, inputs: Inputs, store: LocalObjectStore, settings: Settings
) -> dict[str, Any]:
    """Write each gathered hook in its own transaction; a failure is rolled back and reported."""
    out: dict[str, Any] = {}
    for name, module_name in HOOKS:
        if name not in inputs.hooks:
            out[name] = "not_gathered"
            continue
        module = importlib.import_module(module_name)
        con.execute("BEGIN TRANSACTION")
        try:
            if name == "intl":
                result = module.write(
                    con, inputs.hooks[name], inputs.files, lambda row: ingest.read_bytes(row, store, settings)
                )
            else:
                result = module.write(con, inputs.hooks[name])
        except Exception as exc:
            con.execute("ROLLBACK")
            log.warning("snapshot hook %s failed", name, exc_info=True)
            out[name] = f"failed: {type(exc).__name__}: {exc}"[:300]
            continue
        con.execute("COMMIT")
        out[name] = _hook_stats(result)
    _publish_missing(con)
    return out


def _publish_missing(con: duckdb.DuckDBPyConnection) -> None:
    """Every dataset a hook registered gets its publication row (contract 2.4.0): the hook's own if it wrote one,
    else the class's rule (unknown lag for observed data, none for synthetic)."""
    for dataset_id, source_id, provenance in con.execute(
        "SELECT dataset_id, source_id, provenance FROM meta.datasets "
        "WHERE dataset_id NOT IN (SELECT dataset_id FROM meta.dataset_publication) ORDER BY 1"
    ).fetchall():
        observed.write_publication(
            con, observed.DatasetOut(dataset_id, source_id, "", provenance, "", "day", [])
        )


def _hook_stats(result: Any) -> Any:
    if isinstance(result, list):
        return {getattr(d, "dataset_id", str(i)): getattr(d, "rows", None) for i, d in enumerate(result)}
    if isinstance(result, dict):
        return json.loads(json.dumps(result, default=str))
    fields = getattr(result, "__dataclass_fields__", {})
    return {k: getattr(result, k) for k in fields if isinstance(getattr(result, k), (int, str))} or str(
        result
    )


def check_classes(con: duckdb.DuckDBPyConnection) -> None:
    """One data class per dataset in every observation table, matching meta.datasets (classes never mix)."""
    for table in ("obs.price_observations", "obs.supply_observations", "obs.factor_observations"):
        bad = con.execute(
            f"SELECT dataset_id FROM {table} GROUP BY dataset_id HAVING count(DISTINCT data_class) > 1"
        ).fetchall()
        if bad:
            raise ValueError(f"{table}: mixed data classes in {bad}")
    bad = con.execute(
        "SELECT DISTINCT o.dataset_id FROM obs.price_observations o JOIN meta.datasets d USING (dataset_id) "
        "WHERE o.data_class <> d.provenance"
    ).fetchall()
    if bad:
        raise ValueError(f"data class differs from meta.datasets: {bad}")
    bad = con.execute(
        "SELECT dataset_id, count(*) FROM obs.price_observations WHERE eligible AND price <= 0 GROUP BY 1"
    ).fetchall()
    if bad:
        raise ValueError(f"eligible price observations with price <= 0: {bad}")


def build_snapshot(
    engine: Engine | None = None,
    *,
    created_by: Any = None,
    job_id: Any = None,
    promote: bool = True,
    progress: Callable[[str], None] = lambda _: None,
    settings: Settings | None = None,
) -> BuildResult:
    settings = settings or get_settings()
    engine = engine or get_engine()
    inputs = gather_inputs(engine)
    snapshot_id = short_id("snp")
    version = code_version()
    settings.snapshots_dir.mkdir(parents=True, exist_ok=True)
    path = settings.snapshots_dir / f"{snapshot_id}.duckdb"
    tmp = path.with_suffix(".duckdb.building")  # not .tmp: DuckDB uses <db>.tmp for spilling
    described = inputs.describe()
    inputs_sha = hashlib.sha256(json.dumps(described, sort_keys=True).encode()).hexdigest()
    with engine.begin() as conn:
        conn.execute(
            ana.snapshots.insert().values(
                id=snapshot_id,
                status="building",
                job_id=job_id,
                code_version=version,
                inputs={**described, "inputs_sha256": inputs_sha},
                params={"contract_version": CONTRACT_VERSION},
                created_by=created_by,
            )
        )
    started = time.perf_counter()
    try:
        if tmp.exists():
            tmp.unlink()
        stats = build_into(
            tmp, inputs, snapshot_id=snapshot_id, version=version, settings=settings, progress=progress
        )
        os.replace(tmp, path)
    except Exception as exc:
        if tmp.exists():
            tmp.unlink()
        with engine.begin() as conn:
            conn.execute(
                update(ana.snapshots)
                .where(ana.snapshots.c.id == snapshot_id)
                .values(status="failed", error={"type": type(exc).__name__, "message": str(exc)[:2000]},
                        finished_at=utcnow())
            )  # fmt: skip
        raise
    size = path.stat().st_size
    seconds = round(time.perf_counter() - started, 2)
    with engine.begin() as conn:
        if promote:
            conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        conn.execute(
            update(ana.snapshots)
            .where(ana.snapshots.c.id == snapshot_id)
            .values(
                status="ready",
                path=str(path),
                bytes=size,
                stats=ingest.jsonable({**stats, "seconds_total": seconds}),
                is_current=promote,
                finished_at=utcnow(),
            )
        )
    if promote:
        from xray.warehouse.access import invalidate_cache

        invalidate_cache()
    return BuildResult(
        snapshot_id=snapshot_id,
        path=str(path),
        bytes=size,
        seconds=seconds,
        tables=stats["tables"],
        datasets=stats["datasets"],
        stats=stats,
    )


__all__ = ["BuildResult", "build_snapshot"]
