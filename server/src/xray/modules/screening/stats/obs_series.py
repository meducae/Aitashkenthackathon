"""Price series from the unified observation layer `obs.*` (snapshot contract v2), shared by Market DNA, price
explanation and district-level local markets.

A series is one dataset × entity (or the whole market) × product_key × price_type at one analysis frequency. Price
types are never mixed in one series (`range_min` and `range_max` stay apart, so do `initial_offered` and `executed`).
Only `eligible` observations enter a series.

Frequency rules (directive 04, "Calculate observation frequency explicitly"):
  * the source frequency is `obs.price_observations.freq` (day, week or month);
  * the analysis frequency is never finer than the source frequency: daily behaviour is never inferred from weekly
    or monthly rows;
  * an irregular daily series (fewer than half of the trading days observed) is analysed at week level, then month
    level, and the choice is reported.

Daily grids follow the dataset's trading calendar (`meta.datasets.calendar_id` -> `obs.trading_calendar`): a missing
observation on a trading day is missing, never unchanged, and a non-trading day is not a step. Without a calendar the
grid is Monday to Friday, and results say so.

Data classes (CONTRACTS.md): synthetic and simulated datasets only use their own factors; observed-family datasets use
observed-family factors. The class of an output is `estimated_parameters` only when every input is observed-family."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

import duckdb
import numpy as np

from xray.core.errors import UnprocessableData
from xray.core.schemas import OBSERVED_FAMILY, DataContext, Provenance
from xray.warehouse.asof import KNOWN_KINDS, UNKNOWN_BASIS, available_from_sql

FREQS = ("day", "week", "month")
FREQ_RANK = {"day": 0, "week": 1, "month": 2}
FREQ_LABEL_UZ = {"day": "kun", "week": "hafta", "month": "oy"}
AGGREGATE_ENTITY_TYPES = frozenset(
    {"market_aggregate", "district_aggregate", "city_aggregate", "region_aggregate"}
)
MIN_DAILY_COVERAGE = 0.5  # below this share of trading days observed, a daily series is analysed weekly
MIN_WEEKLY_COVERAGE = 0.5
POSTED_PRICE_TYPES = frozenset({"initial_offered", "listed", "retail_shelf"})
# Published daily bounds (uzex.uz): the source does not say whether they bound deals or offers, and a daily min or
# max also moves with the lot mix, so they are not a seller's posted price.
RANGE_BOUND_PRICE_TYPES = frozenset({"range_min", "range_max"})
TRANSACTION_PRICE_TYPES = frozenset({"executed", "avg_transaction", "weighted_avg", "receipt_line"})
AVERAGE_PRICE_TYPES = frozenset({"average_market", "district_average"})
_EPOCH_MONDAY = date(2000, 1, 3)


# ------------------------------------------------------------------------------------------------ datasets


@dataclass(frozen=True)
class DatasetInfo:
    dataset_id: str
    label: str
    provenance: str
    observation_kind: str
    calendar_id: str | None
    coverage_start: date | None
    coverage_end: date | None
    notes: tuple[str, ...]

    @property
    def observed_family(self) -> bool:
        return self.provenance in OBSERVED_FAMILY


def _notes(raw: Any) -> tuple[str, ...]:
    if raw is None:
        return ()
    value = json.loads(raw) if isinstance(raw, str) else raw
    if isinstance(value, list):
        return tuple(str(v) for v in value)
    if isinstance(value, dict):
        return tuple(f"{k}: {v}" for k, v in value.items())
    return (str(value),)


def dataset_info(con: duckdb.DuckDBPyConnection, dataset_id: str) -> DatasetInfo | None:
    row = con.execute(
        "SELECT dataset_id, label, provenance, observation_kind, calendar_id, coverage_start, coverage_end, notes"
        " FROM meta.datasets WHERE dataset_id = ?",
        [dataset_id],
    ).fetchone()
    if row is None:
        return None
    return DatasetInfo(
        str(row[0]), str(row[1]), str(row[2]), str(row[3]), row[4], row[5], row[6], _notes(row[7])
    )


def require_dataset(con: duckdb.DuckDBPyConnection, dataset_id: str) -> DatasetInfo:
    """An unknown dataset id is invalid input (422 unknown_dataset): no label or class is ever invented."""
    info = dataset_info(con, dataset_id)
    if info is None:
        raise UnprocessableData(
            f"«{dataset_id}» ma’lumotlar to‘plami joriy snapshotda yo‘q.",
            code="unknown_dataset",
            extra={"dataset_id": dataset_id},
        )
    return info


def output_class(input_classes: Iterable[str]) -> Provenance:
    """The class of an estimate: estimated_parameters only when every input is observed-family. A synthetic input
    keeps the output synthetic_evaluation and a simulated input keeps it simulation_output; the two never meet."""
    classes = set(input_classes)
    if Provenance.synthetic_evaluation.value in classes and Provenance.simulation_output.value in classes:
        raise UnprocessableData(
            "Sintetik baholash va simulyatsiya ma’lumotlari bitta tahlilda aralashtirilmaydi.",
            code="mixed_data_classes",
        )
    if Provenance.simulation_output.value in classes:
        return Provenance.simulation_output
    if Provenance.synthetic_evaluation.value in classes:
        return Provenance.synthetic_evaluation
    unknown = classes - OBSERVED_FAMILY
    if unknown:
        raise UnprocessableData(
            f"Kirish ma’lumotlari sinfi baholash uchun yaroqsiz: {', '.join(sorted(unknown))}.",
            code="unsupported_data_class",
        )
    return Provenance.estimated_parameters


def output_context(
    con: duckdb.DuckDBPyConnection, info: DatasetInfo, snapshot_id: str, input_classes: Iterable[str]
) -> DataContext:
    """DataContext of an estimate: the input price dataset, with provenance set to the output class."""
    from xray.modules.screening.stats.common import REGISTRY_SAMPLE, REGISTRY_SAMPLE_LABEL

    classes = {info.provenance, *input_classes}
    built = con.execute("SELECT max(built_at) FROM meta.snapshot").fetchone()
    as_of = built[0] if built else None
    notes = list(info.notes)
    notes.append(f"Kirish ma’lumotlari sinfi: {', '.join(sorted(classes))}.")
    return DataContext(
        dataset_id=info.dataset_id,
        dataset_label=REGISTRY_SAMPLE_LABEL if info.dataset_id == REGISTRY_SAMPLE else info.label,
        provenance=output_class(classes),
        snapshot_id=snapshot_id,
        coverage_start=info.coverage_start,
        coverage_end=info.coverage_end,
        as_of=as_of,
        notes=notes,
    )


def factor_scope(info: DatasetInfo) -> tuple[str, list[Any]]:
    """WHERE clause selecting the factor observations a dataset may use (classes are never mixed)."""
    if info.observed_family:
        marks = ", ".join("?" for _ in OBSERVED_FAMILY)
        return f"data_class IN ({marks})", sorted(OBSERVED_FAMILY)
    return "dataset_id = ? AND data_class = ?", [info.dataset_id, info.provenance]


def price_scope(info: DatasetInfo) -> tuple[str, list[Any]]:
    """WHERE clause selecting other price datasets compatible with `info` (wholesale or retail drivers)."""
    if info.observed_family:
        marks = ", ".join("?" for _ in OBSERVED_FAMILY)
        return f"p.data_class IN ({marks})", sorted(OBSERVED_FAMILY)
    return "p.dataset_id = ? AND p.data_class = ?", [info.dataset_id, info.provenance]


# ------------------------------------------------------------------------------------------------ entities


@dataclass(frozen=True)
class EntityInfo:
    dataset_id: str
    entity_id: str
    entity_type: str
    display_label: str
    owner_id: str | None
    owner_verified: bool
    region_id: str | None
    district: str | None
    real_identity: bool

    @property
    def is_aggregate(self) -> bool:
        return self.entity_type in AGGREGATE_ENTITY_TYPES

    @property
    def competitor_unit(self) -> str:
        """The independent economic unit: the verified owner, otherwise the entity itself (independence assumed)."""
        if self.owner_verified and self.owner_id:
            return f"owner:{self.owner_id}"
        return f"entity:{self.entity_id}"


def has_table(con: duckdb.DuckDBPyConnection, schema: str, name: str) -> bool:
    found = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = ? AND table_name = ?",
        [schema, name],
    ).fetchone()
    return bool(found and found[0])


def has_evidence(con: duckdb.DuckDBPyConnection) -> bool:
    """Whether the snapshot carries obs.observation_evidence (contract 2.4.0): per-row source column, sheet, URL, SOATO
    and documented event, at most one row per (dataset_id, observation_id); a missing row means "not stated"."""
    return has_table(con, "obs", "observation_evidence")


# ------------------------------------------------------------------------------------------------ as-of view

TASHKENT = timezone(timedelta(hours=5))  # no daylight saving time


@dataclass(frozen=True)
class AsOfCut:
    """Rows available by `as_of` (directive 07 scenario 13). xray.warehouse.asof is the one definition: obs_date plus a
    stated or observed lag from meta.dataset_publication, otherwise the end of the observation's own period. A
    snapshot without that table (before contract 2.4.0) reads every lag as unknown, never as zero."""

    as_of: date
    publication: bool  # meta.dataset_publication present

    @classmethod
    def of(cls, con: duckdb.DuckDBPyConnection, as_of: date | None) -> AsOfCut | None:
        return None if as_of is None else cls(as_of, has_table(con, "meta", "dataset_publication"))

    def sql(self, alias: str | None = None) -> tuple[str, str, list[Any]]:
        """(join, clause, params) for a read of obs.price_observations or obs.factor_observations (by `alias`, or
        unaliased: the join is USING (dataset_id), so unqualified scope columns stay unambiguous)."""
        if not self.publication:
            join = (
                " CROSS JOIN (SELECT CAST(NULL AS VARCHAR) AS lag_kind,"
                " CAST(NULL AS INTEGER) AS publication_lag_days) pub"
            )
        elif alias:
            join = f" LEFT JOIN meta.dataset_publication pub ON pub.dataset_id = {alias}.dataset_id"
        else:
            join = " LEFT JOIN meta.dataset_publication pub USING (dataset_id)"
        col = f"{alias}." if alias else ""
        return join, f" AND {available_from_sql(f'{col}obs_date', f'{col}freq', 'pub')} <= ?", [self.as_of]


def publication_lags(
    con: duckdb.DuckDBPyConnection, cut: AsOfCut, dataset_ids: Iterable[str]
) -> dict[str, tuple[int | None, str | None]]:
    """(publication_lag_days, lag_kind) per dataset; a dataset without a row (or a snapshot without the table) is
    (None, None): unknown."""
    datasets = sorted(set(dataset_ids))
    lags: dict[str, tuple[int | None, str | None]] = dict.fromkeys(datasets, (None, None))
    if cut.publication and datasets:
        marks = ", ".join("?" for _ in datasets)
        for d, lag, kind in con.execute(
            "SELECT dataset_id, publication_lag_days, lag_kind FROM meta.dataset_publication"
            f" WHERE dataset_id IN ({marks})",
            datasets,
        ).fetchall():
            lags[str(d)] = (lag, kind)
    return lags


def lag_known(lag: int | None, kind: str | None) -> bool:
    """A stated or observed lag decides availability; otherwise the period end does (warehouse.asof)."""
    return kind in KNOWN_KINDS and lag is not None


def cut_sql(cut: AsOfCut | None, alias: str | None = None) -> tuple[str, str, list[Any]]:
    """The cut's (join, clause, params); empty without a cut, so a read without as_of is unchanged."""
    return ("", "", []) if cut is None else cut.sql(alias)


def as_of_reasons(
    con: duckdb.DuckDBPyConnection, cut: AsOfCut, dataset_ids: Iterable[str], file_ids: Iterable[str]
) -> list[str]:
    """Why a result at `as_of` is a retrospective reconstruction (Uzbek), per dataset and file used: availability decided
    by the period-end fallback or a lower-bound lag (no stated release schedule), or a file received after as_of
    (meta.source_file_receipts; a file without a receipt is unknown and not flagged)."""
    reasons: list[str] = []
    for d, (lag, kind) in publication_lags(con, cut, dataset_ids).items():
        if lag_known(lag, kind):
            continue
        if kind == "lower_bound" and lag is not None:
            reasons.append(f"{d}: nashr kechikishi kamida {lag} kun, davr tugashidan oldin emas")
        else:
            reasons.append(f"{d}: {UNKNOWN_BASIS}")
    files = sorted(set(file_ids))
    if files and has_table(con, "meta", "source_file_receipts"):
        # Received after the end of the as-of day (Tashkent time): not known on that day.
        after = datetime.combine(cut.as_of + timedelta(days=1), time(), tzinfo=TASHKENT)
        marks = ", ".join("?" for _ in files)
        for (file_id,) in con.execute(
            f"SELECT file_id FROM meta.source_file_receipts WHERE file_id IN ({marks}) AND received_at >= ?"
            " ORDER BY 1",
            [*files, after],
        ).fetchall():
            reasons.append(
                f"{file_id} fayli {cut.as_of:%d.%m.%Y} dan keyin olingan: retrospektiv qayta tiklash"
            )
    return reasons


def entities(con: duckdb.DuckDBPyConnection, dataset_id: str) -> dict[str, EntityInfo]:
    rows = con.execute(
        "SELECT dataset_id, entity_id, entity_type, display_label, owner_id, owner_verified, region_id, district,"
        " real_identity FROM obs.entities WHERE dataset_id = ? ORDER BY entity_id",
        [dataset_id],
    ).fetchall()
    return {str(r[1]): EntityInfo(*r) for r in rows}


# ------------------------------------------------------------------------------------------------ grids


@dataclass(frozen=True)
class Grid:
    """Positions of periods on the analysis grid, so gaps show as jumps in the index."""

    freq: str
    basis: str  # trading_calendar:<id> | weekday_grid | calendar_weeks | calendar_months
    trading_days: tuple[date, ...] = ()
    _positions: dict[date, int] = field(default_factory=dict)

    def index(self, periods: Sequence[date]) -> np.ndarray:
        if self.freq == "day":
            if self._positions:
                return np.array([self._positions.get(p, -1) for p in periods], dtype=np.int64)
            # Without a calendar: Mon-Fri. A weekend date is off the grid (-1, counted by callers) rather than given
            # the next Monday's position, which would make two dates share one period.
            days = np.array(periods, dtype="datetime64[D]")
            positions = np.busday_count(np.datetime64(_EPOCH_MONDAY, "D"), days).astype(np.int64)
            return np.where(np.is_busday(days), positions, -1).astype(np.int64)
        if self.freq == "week":
            return np.array([(p - _EPOCH_MONDAY).days // 7 for p in periods], dtype=np.int64)
        return np.array([p.year * 12 + p.month - 1 for p in periods], dtype=np.int64)

    def expected_periods(self, start: date, end: date) -> int:
        """Grid periods between two observed periods (inclusive): the denominator of coverage."""
        if end < start:
            return 0
        if self.freq == "day":
            if self._positions:
                return sum(1 for d in self.trading_days if start <= d <= end)
            return int(np.busday_count(start, end + timedelta(days=1)))
        idx = self.index([start, end])
        return int(idx[1] - idx[0] + 1)


def position_dates(grid: Grid, positions: Sequence[int]) -> list[date]:
    if grid.freq == "month":
        return [date(p // 12, p % 12 + 1, 1) for p in positions]
    if grid.freq == "week":
        return [_EPOCH_MONDAY + timedelta(weeks=int(p)) for p in positions]
    if grid.trading_days:
        return [grid.trading_days[int(p)] for p in positions]
    out = np.busday_offset(
        np.datetime64(_EPOCH_MONDAY, "D"), np.array(positions, dtype=np.int64), roll="forward"
    )
    return [d.astype(date) for d in out]


def grid_for(con: duckdb.DuckDBPyConnection, info: DatasetInfo, freq: str) -> Grid:
    if freq == "day":
        if info.calendar_id:
            rows = con.execute(
                "SELECT cal_date FROM obs.trading_calendar WHERE calendar_id = ? AND is_trading_day ORDER BY 1",
                [info.calendar_id],
            ).fetchall()
            days = tuple(r[0] for r in rows)
            if days:
                return Grid(
                    "day", f"trading_calendar:{info.calendar_id}", days, {d: i for i, d in enumerate(days)}
                )
        return Grid("day", "weekday_grid")
    return Grid(freq, "calendar_weeks" if freq == "week" else "calendar_months")


def period_of(day: date, freq: str) -> date:
    if freq == "week":
        return day - timedelta(days=day.weekday())
    if freq == "month":
        return day.replace(day=1)
    return day


_PERIOD_SQL = {
    "day": "obs_date",
    "week": "date_trunc('week', obs_date)::DATE",
    "month": "date_trunc('month', obs_date)::DATE",
}


# ------------------------------------------------------------------------------------------------ series


@dataclass
class ObsSeries:
    dataset_id: str
    entity_id: str | None  # None: the market series (median over all entities' observations of the period)
    product_key: str
    price_type: str
    freq: str  # analysis frequency
    source_freq: str  # obs.price_observations.freq
    periods: list[date]
    price: np.ndarray  # median eligible price per period (strictly positive)
    n_obs: np.ndarray  # observations per period
    index: np.ndarray  # grid positions
    grid: Grid
    unit_label: str = ""
    dropped_off_grid: int = 0  # observations on non-trading days (left out, reported)

    def __len__(self) -> int:
        return len(self.periods)

    @property
    def log_price(self) -> np.ndarray:
        return np.log(self.price)

    def log_changes(self) -> np.ndarray:
        """Δlog p between adjacent grid periods; NaN at the first period and after a gap (missing is not unchanged)."""
        out = np.full(len(self.price), np.nan)
        if len(self.price) > 1:
            adjacent = np.diff(self.index) == 1
            out[1:] = np.where(adjacent, np.diff(np.log(self.price)), np.nan)
        return out

    @property
    def observations(self) -> int:
        return int(self.n_obs.sum()) if len(self.n_obs) else 0

    def coverage(self) -> float | None:
        if not self.periods:
            return None
        expected = self.grid.expected_periods(self.periods[0], self.periods[-1])
        return len(self.periods) / expected if expected else None

    def on_grid(self, positions: np.ndarray) -> np.ndarray:
        """Δlog p re-indexed onto absolute grid positions (NaN where not valid)."""
        changes = self.log_changes()
        lookup = dict(zip(self.index.tolist(), changes.tolist(), strict=True))
        return np.array([lookup.get(int(p), np.nan) for p in positions], dtype=float)


@dataclass(frozen=True)
class SeriesKey:
    dataset_id: str
    product_key: str
    price_type: str


def price_types(con: duckdb.DuckDBPyConnection, dataset_id: str, product_key: str) -> list[str]:
    rows = con.execute(
        "SELECT DISTINCT price_type FROM obs.price_observations WHERE dataset_id = ? AND product_key = ? AND eligible"
        " ORDER BY 1",
        [dataset_id, product_key],
    ).fetchall()
    return [str(r[0]) for r in rows]


def source_freq(con: duckdb.DuckDBPyConnection, key: SeriesKey) -> str | None:
    """The observation frequency of a series. Mixed frequencies resolve to the coarsest (never finer)."""
    rows = con.execute(
        "SELECT DISTINCT freq FROM obs.price_observations WHERE dataset_id = ? AND product_key = ? AND price_type = ?"
        " AND eligible",
        [key.dataset_id, key.product_key, key.price_type],
    ).fetchall()
    freqs = [str(r[0]) for r in rows if str(r[0]) in FREQ_RANK]
    return max(freqs, key=FREQ_RANK.__getitem__) if freqs else None


def _load(
    con: duckdb.DuckDBPyConnection,
    key: SeriesKey,
    freq: str,
    entity_ids: Sequence[str] | None,
    date_from: date | None,
    date_to: date | None,
    per_entity: bool,
) -> list[tuple[str | None, date, float, int]]:
    clauses = ["dataset_id = ?", "product_key = ?", "price_type = ?", "eligible", "price_value > 0"]
    params: list[Any] = [key.dataset_id, key.product_key, key.price_type]
    if entity_ids is not None:
        if not entity_ids:
            return []
        clauses.append(f"entity_id IN ({', '.join('?' for _ in entity_ids)})")
        params.extend(entity_ids)
    if date_from is not None:
        clauses.append("obs_date >= ?")
        params.append(period_of(date_from, freq))
    if date_to is not None:
        clauses.append("obs_date <= ?")
        params.append(date_to)
    period = _PERIOD_SQL[freq]
    entity = "entity_id" if per_entity else "NULL"
    rows = con.execute(
        f"SELECT {entity}, {period} AS period, median(price_value), count(*) FROM obs.price_observations"
        f" WHERE {' AND '.join(clauses)} GROUP BY 1, 2 ORDER BY 1, 2",
        params,
    ).fetchall()
    return [(None if r[0] is None else str(r[0]), r[1], float(r[2]), int(r[3])) for r in rows]


def _build(
    key: SeriesKey, entity: str | None, freq: str, src: str, grid: Grid, items: list[tuple[date, float, int]]
) -> ObsSeries:
    periods = [i[0] for i in items]
    index = grid.index(periods)
    keep = index >= 0  # observations on non-trading days are left out of a calendar grid
    dropped = int(sum(i[2] for i, k in zip(items, keep, strict=True) if not k))
    items = [i for i, k in zip(items, keep, strict=True) if k]
    return ObsSeries(
        dataset_id=key.dataset_id,
        entity_id=entity,
        product_key=key.product_key,
        price_type=key.price_type,
        freq=freq,
        source_freq=src,
        periods=[i[0] for i in items],
        price=np.array([i[1] for i in items], dtype=float),
        n_obs=np.array([i[2] for i in items], dtype=np.int64),
        index=index[keep],
        grid=grid,
        dropped_off_grid=dropped,
    )


def load_entity_series(
    con: duckdb.DuckDBPyConnection,
    info: DatasetInfo,
    key: SeriesKey,
    freq: str,
    entity_ids: Sequence[str] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, ObsSeries]:
    src = source_freq(con, key) or freq
    grid = grid_for(con, info, freq)
    grouped: dict[str, list[tuple[date, float, int]]] = {}
    for entity, period, value, n in _load(con, key, freq, entity_ids, date_from, date_to, per_entity=True):
        grouped.setdefault(str(entity), []).append((period, value, n))
    return {e: _build(key, e, freq, src, grid, items) for e, items in grouped.items()}


def load_market_series(
    con: duckdb.DuckDBPyConnection,
    info: DatasetInfo,
    key: SeriesKey,
    freq: str,
    date_from: date | None = None,
    date_to: date | None = None,
) -> ObsSeries:
    src = source_freq(con, key) or freq
    grid = grid_for(con, info, freq)
    items = [(p, v, n) for _, p, v, n in _load(con, key, freq, None, date_from, date_to, per_entity=False)]
    return _build(key, None, freq, src, grid, items)


@dataclass(frozen=True)
class FreqChoice:
    freq: str
    source_freq: str
    coverage: float | None
    reason_uz: str


def choose_freq(
    con: duckdb.DuckDBPyConnection,
    info: DatasetInfo,
    key: SeriesKey,
    entity_ids: Sequence[str] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> FreqChoice | None:
    """The finest analysis frequency, not finer than the source, at which the series is observed on at least half of
    the grid periods. None when the series has no eligible observations."""
    src = source_freq(con, key)
    if src is None:
        return None
    candidates = [f for f in FREQS if FREQ_RANK[f] >= FREQ_RANK[src]]
    last: FreqChoice | None = None
    for freq in candidates:
        if entity_ids is not None and len(entity_ids) == 1:
            series = load_entity_series(con, info, key, freq, entity_ids, date_from, date_to).get(
                entity_ids[0]
            )
        else:
            series = load_market_series(con, info, key, freq, date_from, date_to)
        if series is None or not len(series):
            return None
        cov = series.coverage()
        threshold = MIN_DAILY_COVERAGE if freq == "day" else MIN_WEEKLY_COVERAGE
        if freq == src:
            reason = f"Manba chastotasi: {FREQ_LABEL_UZ[src]}; qamrov {_share(cov)}."
        else:
            reason = (
                f"Manba chastotasi {FREQ_LABEL_UZ[src]}, lekin kuzatuvlar davrlarning yarmidan kamini qoplaydi: tahlil "
                f"{FREQ_LABEL_UZ[freq]} medianasi bo‘yicha (qamrov {_share(cov)})."
            )
        last = FreqChoice(freq, src, cov, reason)
        if cov is not None and cov >= threshold:
            return last
    return last


def _share(value: float | None) -> str:
    if value is None or not math.isfinite(value):
        return "noma’lum"
    return f"{100 * value:.0f} %"


def common_positions(series: Iterable[ObsSeries]) -> np.ndarray:
    positions: set[int] = set()
    for s in series:
        positions.update(int(i) for i in s.index)
    return np.array(sorted(positions), dtype=np.int64)


# ------------------------------------------------------------------------------------------------ factors

_FACTOR_PERIOD_SQL = {
    "day": "obs_date",
    "week": "date_trunc('week', obs_date)::DATE",
    "month": "date_trunc('month', obs_date)::DATE",
    "quarter": "date_trunc('quarter', obs_date)::DATE",
}


@dataclass(frozen=True)
class FactorLevels:
    factor_id: str
    levels: dict[date, float]  # period -> median factor value in the period
    datasets: tuple[tuple[str, str], ...]  # (dataset_id, data_class) actually used, for lineage
    unit: str | None
    n_obs: int


def factor_levels(
    con: duckdb.DuckDBPyConnection, info: DatasetInfo, factor_id: str, freq: str
) -> FactorLevels:
    """Period medians of a factor from the datasets this price dataset may use (classes never mixed). Daily periods
    keep weekdays only, so a weekend value never collides with the next Monday on a weekday grid."""
    where, params = factor_scope(info)
    period = _FACTOR_PERIOD_SQL[freq]
    weekday = " AND dayofweek(obs_date) BETWEEN 1 AND 5" if freq == "day" else ""
    rows = con.execute(
        f"SELECT {period} AS p, median(value), count(*) FROM obs.factor_observations"
        f" WHERE {where} AND factor_id = ? AND value > 0{weekday} GROUP BY 1 ORDER BY 1",
        [*params, factor_id],
    ).fetchall()
    meta = con.execute(
        f"SELECT DISTINCT dataset_id, data_class, unit FROM obs.factor_observations WHERE {where} AND factor_id = ?"
        " ORDER BY 1",
        [*params, factor_id],
    ).fetchall()
    return FactorLevels(
        factor_id=factor_id,
        levels={r[0]: float(r[1]) for r in rows},
        datasets=tuple((str(m[0]), str(m[1])) for m in meta),
        unit=str(meta[0][2]) if meta else None,
        n_obs=int(sum(int(r[2]) for r in rows)),
    )


def changes_on_grid(levels: dict[int, float], positions: np.ndarray) -> np.ndarray:
    """Δlog of a level map (grid position -> level) at each position; NaN unless both t and t−1 exist."""
    out = np.full(positions.size, np.nan)
    for i, pos in enumerate(positions.tolist()):
        a, b = levels.get(pos - 1), levels.get(pos)
        if a and b and a > 0 and b > 0:
            out[i] = math.log(b / a)
    return out
