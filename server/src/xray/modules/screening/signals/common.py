"""Helpers shared by the signals services: honest data context and typed result tables."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Any

from xray.contracts.results import MAX_INLINE_ROWS, ColumnRole, ColumnType, ResultColumn, ResultTable
from xray.core.errors import UnprocessableData
from xray.core.schemas import DataContext, Provenance

REGISTRY_DATASET = "uzex_registry_sample"
LABEL_ORGANIZER = "Tashkilotchi namunasi — fiktiv ma’lumot"
LABEL_SYNTHETIC = "Sun’iy sinov ma’lumoti"
NOTE_WHOLESALE = "Birja (ulgurji) bitimlari: narxlar chakana narx emas."


@dataclass(frozen=True)
class DatasetInfo:
    dataset_id: str
    label: str
    provenance: Provenance
    observation_kind: str
    coverage_start: date | None
    coverage_end: date | None


def dataset_info(con: Any, dataset_id: str) -> DatasetInfo | None:
    row = con.execute(
        "SELECT label, provenance, observation_kind, coverage_start, coverage_end FROM meta.datasets "
        "WHERE dataset_id = ?",
        [dataset_id],
    ).fetchone()
    if row is None:
        return None
    return DatasetInfo(dataset_id, str(row[0]), Provenance(row[1]), str(row[2]), row[3], row[4])


def display_label(info: DatasetInfo) -> str:
    """The label every surface shows (docs/architecture/CONTRACTS.md, data honesty rules)."""
    if info.dataset_id == REGISTRY_DATASET or info.provenance == Provenance.organizer_fictional:
        return LABEL_ORGANIZER
    if info.provenance == Provenance.synthetic_evaluation:
        return LABEL_SYNTHETIC
    return info.label


def data_context(info: DatasetInfo, snapshot_id: str, notes: list[str] | None = None) -> DataContext:
    all_notes = list(notes or [])
    if info.observation_kind == "executed_transactions" and NOTE_WHOLESALE not in all_notes:
        all_notes.insert(0, NOTE_WHOLESALE)
    return DataContext(
        dataset_id=info.dataset_id,
        dataset_label=display_label(info),
        provenance=info.provenance,
        snapshot_id=snapshot_id,
        coverage_start=info.coverage_start,
        coverage_end=info.coverage_end,
        notes=all_notes,
    )


def require_dataset(con: Any, dataset_id: str) -> DatasetInfo:
    """An unknown dataset id is invalid input (422): no provenance or label is ever invented for it."""
    info = dataset_info(con, dataset_id)
    if info is None:
        raise UnprocessableData("Ma’lumotlar to‘plami joriy snapshotda topilmadi.", code="unknown_dataset")
    return info


def col(
    name: str,
    type_: ColumnType,
    role: ColumnRole,
    label_uz: str,
    unit: str | None = None,
    description: str | None = None,
) -> ResultColumn:
    return ResultColumn(
        name=name, type=type_, role=role, label_uz=label_uz, unit=unit, description=description
    )


def clean(value: Any) -> Any:
    """JSON-safe cell: NaN and infinity become null, dates become ISO strings, floats are rounded for display."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return round(value, 6) if math.isfinite(value) else None
    if isinstance(value, date):
        return value.isoformat()
    return value


def table(name: str, title_uz: str, columns: list[ResultColumn], rows: list[list[Any]]) -> ResultTable:
    cleaned = [[clean(v) for v in row] for row in rows]
    return ResultTable(
        name=name,
        title_uz=title_uz,
        columns=columns,
        rows=cleaned[:MAX_INLINE_ROWS],
        row_count=len(cleaned),
        truncated=len(cleaned) > MAX_INLINE_ROWS,
    )
