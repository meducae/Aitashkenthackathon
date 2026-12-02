"""The parameter registry as served by GET /simulation/parameters: the newest active set, or the built-in defaults
(every value an explicit assumption) when no calibration has produced an active set."""

from __future__ import annotations

from typing import Any, Literal

from sqlalchemy import Connection, desc, select

from xray.core.schemas import ApiModel
from xray.db.schema import sim
from xray.modules.simulation.parameters import DEFAULTS, REGISTRY_VERSION, resolve


class ParameterSetOut(ApiModel):
    id: str | None
    name: str
    version: int | None
    status: str
    registry_version: str
    calibration_run_id: str | None
    parameters: list[dict[str, Any]]
    counts: dict[str, int]  # identifiability class -> number of parameters
    data_class: Literal["estimated_parameters"] = "estimated_parameters"
    note_uz: str


def _counts(records: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in records:
        out[r["identifiability"]] = out.get(r["identifiability"], 0) + 1
    return out


def current_parameters(conn: Connection) -> ParameterSetOut:
    t = sim.parameter_sets
    row = (
        conn.execute(select(t).where(t.c.status == "active").order_by(desc(t.c.created_at)).limit(1))
        .mappings()
        .first()
    )
    if row is None:
        records = [p.record() for p in DEFAULTS]
        return ParameterSetOut(
            id=None,
            name="Boshlang‘ich ro‘yxat",
            version=None,
            status="defaults",
            registry_version=REGISTRY_VERSION,
            calibration_run_id=None,
            parameters=records,
            counts=_counts(records),
            note_uz="Faol kalibrlangan to‘plam yo‘q: barcha qiymatlar ssenariy farazlari.",
        )
    resolved = resolve(list(row["parameters"]), str(row["id"]))
    records = list(resolved.records)
    return ParameterSetOut(
        id=str(row["id"]),
        name=row["name"],
        version=row["version"],
        status=row["status"],
        registry_version=REGISTRY_VERSION,
        calibration_run_id=str(row["calibration_run_id"]) if row["calibration_run_id"] else None,
        parameters=records,
        counts=_counts(records),
        note_uz="Kalibrlangan to‘plam: har bir parametrning manbasi va aniqlanuvchanligi ko‘rsatilgan.",
    )
