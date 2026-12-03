"""Is a calibration still backed by the current snapshot? (decision 13 on stored runs and parameter sets)

A calibration cites a source when one of its targets produced a number from it (status ok): the calibration-window and
validation-window targets and the observed price levels. When the calibration runs, every cited target is pinned per
dataset and file: the file's sha256 (meta.source_files; the file id when the snapshot records no sha256) and the number
of rows of that file the target's own selection read in its window. Against the current snapshot, with the same
selection:

  inadmissible  a cited dataset has no rows in its target's window: it left the build (quarantine, the window rule)
  stale         every cited dataset has rows, but not the pinned ones (another file or sha256, rows added or removed),
                or the calibration recorded no pins: "eskirgan kalibrlash", shown only with that label, never as the
                showcase or the public teaser
  admissible    every pin is the same; a calibration made on the current snapshot itself is admissible as it is

A calibration that kept data-derived estimates of the previous active set is no better than the calibration that made
them: its verdict is the worse of the two. A verdict is cached per (calibration run, current snapshot): both are
immutable. The trading calendar the exchange target reads is a calendar, not an observed source, and is not pinned."""

from __future__ import annotations

import threading
from collections.abc import Iterable
from datetime import date
from typing import Any, Literal
from uuid import UUID

import duckdb
from sqlalchemy import Connection, select

from xray.core.errors import ServiceUnavailable
from xray.core.schemas import ApiModel
from xray.db.schema import ana, sim
from xray.modules.simulation.calibration.targets import DISTRICT_TARGETS, OBSERVED
from xray.warehouse.access import open_snapshot

Status = Literal["admissible", "stale", "inadmissible"]
RANK: dict[str, int] = {"admissible": 0, "stale": 1, "inadmissible": 2}
LABELS_UZ: dict[str, str] = {
    "admissible": "Kalibrlash manbalari joriy snapshotda o‘zgarmagan",
    "stale": "Eskirgan kalibrlash: manba qatorlari joriy snapshotda o‘zgargan",
    "inadmissible": "Kalibrlash manbalari joriy snapshotda yo‘q: hisob kalibrlangan sifatida ko‘rsatilmaydi",
}
EMPTY_STATE_UZ = "Joriy kalibrlangan hisob yo‘q"
NO_SNAPSHOT_UZ = "Joriy tahliliy snapshot yo‘q: kalibrlash manbalarini tekshirib bo‘lmaydi"
UNREADABLE_SNAPSHOT_UZ = (
    "Joriy tahliliy snapshot faylini o‘qib bo‘lmadi: kalibrlash manbalarini tekshirib bo‘lmaydi"
)
REASONS_UZ: dict[str, str] = {
    "missing": "{target}: {dataset} — {start} … {end} oynasida joriy snapshotda qator yo‘q",
    "changed": "{target}: {dataset} — {start} … {end} oynasidagi fayllar yoki qatorlar o‘zgargan ({then} → {now} qator)",
    "unpinned": "{target}: {dataset} — kalibrlashda fayl versiyalari qayd etilmagan, joriy qatorlar bilan solishtirib "
    "bo‘lmaydi ({now} qator)",
}
DATA_DERIVED = ("estimated_from_data", "directly_observed")

# the rows each target reads (targets.py): price types and frequency in obs.price_observations, or the factor
PRICE_SELECTIONS: dict[str, tuple[tuple[str, ...], str]] = {
    "monthly_price_growth": (("average_market",), "month"),
    "seasonal_amplitude": (("average_market",), "month"),
    "exchange_daily_moves": (("range_min", "range_max"), "day"),
    "district_dispersion": (("district_average",), "week"),
    "district_level": (("district_average",), "week"),
}
FACTOR_SELECTIONS: dict[str, str] = {"usd_uzs_path": "usd_uzs"}
LEVEL_PREFIX = "price_level:"
CACHE_LIMIT = 512


class TargetCheck(ApiModel):
    calibration_run_id: str
    target: str
    dataset_id: str
    window_start: str
    window_end: str
    status: Literal["missing", "changed", "unpinned"]
    rows_then: int | None
    rows_now: int
    reason_uz: str


class Admissibility(ApiModel):
    status: Status
    sources_admissible: bool
    label_uz: str
    calibration_run_id: str
    calibration_snapshot_id: str | None
    current_snapshot_id: str | None
    targets_checked: int
    problems: list[TargetCheck]
    note_uz: str | None = None


def data_derived(record: dict[str, Any]) -> bool:
    """Estimated from a dataset (direct estimates, simulated moments, observed price levels), as opposed to a
    registry default, a stated assumption or a research value."""
    return record["identifiability"] in DATA_DERIVED or record.get("calibration_date") is not None


def _in(values: Iterable[str]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def selection(record: dict[str, Any], dataset_id: str) -> tuple[str, str, list[Any]] | None:
    """(table, WHERE over alias o, parameters) of the rows a target record read from one dataset in its window, or
    None for a target this module has no selection for (reported as unpinned, never passed as admissible)."""
    name = str(record["name"])
    window = record["window"]
    params: list[Any] = [dataset_id, date.fromisoformat(window["start"]), date.fromisoformat(window["end"])]
    common = f"o.dataset_id = ? AND o.obs_date BETWEEN ? AND ? AND o.data_class IN ({_in(OBSERVED)})"
    if name in FACTOR_SELECTIONS:
        return "obs.factor_observations", common + " AND o.factor_id = ?", [*params, FACTOR_SELECTIONS[name]]
    extra, extra_params = "", []
    types: tuple[str, ...]
    if name.startswith(LEVEL_PREFIX):
        types, freq = ("average_market",), "month"
        extra, extra_params = " AND o.product_key = ?", [name[len(LEVEL_PREFIX) :]]
    elif name in PRICE_SELECTIONS:
        types, freq = PRICE_SELECTIONS[name]
        region = (record.get("extra") or {}).get("region_id") if name in DISTRICT_TARGETS else None
        if region:  # one region's districts (targets._district_frame)
            extra, extra_params = " AND o.region_id = ?", [region]
    else:
        return None
    where = (
        common + f" AND o.price_type IN ({_in(types)}) AND o.freq = ? AND o.eligible AND o.price_value > 0"
    )
    return "obs.price_observations", where + extra, [*params, freq, *extra_params]


def source_pins(con: Any, record: dict[str, Any]) -> list[dict[str, Any]]:
    """Per dataset and file: the file's sha256 (None when the snapshot records none) and the rows read in the window."""
    pins: list[dict[str, Any]] = []
    for dataset_id in record.get("dataset_ids") or []:
        chosen = selection(record, str(dataset_id))
        if chosen is None:
            continue
        table, where, params = chosen
        rows = con.execute(
            f"""SELECT CAST(o._file_id AS VARCHAR), any_value(f.sha256), count(*)
                FROM {table} o LEFT JOIN meta.source_files f ON f.file_id = o._file_id
                WHERE {where} GROUP BY 1 ORDER BY 1""",
            params,
        ).fetchall()
        pins += [
            {"dataset_id": str(dataset_id), "file_id": fid, "sha256": sha, "rows": int(n)}
            for fid, sha, n in rows
        ]
    return pins


def _is_cited(record: dict[str, Any]) -> bool:
    return record.get("status") == "ok" and bool(record.get("dataset_ids"))


def cited(targets: dict[str, Any]) -> list[dict[str, Any]]:
    """The target records of a calibration that produced a number from observed rows."""
    return [
        r for part in ("calibration", "validation", "levels") for r in targets.get(part) or [] if _is_cited(r)
    ]


def with_pins(con: Any, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Target records as a calibration stores them: a cited one carries its pins."""
    return [r | {"pins": source_pins(con, r)} if _is_cited(r) else r for r in records]


def _key(pin: dict[str, Any]) -> tuple[str, str, int]:
    return (str(pin["dataset_id"]), str(pin["sha256"] or f"file:{pin['file_id']}"), int(pin["rows"]))


def compare(con: Any, run_id: str, record: dict[str, Any]) -> list[TargetCheck]:
    """The problems of one cited target against the snapshot open on `con` (empty: its pins hold)."""
    now = source_pins(con, record)
    then = record.get("pins")
    window = record["window"]
    problems: list[TargetCheck] = []
    for dataset_id in map(str, record["dataset_ids"]):
        now_ds = [p for p in now if p["dataset_id"] == dataset_id]
        then_ds = None if then is None else [p for p in then if p["dataset_id"] == dataset_id]
        rows_now = sum(int(p["rows"]) for p in now_ds)
        rows_then = None if then_ds is None else sum(int(p["rows"]) for p in then_ds)
        status: Literal["missing", "changed", "unpinned"]
        checkable = selection(record, dataset_id) is not None
        if checkable and rows_now == 0:
            status = "missing"
        elif not checkable or then_ds is None:
            status = "unpinned"
        elif sorted(map(_key, now_ds)) != sorted(map(_key, then_ds)):
            status = "changed"
        else:
            continue
        problems.append(
            TargetCheck(
                calibration_run_id=run_id,
                target=str(record["name"]),
                dataset_id=dataset_id,
                window_start=window["start"],
                window_end=window["end"],
                status=status,
                rows_then=rows_then,
                rows_now=rows_now,
                reason_uz=REASONS_UZ[status].format(
                    target=record["name"],
                    dataset=dataset_id,
                    start=window["start"],
                    end=window["end"],
                    then=rows_then,
                    now=rows_now,
                ),
            )
        )
    return problems


def current_snapshot(conn: Connection) -> tuple[str, str] | None:
    """The current ready snapshot (id, path), read from the database (no process cache)."""
    t = ana.snapshots
    row = conn.execute(select(t.c.id, t.c.path).where(t.c.is_current, t.c.status == "ready")).first()
    return (str(row.id), str(row.path)) if row is not None and row.path else None


_cache: dict[tuple[str, str | None], Admissibility] = {}
_lock = threading.Lock()


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def _inherited_from(conn: Connection, row: Any) -> str | None:
    """The calibration whose data-derived estimates this calibration's best set kept, if any."""
    if row.input_parameter_set_id is None or row.output_parameter_set_id is None:
        return None
    ps = sim.parameter_sets
    records = conn.execute(select(ps.c.parameters).where(ps.c.id == row.output_parameter_set_id)).scalar()
    if not any(
        (r.get("origin") or {}).get("status") == "inherited" and data_derived(r) for r in records or []
    ):
        return None
    parent = conn.execute(
        select(ps.c.calibration_run_id).where(ps.c.id == row.input_parameter_set_id)
    ).scalar()
    return str(parent) if parent is not None else None


def _check(
    conn: Connection, run_id: str, current: tuple[str, str] | None, seen: frozenset[str]
) -> Admissibility:
    key = (run_id, current[0] if current else None)
    with _lock:
        hit = _cache.get(key)
    if hit is not None:
        return hit
    t = sim.calibration_runs
    row = conn.execute(
        select(t.c.status, t.c.targets, t.c.input_parameter_set_id, t.c.output_parameter_set_id).where(
            t.c.id == UUID(run_id)
        )
    ).first()
    targets = dict(row.targets or {}) if row is not None else {}
    records = cited(targets)
    problems: list[TargetCheck] = []
    note = None
    status: Status = "admissible"
    if current is None:
        status, note = "inadmissible", NO_SNAPSHOT_UZ
    elif targets.get("snapshot_id") != current[0]:
        try:  # a current snapshot whose file is gone or unreadable: nothing can be confirmed
            con = open_snapshot(*current)
            try:
                for record in records:
                    problems += compare(con, run_id, record)
            finally:
                con.close()
        except (ServiceUnavailable, duckdb.Error):
            status, note = "inadmissible", UNREADABLE_SNAPSHOT_UZ
        if problems:
            status = "inadmissible" if any(p.status == "missing" for p in problems) else "stale"
    parent = _inherited_from(conn, row) if row is not None else None
    if parent is not None and parent not in seen and parent != run_id:
        inherited = _check(conn, parent, current, seen | {run_id})
        problems += inherited.problems
        if RANK[inherited.status] > RANK[status]:
            status = inherited.status
        note = note or inherited.note_uz
    verdict = Admissibility(
        status=status,
        sources_admissible=status == "admissible",
        label_uz=LABELS_UZ[status],
        calibration_run_id=run_id,
        calibration_snapshot_id=targets.get("snapshot_id"),
        current_snapshot_id=current[0] if current else None,
        targets_checked=len(records),
        problems=problems,
        note_uz=note,
    )
    # a finished calibration's targets never change again; an unreadable snapshot file may be restored
    if row is not None and row.status == "succeeded" and note != UNREADABLE_SNAPSHOT_UZ:
        with _lock:
            if len(_cache) >= CACHE_LIMIT:
                _cache.clear()
            _cache[key] = verdict
    return verdict


def calibration_admissibility(conn: Connection, calibration_run_id: UUID | str) -> Admissibility:
    return _check(conn, str(calibration_run_id), current_snapshot(conn), frozenset())


def by_parameter_set(conn: Connection, set_ids: Iterable[UUID] | None = None) -> dict[UUID, Admissibility]:
    """Parameter set id -> the verdict on the calibration that made it (sets not made by a calibration are absent).
    Without set_ids: every calibrated set."""
    ps = sim.parameter_sets
    query = select(ps.c.id, ps.c.calibration_run_id).where(ps.c.calibration_run_id.is_not(None))
    if set_ids is not None:
        ids = list(set_ids)
        if not ids:
            return {}
        query = query.where(ps.c.id.in_(ids))
    current = current_snapshot(conn)
    verdicts: dict[str, Admissibility] = {}
    out: dict[UUID, Admissibility] = {}
    for set_id, calibration_run_id in conn.execute(query).all():
        cid = str(calibration_run_id)
        if cid not in verdicts:
            verdicts[cid] = _check(conn, cid, current, frozenset())
        out[set_id] = verdicts[cid]
    return out


def admissible_parameter_set_ids(conn: Connection) -> list[UUID]:
    """Parameter sets made by a calibration that is admissible on the current snapshot: what `calibrated` listings,
    the showcase lookup and the public teaser may present (`parameter_set_id IN (...)`)."""
    return [set_id for set_id, verdict in by_parameter_set(conn).items() if verdict.status == "admissible"]
