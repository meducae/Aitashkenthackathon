"""Proof support: re-parse the stored raw documents behind snapshot observations.

A number on a screen is computed from obs.* rows, and each row names the stored document it came from (`_file_id`)
and its record in that document (`_line`). The functions below read those bytes again (object store, committed
reference file or the registry read in place), check them against the sha256 recorded at ingestion and in the
snapshot's inputs, parse them with the same adapter the build used and return the parsed record next to the snapshot
row. A caller (`xray verify`) recomputes a headline number from the parsed records, not from the snapshot.

Public sources are re-parsed record by record and compared field by field. Organizer registry rows (synthetic
evaluation) are derived in SQL from whole deals, so for them the verified raw CSV line is returned, with the same
column allow-list and seller/buyer codes as lineage; INNs never leave this module.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

import duckdb
from sqlalchemy import Connection

from xray.core.errors import ApiError
from xray.core.objectstore import LocalObjectStore
from xray.modules.sources import ingest, service
from xray.modules.sources.adapters import uzex
from xray.modules.sources.adapters.common import FactorRecord, Parsed, PriceRecord
from xray.settings import Settings, get_settings

Q4 = Decimal("0.0001")
REGISTRY_KINDS = ("deals", "contracts", "participants", "brokers", "usd_rates")
PRICE_FIELDS = ("obs_date", "price", "price_type", "unit", "entity_id", "product_id", "spec_label")
FACTOR_FIELDS = ("obs_date", "value", "unit")


@dataclass(frozen=True)
class SourceDocument:
    """The stored raw document a row came from. `sha256` was recomputed from the bytes and matched."""

    file_id: str
    source_id: str
    name: str
    sha256: str
    origin_ref: str | None  # the final URL for fetched documents, the reference path for committed files
    received_at: datetime


@dataclass(frozen=True)
class Reparsed:
    kind: Literal["price", "factor", "registry_line"]
    dataset_id: str
    observation_id: str  # factors: "<factor_id>:<obs_date>"
    line: int | None
    document: SourceDocument | None
    snapshot: dict[str, Any]  # the obs.* row as the snapshot holds it ({} when it is not in the snapshot)
    parsed: dict[str, Any] | None  # the record parsed again from the raw bytes; None when it could not be
    matches: bool  # price/factor: every compared field is equal; registry_line: the verified line was found
    differences: tuple[str, ...] = ()
    error: str | None = None  # not_in_snapshot | not_a_source_file | object_missing | sha256_mismatch |
    #                           registry_dir_missing | record_not_found | ...


@dataclass
class _Loaded:
    document: SourceDocument
    row: ingest.FileRow
    data: bytes
    parsed: Parsed | None = None


@dataclass
class _Documents:
    """Loads, verifies and parses each stored document once."""

    conn: Connection
    con: duckdb.DuckDBPyConnection
    store: LocalObjectStore
    settings: Settings
    _loaded: dict[str, _Loaded | str] = field(default_factory=dict)
    _contracts: dict[str, uzex.ContractInfo] | None = None

    def load(self, file_id: str) -> _Loaded | str:
        if file_id not in self._loaded:
            self._loaded[file_id] = self._load(file_id)
        return self._loaded[file_id]

    def _load(self, file_id: str) -> _Loaded | str:
        try:
            row = ingest.get_file(self.conn, UUID(file_id))
        except (ValueError, ApiError):
            return "not_a_source_file"  # e.g. the base rate, loaded by the regulatory module
        recorded = self.con.execute(
            "SELECT sha256 FROM meta.source_files WHERE file_id = ?", [file_id]
        ).fetchone()
        if recorded is not None and recorded[0] != row.sha256:
            return "sha256_mismatch"
        try:
            data = ingest.read_bytes(row, self.store, self.settings)
        except ApiError as exc:
            return exc.code
        document = SourceDocument(
            str(row.id), row.source_id, row.original_name, row.sha256, row.origin_ref, row.received_at
        )
        return _Loaded(document, row, data)

    def parsed(self, loaded: _Loaded) -> Parsed:
        if loaded.parsed is None:
            contracts = (
                self.contracts() if loaded.row.file_kind in ("monitoring_html", "monitoring_csv") else None
            )
            loaded.parsed = ingest.parse_stored(loaded.row, loaded.data, contracts=contracts)
        return loaded.parsed

    def contracts(self) -> dict[str, uzex.ContractInfo]:
        """The listing pages this snapshot was built with (meta.snapshot inputs), in the same order."""
        if self._contracts is None:
            meta = self.con.execute("SELECT inputs FROM meta.snapshot").fetchone()
            listed = (json.loads(meta[0]) if meta else {}).get("files", {}).get("uzex_contracts", [])
            rows = [ingest.get_file(self.conn, UUID(f["file_id"])) for f in listed]
            self._contracts, _ = ingest.contract_context(rows, self.store, self.settings)
        return self._contracts


def _observation_id(record: PriceRecord, file_id: str) -> str:
    """The id the build gives the record (warehouse.build.observed.write_prices)."""
    return ":".join([*record.key, record.price_type]) if record.key else f"{file_id}:{record.line}"


def _price_fields(record: PriceRecord) -> dict[str, Any]:
    return {
        "obs_date": record.obs_date,
        "price": record.price.quantize(Q4),
        "price_type": record.price_type,
        "unit": record.unit,
        "entity_id": record.entity_id,
        "product_id": record.product_id,
        "spec_label": record.spec_label,
        "raw_value": record.raw_value,
        "published_unit": record.published_unit,
        "source_url": record.source_url,
    }


def _differences(
    snapshot: dict[str, Any], parsed: dict[str, Any], fields: tuple[str, ...]
) -> tuple[str, ...]:
    return tuple(name for name in fields if snapshot.get(name) != parsed.get(name))


def _registry_line(loaded: _Loaded, line: int) -> dict[str, str] | None:
    """Data line `line` (1-based, header excluded) of a verified registry CSV: allow-listed columns, INNs as codes."""
    reader = csv.reader(io.StringIO(loaded.data.decode("utf-8"), newline=""))
    header = next(reader, [])
    for number, values in enumerate(reader, start=1):
        if number == line:
            return service._registry_row(header, tuple(values))
    return None


def reparse_observations(
    conn: Connection,
    con: duckdb.DuckDBPyConnection,
    refs: Iterable[tuple[str, str]],
    *,
    store: LocalObjectStore | None = None,
    settings: Settings | None = None,
) -> list[Reparsed]:
    """Each (dataset_id, observation_id) of obs.price_observations, parsed again from its stored raw document."""
    settings = settings or get_settings()
    docs = _Documents(conn, con, store or LocalObjectStore(settings.objects_dir), settings)
    out: list[Reparsed] = []
    for dataset_id, observation_id in refs:
        cursor = con.execute(
            """SELECT obs_date, price, price_type, unit, entity_id, product_id, spec_label, _file_id, _line
               FROM obs.price_observations WHERE dataset_id = ? AND observation_id = ?""",
            [dataset_id, observation_id],
        )
        row = cursor.fetchone()
        if row is None:
            out.append(
                Reparsed(
                    "price", dataset_id, observation_id, None, None, {}, None, False, (), "not_in_snapshot"
                )
            )
            continue
        snapshot = dict(zip(PRICE_FIELDS, row[:7], strict=True))
        file_id, line = str(row[7]), int(row[8])
        loaded = docs.load(file_id)
        if isinstance(loaded, str):
            out.append(
                Reparsed("price", dataset_id, observation_id, line, None, snapshot, None, False, (), loaded)
            )
            continue
        if loaded.row.file_kind in REGISTRY_KINDS:
            raw = _registry_line(loaded, line)
            out.append(
                Reparsed(
                    "registry_line", dataset_id, observation_id, line, loaded.document, snapshot, raw,
                    raw is not None, (), None if raw is not None else "record_not_found",
                )
            )  # fmt: skip
            continue
        try:
            parsed = docs.parsed(loaded)
        except ApiError as exc:
            out.append(
                Reparsed(
                    "price",
                    dataset_id,
                    observation_id,
                    line,
                    loaded.document,
                    snapshot,
                    None,
                    False,
                    (),
                    exc.code,
                )
            )
            continue
        record = next(
            (r for r in parsed.prices if r.line == line and _observation_id(r, file_id) == observation_id),
            None,
        )
        if record is None:
            out.append(
                Reparsed(
                    "price", dataset_id, observation_id, line, loaded.document, snapshot, None, False, (),
                    "record_not_found",
                )
            )  # fmt: skip
            continue
        fields = _price_fields(record)
        diff = _differences(snapshot, fields, PRICE_FIELDS)
        out.append(
            Reparsed(
                "price", dataset_id, observation_id, line, loaded.document, snapshot, fields, not diff, diff
            )
        )
    return out


def reparse_factors(
    conn: Connection,
    con: duckdb.DuckDBPyConnection,
    refs: Iterable[tuple[str, str, date]],
    *,
    store: LocalObjectStore | None = None,
    settings: Settings | None = None,
) -> list[Reparsed]:
    """Each (dataset_id, factor_id, obs_date) of obs.factor_observations (e.g. the CBU USD/UZS rate), parsed again."""
    settings = settings or get_settings()
    docs = _Documents(conn, con, store or LocalObjectStore(settings.objects_dir), settings)
    out: list[Reparsed] = []
    for dataset_id, factor_id, obs_date in refs:
        observation_id = f"{factor_id}:{obs_date.isoformat()}"
        row = con.execute(
            """SELECT obs_date, value, unit, _file_id, _line FROM obs.factor_observations
               WHERE dataset_id = ? AND factor_id = ? AND obs_date = ?""",
            [dataset_id, factor_id, obs_date],
        ).fetchone()
        if row is None:
            out.append(
                Reparsed(
                    "factor", dataset_id, observation_id, None, None, {}, None, False, (), "not_in_snapshot"
                )
            )
            continue
        snapshot = {"obs_date": row[0], "value": row[1], "unit": row[2]}
        file_id, line = str(row[3]), int(row[4])
        loaded = docs.load(file_id)
        if isinstance(loaded, str):
            out.append(
                Reparsed("factor", dataset_id, observation_id, line, None, snapshot, None, False, (), loaded)
            )
            continue
        try:
            parsed = docs.parsed(loaded)
        except ApiError as exc:
            out.append(
                Reparsed(
                    "factor",
                    dataset_id,
                    observation_id,
                    line,
                    loaded.document,
                    snapshot,
                    None,
                    False,
                    (),
                    exc.code,
                )
            )
            continue
        record: FactorRecord | None = next(
            (
                r
                for r in parsed.factors
                if r.factor_id == factor_id and r.obs_date == obs_date and r.line == line
            ),
            None,
        )
        if record is None:
            out.append(
                Reparsed(
                    "factor", dataset_id, observation_id, line, loaded.document, snapshot, None, False, (),
                    "record_not_found",
                )
            )  # fmt: skip
            continue
        fields = {
            "obs_date": record.obs_date,
            "value": float(record.value),  # the snapshot stores factor values as DOUBLE
            "unit": record.unit,
            "exact_value": record.value,
            "source_url": record.source_url,
        }
        diff = _differences(snapshot, fields, FACTOR_FIELDS)
        out.append(
            Reparsed(
                "factor", dataset_id, observation_id, line, loaded.document, snapshot, fields, not diff, diff
            )
        )
    return out
