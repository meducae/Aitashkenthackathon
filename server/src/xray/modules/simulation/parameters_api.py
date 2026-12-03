"""The parameter registry as served by GET /simulation/parameters: the newest active set, or the built-in defaults
(every value an explicit assumption) when no calibration has produced an active set or when the active set's
calibration is not admissible on the current snapshot (stale or inadmissible: "Joriy kalibrlangan hisob yo‘q",
with the verdict and the set left out, so the simulator can offer to run the calibration)."""

from __future__ import annotations

from typing import Any, Literal

from sqlalchemy import Connection, desc, select

from xray.core.schemas import ApiModel
from xray.db.schema import sim
from xray.modules.simulation.calibration import admissibility
from xray.modules.simulation.calibration.admissibility import Admissibility
from xray.modules.simulation.parameters import DEFAULTS, REGISTRY_VERSION, resolve

NOTE_SKIPPED_UZ = (
    admissibility.EMPTY_STATE_UZ
    + ": faol to‘plam «{name}» — {label}. Joriy snapshotda kalibrlashni qayta ishga tushiring; hozircha barcha "
    "qiymatlar ssenariy farazlari."
)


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
    # the active set's calibration verdict on the current snapshot; when it is not admissible the defaults are
    # served and skipped_parameter_set_id names the active set left out
    calibration_admissibility: Admissibility | None = None
    skipped_parameter_set_id: str | None = None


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
    verdict = (
        admissibility.calibration_admissibility(conn, row["calibration_run_id"])
        if row is not None and row["calibration_run_id"] is not None
        else None
    )
    if row is None or (verdict is not None and verdict.status != "admissible"):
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
            note_uz="Faol kalibrlangan to‘plam yo‘q: barcha qiymatlar ssenariy farazlari."
            if row is None or verdict is None
            else NOTE_SKIPPED_UZ.format(name=row["name"], label=verdict.label_uz),
            calibration_admissibility=verdict,
            skipped_parameter_set_id=str(row["id"]) if row is not None else None,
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
        calibration_admissibility=verdict,
    )
