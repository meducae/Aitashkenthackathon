"""Market DNA estimation from the observation layer (directive 04, market_dna_engine).

Profile unit: independent owner × entity × comparable product (product_key) × geography × window, for one price type.
Every parameter carries its provenance and a status:
  observed          a direct statistic of the observations (counts, shares, medians of observed changes)
  estimated         a model-based quantity (regression, change points, bootstrap intervals, implied durations)
  not_identifiable  the data do not support it; value is null and note_uz gives the exact reason
`assumed_for_simulation` is never produced here: only the simulation lab assumes values.

Guards (methodology: docs/methodology/DNA_AND_EXPLANATION.md):
  * aggregate entities (market, city, district averages) get aggregate profiles; their parameters never describe an
    enterprise, and rigidity, chain and seller-competition parameters are not identifiable for them;
  * rigidity is estimated only from a non-aggregate entity's posted prices at the series' own frequency (never daily
    rigidity from weekly or monthly rows);
  * benchmarks and competitor counts work at the level of independent units: entities with the same verified owner
    are one competitor, and an entity is never in its own benchmark;
  * drivers come from data of a compatible class only (see stats.obs_series)."""

from __future__ import annotations

import hashlib
import math
import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import duckdb
import numpy as np

from xray.core.schemas import Provenance
from xray.modules.market_dna.labels import PARAMETER_LABELS
from xray.modules.screening.stats import drivers as dl
from xray.modules.screening.stats import robust
from xray.modules.screening.stats.obs_series import (
    AGGREGATE_ENTITY_TYPES,
    FREQ_LABEL_UZ,
    POSTED_PRICE_TYPES,
    RANGE_BOUND_PRICE_TYPES,
    TRANSACTION_PRICE_TYPES,
    DatasetInfo,
    EntityInfo,
    ObsSeries,
    SeriesKey,
    changes_on_grid,
    choose_freq,
    factor_levels,
    load_entity_series,
    output_class,
    price_scope,
)

MODEL_VERSION = "market_dna/1.1.0"
CHANGE_TOL = 1e-6  # |Δlog p| above this is a price change (stored prices are exact to the cent)
MIN_INTERVALS = 10
MIN_COMMON = 8
MIN_OVERLAP = 20
MIN_SEGMENT = 8
MIN_CHANGES = 5  # shares and durations built from changes need at least this many

# Directive 14 §11: each parameter's required sample, as the gates below apply it: the minimum and what it counts. The
# API states it with every parameter (service._parameter), stored profiles included. Counts and coverage describe
# what was observed and need no minimum (NO_MINIMUM).
_INTERVALS = "yaroqli ketma-ket interval"
_CHANGES = "narx o‘zgarishi"
_ROWS = "model qatori (yaroqli o‘zgarish)"
MIN_SAMPLE: dict[str, tuple[int, str]] = {
    "price_change_frequency": (MIN_INTERVALS, _INTERVALS),
    "bound_change_frequency": (MIN_INTERVALS, _INTERVALS),
    "median_positive_change": (MIN_INTERVALS, _INTERVALS),
    "median_negative_change": (MIN_INTERVALS, _INTERVALS),
    "volatility": (MIN_INTERVALS, _INTERVALS),
    "upward_episodes": (MIN_INTERVALS, _INTERVALS),
    "structural_change_frequency": (2 * MIN_SEGMENT, "davr"),
    "price_level_dispersion": (MIN_INTERVALS, "davr"),
    "level_vs_benchmark": (MIN_COMMON, "kamida 2 mustaqil birlik bilan umumiy davr"),
    "implied_price_duration": (MIN_INTERVALS, _INTERVALS),
    "small_change_share": (MIN_CHANGES, _CHANGES),
    "round_price_share": (MIN_INTERVALS, _INTERVALS),
    "median_unchanged_duration": (MIN_CHANGES, _CHANGES),
    "fx_long_run": (dl.MIN_ROWS, _ROWS),
    "fx_response_lag": (dl.MIN_ROWS, _ROWS),
    "fx_asymmetry": (dl.MIN_ROWS, _ROWS),
    "wholesale_long_run": (dl.MIN_ROWS, _ROWS),
    "wholesale_response_lag": (dl.MIN_ROWS, _ROWS),
    "wholesale_asymmetry": (dl.MIN_ROWS, _ROWS),
    "residual_similarity": (MIN_OVERLAP, "har bir raqobatchi bilan umumiy interval (kamida 2 raqobatchi)"),
    "lead_lag": (MIN_OVERLAP, "benchmark bilan umumiy interval"),
    "dispersion_change": (2 * MIN_COMMON, "kamida 3 birlik kuzatilgan davr"),
    "branch_deviation": (MIN_COMMON, "egasining boshqa birliklari bilan umumiy davr"),
    "centralized_change_share": (MIN_CHANGES, _CHANGES),
    "local_relative_position": (MIN_COMMON, "hududdagi kamida 2 mustaqil birlik bilan umumiy davr"),
}
NO_MINIMUM = frozenset(
    {"observation_coverage", "independent_competitors", "same_owner_entities", "local_competitors_observed"}
)
BOOTSTRAP_DRAWS = 499
WHOLESALE_PRIORITY = (
    "executed",
    "weighted_avg",
    "avg_transaction",
    "range_min",
    "range_max",
    "initial_offered",
    "exchange_quote",  # contract 2.3.0: weekly product-level quotation; offer vs transaction not stated by the source
)
COMPONENTS = ("price_behavior", "sensitivity", "pass_through", "rigidity", "competition", "chain", "local")


def not_posted_note(price_type: str) -> str:
    """Why a price type is not read as a seller's own posted price (rigidity needs posted prices)."""
    if price_type in TRANSACTION_PRICE_TYPES:
        return "Davr medianasi bitim narxlaridan: sotuvchi e’lon qilgan narx emas."
    if price_type == "exchange_quote":
        return "Birja kotirovkasi: manba taklif yoki bitim narxi ekanini ko‘rsatmaydi; sotuvchi e’lon qilgan narx emas."
    if price_type in RANGE_BOUND_PRICE_TYPES:
        return (
            "E’lon qilingan kunlik chegara (minimal yoki maksimal narx): manba bitim yoki taklif chegarasi ekanini "
            "ko‘rsatmaydi va chegara lotlar tarkibi o‘zgarganda ham siljiydi; sotuvchi e’lon qilgan narx emas."
        )
    return f"«{price_type}» narx turi sotuvchi e’lon qilgan narx deb tasdiqlanmagan."


@dataclass
class Param:
    parameter_id: str
    component: str
    label_uz: str
    value: float | None
    unit: str | None
    method: str
    source_dataset: str
    period_start: date | None
    period_end: date | None
    n_obs: int
    coverage: float | None
    uncertainty: dict[str, Any] | None
    validation: dict[str, Any] | None
    model_version: str
    status: str
    note_uz: str | None = None


@dataclass
class ProfileDraft:
    entity: EntityInfo
    dataset: DatasetInfo
    product_key: str
    price_type: str
    market_type: str
    profile_type: str
    observation_freq: str
    window_start: date
    window_end: date
    input_datasets: list[dict[str, Any]]
    data_class: Provenance
    parameters: list[Param] = field(default_factory=list)

    @property
    def missing_components(self) -> list[str]:
        out = []
        for component in COMPONENTS:
            params = [p for p in self.parameters if p.component == component]
            if not params or all(p.status == "not_identifiable" for p in params):
                out.append(component)
        return out


def _num(value: float | None, digits: int = 8) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), digits)


def _finite(values: dict[str, Any] | None) -> dict[str, Any] | None:
    """Stored JSON is strict: a non-finite number becomes null (not evaluable), at any depth."""

    def clean(v: Any) -> Any:
        if isinstance(v, float):
            return v if math.isfinite(v) else None
        if isinstance(v, dict):
            return {k: clean(x) for k, x in v.items()}
        if isinstance(v, list | tuple):
            return [clean(x) for x in v]
        return v

    return None if values is None else clean(values)


def _pct(log_value: float) -> float:
    return 100.0 * math.expm1(log_value)


def _seed(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:12], 16)


def block_bootstrap_median(values: np.ndarray, seed: int, level: float = 0.95) -> tuple[float, float, float]:
    """Moving-block bootstrap of a median (block length ≈ n^(1/3)) for autocorrelated period values."""
    n = values.size
    block = max(1, round(n ** (1 / 3)))
    rng = np.random.default_rng(seed)
    starts_max = n - block + 1
    draws = np.empty(BOOTSTRAP_DRAWS)
    for b in range(BOOTSTRAP_DRAWS):
        starts = rng.integers(0, starts_max, size=math.ceil(n / block))
        sample = np.concatenate([values[s : s + block] for s in starts])[:n]
        draws[b] = np.median(sample)
    alpha = (1 - level) / 2
    return (
        float(np.std(draws, ddof=1)),
        float(np.quantile(draws, alpha)),
        float(np.quantile(draws, 1 - alpha)),
    )


def wilson(successes: int, n: int, z: float = dl.Z95) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def change_positions(series: ObsSeries) -> tuple[np.ndarray, np.ndarray]:
    """(valid interval mask, change mask) over the series' periods (first period: no interval)."""
    changes = series.log_changes()
    valid = np.isfinite(changes)
    changed = valid & (np.abs(np.nan_to_num(changes)) > CHANGE_TOL)
    return valid, changed


def unchanged_spells(series: ObsSeries) -> tuple[list[int], list[int]]:
    """Spells of an unchanged price that start at an observed change: (completed durations, censored durations).

    A completed spell ends at the next change with every interval between valid; its duration is the grid periods
    between the two changes. A spell cut by a gap or the window end is right-censored at the periods it was seen
    unchanged (the price lasted longer than that). Spells that start before the window or a gap are left out: their
    start is unknown."""
    valid, changed = change_positions(series)
    completed: list[int] = []
    censored: list[int] = []
    last_change: int | None = None
    for i in range(1, len(series)):
        if not valid[i]:
            if last_change is not None:
                censored.append(int(series.index[i - 1] - series.index[last_change]))
            last_change = None
            continue
        if changed[i]:
            if last_change is not None:
                completed.append(int(series.index[i] - series.index[last_change]))
            last_change = i
    if last_change is not None:
        censored.append(int(series.index[len(series) - 1] - series.index[last_change]))
    return completed, censored


def km_median(completed: Sequence[int], censored: Sequence[int]) -> float | None:
    """Kaplan–Meier median duration: the first event time t with S(t) ≤ 0.5. A spell censored at c is known to have
    lasted beyond c, so it is at risk at every t ≤ c. None when S stays above 0.5 (the median is longer than every
    observed spell)."""
    survival = 1.0
    for t in sorted(set(completed)):
        at_risk = sum(1 for d in completed if d >= t) + sum(1 for c in censored if c >= t)
        survival *= 1.0 - completed.count(t) / at_risk
        if survival <= 0.5 + 1e-12:
            return float(t)
    return None


def upward_episodes(series: ObsSeries, min_run: int = 2) -> int:
    """Maximal runs of at least `min_run` consecutive valid increases."""
    changes = series.log_changes()
    runs = 0
    run = 0
    for value in changes.tolist():
        if math.isfinite(value) and value > CHANGE_TOL:
            run += 1
            continue
        if run >= min_run:
            runs += 1
        run = 0
    return runs + (1 if run >= min_run else 0)


def structural_breaks(series: ObsSeries) -> list[int] | str:
    n = len(series)
    if n < 2 * MIN_SEGMENT:
        return f"{n} davr; tuzilmaviy o‘zgarish uchun kamida {2 * MIN_SEGMENT} kerak"
    level = series.log_price
    index = series.index
    sigma = robust.noise_sigma(level, index)
    cleaned, _, _ = robust.hampel(level, robust.hampel_width(MIN_SEGMENT), sigma)
    raw = robust.pelt_linear(cleaned, index, MIN_SEGMENT, robust.bic_penalty(sigma, n))
    kept, _ = robust.prune_immaterial(cleaned, index, raw, MIN_SEGMENT)
    return kept


def focal_step(price: float) -> float:
    return float(10 ** (math.floor(math.log10(price)) - 2))


@dataclass
class Peers:
    """Other independent units of the same dataset, product_key and price type, at the profile's frequency."""

    units: dict[str, list[ObsSeries]]  # competitor unit -> its entities' series
    siblings: list[ObsSeries]  # same verified owner as the profiled entity

    def unit_levels(self) -> dict[str, dict[int, float]]:
        """Per unit and grid position: the median price over the unit's entities (one owner counts once)."""
        out: dict[str, dict[int, float]] = {}
        for unit, series_list in self.units.items():
            pooled: dict[int, list[float]] = {}
            for s in series_list:
                for pos, price in zip(s.index.tolist(), s.price.tolist(), strict=True):
                    pooled.setdefault(int(pos), []).append(price)
            out[unit] = {pos: float(np.median(v)) for pos, v in pooled.items()}
        return out


def independent_units(
    con: duckdb.DuckDBPyConnection,
    dataset: DatasetInfo,
    known: dict[str, EntityInfo],
    key: SeriesKey,
    freq: str,
    entity: EntityInfo,
    start: date | None,
    end: date | None,
) -> Peers:
    """The benchmark membership rule shared by Market DNA and price explanation: other independent units of the same
    dataset, product_key and price type. The entity itself and entities of its verified owner are never members;
    aggregates are compared only with aggregates, enterprises only with enterprises."""
    all_series = load_entity_series(con, dataset, key, freq, None, start, end)
    units: dict[str, list[ObsSeries]] = {}
    siblings: list[ObsSeries] = []
    for other_id, series in all_series.items():
        other = known.get(other_id)
        if other is None or other_id == entity.entity_id or not len(series):
            continue
        if other.is_aggregate != entity.is_aggregate:
            continue
        if other.competitor_unit == entity.competitor_unit:
            siblings.append(series)  # same verified owner: never a competitor or a benchmark member
            continue
        units.setdefault(other.competitor_unit, []).append(series)
    return Peers(units, siblings)


_PERIOD_SQL = {
    "day": "obs_date",
    "week": "date_trunc('week', obs_date)::DATE",
    "month": "date_trunc('month', obs_date)::DATE",
}


def wholesale_levels(
    con: duckdb.DuckDBPyConnection, dataset: DatasetInfo, product_key: str, freq: str
) -> tuple[dict[date, float], str, list[tuple[str, str]]] | str:
    """Wholesale index for a retail series: per period, the median over sellers (each seller's own period median first)
    of ONE exchange/wholesale price type of the same product_id (priority WHOLESALE_PRIORITY), from datasets of a
    compatible class. Minimum and maximum prices are never averaged together, and sellers are never pooled with
    aggregate rows (sellers when there are any, else aggregates). Returns (levels by period start, price type,
    [(dataset, class)]) or the reason (Uzbek) there is none."""
    product_id = con.execute(
        "SELECT any_value(product_id) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?",
        [dataset.dataset_id, product_key],
    ).fetchone()
    if not product_id or product_id[0] is None:
        return "mahsulot identifikatori topilmadi"
    where, params = price_scope(dataset)
    aggregate = ", ".join(f"'{t}'" for t in sorted(AGGREGATE_ENTITY_TYPES))  # internal constants, not input
    source = (
        "FROM obs.price_observations p LEFT JOIN obs.entities e"
        " ON e.dataset_id = p.dataset_id AND e.entity_id = p.entity_id"
        f" WHERE {where} AND p.product_id = ? AND p.market_type IN ('exchange', 'wholesale') AND p.eligible"
    )
    is_aggregate = f"coalesce(e.entity_type IN ({aggregate}), false)"
    rows = con.execute(
        f"SELECT p.price_type, p.dataset_id, p.data_class, {is_aggregate}, count(*) {source} GROUP BY 1, 2, 3, 4",
        [*params, product_id[0]],
    ).fetchall()
    available = {str(r[0]) for r in rows}
    chosen = next((t for t in WHOLESALE_PRIORITY if t in available), None)
    if chosen is None:
        return f"«{product_id[0]}» uchun mos sinfdagi ulgurji yoki birja narxi yo‘q"
    kind = all(bool(r[3]) for r in rows if str(r[0]) == chosen)  # aggregates only when no seller rows exist
    levels = con.execute(
        f"SELECT period, median(level) FROM (SELECT {_PERIOD_SQL[freq]} AS period, p.dataset_id, p.entity_id,"
        f" median(p.price_value) AS level {source} AND p.price_type = ? AND p.price_value > 0"
        f" AND {is_aggregate} = ? GROUP BY 1, 2, 3) GROUP BY 1 ORDER BY 1",
        [*params, product_id[0], chosen, kind],
    ).fetchall()
    datasets = sorted({(str(r[1]), str(r[2])) for r in rows if str(r[0]) == chosen and bool(r[3]) == kind})
    return {r[0]: float(r[1]) for r in levels}, chosen, datasets


class Estimator:
    def __init__(
        self,
        con: duckdb.DuckDBPyConnection,
        dataset: DatasetInfo,
        entities: dict[str, EntityInfo],
        snapshot_id: str,
    ) -> None:
        self.con = con
        self.dataset = dataset
        self.entities = entities
        self.snapshot_id = snapshot_id
        self.ctx: _Ctx

    # ------------------------------------------------------------------------------------------ orchestration

    def profile(
        self,
        entity_id: str,
        product_key: str,
        price_type: str,
        window_start: date | None,
        window_end: date | None,
    ) -> ProfileDraft | None:
        entity = self.entities.get(entity_id)
        if entity is None:
            return None
        key = SeriesKey(self.dataset.dataset_id, product_key, price_type)
        choice = choose_freq(self.con, self.dataset, key, [entity_id], window_start, window_end)
        if choice is None:
            return None
        series = load_entity_series(
            self.con, self.dataset, key, choice.freq, [entity_id], window_start, window_end
        )
        s = series.get(entity_id)
        if s is None or not len(s):
            return None
        market_type = self._market_type(key, entity_id)
        profile_type = (
            "aggregate" if entity.is_aggregate else ("retail" if market_type == "retail" else "wholesale")
        )
        inputs: list[dict[str, Any]] = [
            {
                "role": "prices",
                "dataset_id": self.dataset.dataset_id,
                "data_class": self.dataset.provenance,
                "snapshot_id": self.snapshot_id,
                "label": self.dataset.label,
                "entity_label": entity.display_label,
                "coverage_start": self.dataset.coverage_start.isoformat()
                if self.dataset.coverage_start
                else None,
                "coverage_end": self.dataset.coverage_end.isoformat() if self.dataset.coverage_end else None,
            }
        ]
        draft = ProfileDraft(
            entity=entity,
            dataset=self.dataset,
            product_key=product_key,
            price_type=price_type,
            market_type=market_type,
            profile_type=profile_type,
            observation_freq=choice.freq,
            window_start=s.periods[0],
            window_end=s.periods[-1],
            input_datasets=inputs,
            data_class=Provenance.estimated_parameters,
        )
        peers = independent_units(
            self.con, self.dataset, self.entities, key, choice.freq, entity, window_start, window_end
        )
        self.ctx = _Ctx(draft, s, choice.reason_uz, peers)
        self._price_behavior()
        self._rigidity()
        self._sensitivity(inputs)
        self._pass_through(inputs)
        self._competition()
        self._chain()
        self._local()
        draft.data_class = output_class(d["data_class"] for d in inputs)
        return draft

    def _market_type(self, key: SeriesKey, entity_id: str) -> str:
        row = self.con.execute(
            "SELECT market_type, count(*) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?"
            " AND price_type = ? AND entity_id = ? GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 1",
            [key.dataset_id, key.product_key, key.price_type, entity_id],
        ).fetchone()
        return str(row[0]) if row else "exchange"

    # ------------------------------------------------------------------------------------------ helpers

    def _param(
        self,
        parameter_id: str,
        component: str,
        label_uz: str,
        value: float | None,
        unit: str | None,
        method: str,
        n_obs: int,
        status: str,
        note: str | None = None,
        uncertainty: dict[str, Any] | None = None,
        validation: dict[str, Any] | None = None,
        source: str | None = None,
    ) -> None:
        c = self.ctx
        if status == "not_identifiable":
            value, uncertainty = None, None
        assert parameter_id in PARAMETER_LABELS, parameter_id  # every parameter has one registered label
        c.draft.parameters.append(
            Param(
                parameter_id=parameter_id,
                component=component,
                label_uz=PARAMETER_LABELS[parameter_id],
                value=_num(value),
                unit=unit,
                method=method,
                source_dataset=source or self.dataset.dataset_id,
                period_start=c.series.periods[0],
                period_end=c.series.periods[-1],
                n_obs=int(n_obs),
                coverage=_num(c.series.coverage(), 6),
                uncertainty=_finite(uncertainty),
                validation=_finite(validation),
                model_version=MODEL_VERSION,
                status=status,
                note_uz=note,
            )
        )

    def _not(
        self,
        parameter_id: str,
        component: str,
        label_uz: str,
        unit: str | None,
        method: str,
        reason: str,
        n_obs: int = 0,
        validation: dict[str, Any] | None = None,
    ) -> None:
        self._param(
            parameter_id,
            component,
            label_uz,
            None,
            unit,
            method,
            n_obs,
            "not_identifiable",
            reason,
            validation=validation,
        )

    # ------------------------------------------------------------------------------------------ A. price behaviour

    def _price_behavior(self) -> None:
        c = self.ctx
        s = c.series
        f = FREQ_LABEL_UZ[s.freq]
        comp = "price_behavior"
        valid, changed = change_positions(s)
        n_valid = int(valid.sum())
        n_changes = int(changed.sum())
        changes = s.log_changes()
        aggregate_note = None
        if c.draft.entity.is_aggregate:
            aggregate_note = (
                "Agregat (o‘rtacha) qator: ko‘rsatkich o‘rtachani tavsiflaydi, alohida sotuvchini emas."
            )
        elif s.price_type not in POSTED_PRICE_TYPES:
            aggregate_note = not_posted_note(s.price_type)
        # A published range bound is not a seller's price: its changes are reported as the bound's, never as price
        # changes, and no duration is derived from them (rigidity below).
        freq_id = (
            "bound_change_frequency" if s.price_type in RANGE_BOUND_PRICE_TYPES else "price_change_frequency"
        )
        self._param(
            "observation_coverage",
            comp,
            "Kuzatuv qamrovi",
            s.coverage(),
            "ulush",
            f"kuzatilgan davrlar / to‘r davrlari ({s.grid.basis}); {c.freq_reason}",
            len(s),
            "observed",
            f"Tahlil chastotasi: {f}; manba chastotasi: {FREQ_LABEL_UZ[s.source_freq]}.",
            validation={"valid_intervals": n_valid, "periods": len(s), "grid": s.grid.basis},
        )
        if n_valid < MIN_INTERVALS:
            reason = f"{n_valid} ta yaroqli ketma-ket interval; kamida {MIN_INTERVALS} ta kerak"
            for pid, label, unit in (
                (freq_id, PARAMETER_LABELS[freq_id], "ulush"),
                ("median_positive_change", "O‘sishlar medianasi", "%"),
                ("median_negative_change", "Pasayishlar medianasi", "%"),
                ("volatility", "O‘zgaruvchanlik (Δlog standart og‘ishi)", "%"),
                ("upward_episodes", "Ketma-ket o‘sish epizodlari", "ta"),
            ):
                self._not(pid, comp, label, unit, "—", reason, n_valid)
        else:
            low, high = wilson(n_changes, n_valid)
            self._param(
                freq_id,
                comp,
                PARAMETER_LABELS[freq_id],
                n_changes / n_valid,
                "ulush",
                f"narx o‘zgargan intervallar / yaroqli ketma-ket intervallar ({f}); o‘zgarish: |Δlog p| > 1e-6",
                n_valid,
                "observed",
                aggregate_note,
                uncertainty={"ci_low": _num(low), "ci_high": _num(high), "level": 0.95, "method": "Wilson"},
                validation={"changes": n_changes, "valid_intervals": n_valid},
            )
            ups = changes[changed & (np.nan_to_num(changes) > 0)]
            downs = changes[changed & (np.nan_to_num(changes) < 0)]
            for pid, label, values, word in (
                ("median_positive_change", "O‘sishlar medianasi", ups, "o‘sish"),
                ("median_negative_change", "Pasayishlar medianasi", downs, "pasayish"),
            ):
                if values.size:
                    self._param(
                        pid,
                        comp,
                        label,
                        _pct(float(np.median(values))),
                        "%",
                        f"kuzatilgan {word}lar Δlog medianasi, 100·(e^x − 1)",
                        int(values.size),
                        "observed",
                        aggregate_note,
                    )
                else:
                    self._not(pid, comp, label, "%", "—", f"oynada {word} kuzatilmagan", n_valid)
            sd = float(np.std(changes[valid], ddof=1))
            self._param(
                "volatility",
                comp,
                "O‘zgaruvchanlik (Δlog standart og‘ishi)",
                100 * sd,
                "%",
                f"yaroqli {f}lik Δlog p standart og‘ishi × 100",
                n_valid,
                "observed",
                aggregate_note,
            )
            self._param(
                "upward_episodes",
                comp,
                "Ketma-ket o‘sish epizodlari",
                float(upward_episodes(s)),
                "ta",
                "kamida 2 ta ketma-ket yaroqli o‘sishdan iborat maksimal ketma-ketliklar",
                n_valid,
                "observed",
                aggregate_note,
            )
        breaks = structural_breaks(s)
        if isinstance(breaks, str):
            self._not(
                "structural_change_frequency",
                comp,
                "Tuzilmaviy o‘zgarishlar chastotasi",
                "100 davrga",
                "PELT",
                breaks,
                len(s),
            )
        else:
            self._param(
                "structural_change_frequency",
                comp,
                "Tuzilmaviy o‘zgarishlar chastotasi",
                100.0 * len(breaks) / len(s),
                "100 davrga",
                "PELT bo‘lakli chiziqli trend (BIC jarimasi, min_segment 8, Hampel), ahamiyatsiz uzilishlar "
                "olib tashlanadi",
                len(s),
                "estimated",
                validation={
                    "breaks": len(breaks),
                    "break_periods": ", ".join(s.periods[b].isoformat() for b in breaks),
                },
            )
        if len(s) >= MIN_INTERVALS:
            disp = robust.MAD_SCALE * robust.mad(s.log_price)
            self._param(
                "price_level_dispersion",
                comp,
                "Narx darajasi tarqoqligi (robust)",
                100 * disp,
                "%",
                "1,4826·MAD(log p) × 100: oyna ichidagi narx darajalari tarqoqligi",
                len(s),
                "observed",
                aggregate_note,
            )
        else:
            self._not(
                "price_level_dispersion",
                comp,
                "Narx darajasi tarqoqligi (robust)",
                "%",
                "—",
                f"{len(s)} davr; kamida {MIN_INTERVALS} kerak",
                len(s),
            )
        self._level_vs_benchmark()

    def _level_vs_benchmark(self) -> None:
        c = self.ctx
        s = c.series
        levels = c.peers.unit_levels()
        gaps = []
        members_used: set[str] = set()
        for pos, price in zip(s.index.tolist(), s.price.tolist(), strict=True):
            others = [(u, lv[pos]) for u, lv in levels.items() if pos in lv]
            if len(others) >= 2:
                gaps.append(math.log(price / float(np.median([v for _, v in others]))))
                members_used.update(u for u, _ in others)
        label = "Benchmarkka nisbatan narx darajasi"
        method = (
            "davr bo‘yicha log(p / boshqa mustaqil birliklar narxi medianasi) medianasi; profil birligi va uning "
            "egasiga tegishli birliklar benchmarkka kirmaydi; noaniqlik: harakatlanuvchi blokli bootstrap"
        )
        if len(gaps) < MIN_COMMON:
            reason = (
                f"kamida 2 ta boshqa mustaqil birlik bilan bir vaqtda kuzatilgan davrlar: {len(gaps)}; "
                f"kamida {MIN_COMMON} kerak (mustaqil birliklar: {len(levels)})"
            )
            self._not("level_vs_benchmark", "price_behavior", label, "%", method, reason, len(gaps))
            return
        values = np.array(gaps)
        se, low, high = block_bootstrap_median(values, _seed(s.dataset_id, str(s.entity_id), s.product_key))
        self._param(
            "level_vs_benchmark",
            "price_behavior",
            label,
            _pct(float(np.median(values))),
            "%",
            method,
            len(gaps),
            "observed",
            uncertainty={
                "se": _num(100 * se),
                "ci_low": _num(_pct(low)),
                "ci_high": _num(_pct(high)),
                "level": 0.95,
                "method": "moving_block_bootstrap",
            },
            validation={"benchmark_units": len(members_used), "common_periods": len(gaps)},
        )

    # ------------------------------------------------------------------------------------------ D. rigidity

    def _rigidity(self) -> None:
        c = self.ctx
        s = c.series
        comp = "rigidity"
        f = FREQ_LABEL_UZ[s.freq]
        ids = (
            ("implied_price_duration", "Narx davomiyligi (chastotadan)", f),
            ("small_change_share", "Kichik o‘zgarishlar ulushi (|Δ| < 1 %)", "ulush"),
            ("round_price_share", "Yaxlit narxlar ulushi (fokal nuqtalar)", "ulush"),
            ("median_unchanged_duration", PARAMETER_LABELS["median_unchanged_duration"], f),
        )
        reason = None
        if c.draft.entity.is_aggregate:
            reason = "agregat (o‘rtacha) qator: alohida sotuvchining narx qat’iyligi undan aniqlanmaydi"
        elif s.price_type not in POSTED_PRICE_TYPES:
            reason = f"{not_posted_note(s.price_type)} Qat’iylik aniqlanmaydi."
        elif s.freq != s.source_freq:
            reason = (
                f"manba {FREQ_LABEL_UZ[s.source_freq]}lik, tahlil {f}lik medianalarda: qat’iylik faqat manba "
                "chastotasida baholanadi"
            )
        if reason:
            for pid, label, unit in ids:
                self._not(pid, comp, label, unit, "—", reason, len(s))
            return
        valid, changed = change_positions(s)
        n_valid, n_changes = int(valid.sum()), int(changed.sum())
        if n_valid < MIN_INTERVALS:
            for pid, label, unit in ids:
                self._not(
                    pid,
                    comp,
                    label,
                    unit,
                    "—",
                    f"{n_valid} ta yaroqli interval; kamida {MIN_INTERVALS}",
                    n_valid,
                )
            return
        freq_value = n_changes / n_valid
        if 0 < freq_value < 1:
            self._param(
                ids[0][0],
                comp,
                ids[0][1],
                -1.0 / math.log(1.0 - freq_value),
                f,
                f"−1 / ln(1 − f), f — {f}lik o‘zgarish chastotasi (Bils va Klenow 2004)",
                n_valid,
                "estimated",
                f"Davomiylik {f}larda; boshqa chastotaga o‘tkazilmaydi.",
            )
        else:
            why = (
                "oynada narx o‘zgarmagan: davomiylik oynadan uzun"
                if freq_value == 0
                else "narx har davrda o‘zgargan"
            )
            self._not(ids[0][0], comp, ids[0][1], f, "—", why, n_valid)
        changes = s.log_changes()[changed]
        if n_changes >= MIN_CHANGES:
            self._param(
                ids[1][0],
                comp,
                ids[1][1],
                float(np.mean(np.abs(changes) < math.log(1.01))),
                "ulush",
                "|Δlog p| < ln 1,01 bo‘lgan o‘zgarishlar ulushi",
                n_changes,
                "observed",
            )
        else:
            self._not(
                ids[1][0],
                comp,
                ids[1][1],
                "ulush",
                "—",
                f"{n_changes} ta o‘zgarish; kamida {MIN_CHANGES} kerak",
                n_changes,
            )
        round_share = float(
            np.mean([abs(p / focal_step(p) - round(p / focal_step(p))) < 1e-9 for p in s.price])
        )
        self._param(
            ids[2][0],
            comp,
            ids[2][1],
            round_share,
            "ulush",
            "narx 10^(⌊lg p⌋ − 2) ga karrali bo‘lgan davrlar ulushi (masalan 12 300 000 → 100 000 qadam)",
            len(s),
            "observed",
        )
        self._median_unchanged_duration(ids[3][1], n_changes)

    def _median_unchanged_duration(self, label: str, n_changes: int) -> None:
        s = self.ctx.series
        f = FREQ_LABEL_UZ[s.freq]
        completed, censored = unchanged_spells(s)
        validation = {"completed_spells": len(completed), "censored_spells": len(censored)}
        method = (
            "Kaplan–Meier: o‘zgarishdan boshlangan davrlar; uzilish yoki oyna cheti kesgan davrlar kesilgan "
            "(o‘ng tomondan senzura) sifatida hisobga olinadi; boshlanishi noma’lum davrlar kirmaydi"
        )
        if n_changes < MIN_CHANGES:
            self._not(
                "median_unchanged_duration",
                "rigidity",
                label,
                f,
                method,
                f"{n_changes} ta o‘zgarish; kamida {MIN_CHANGES} kerak",
                n_changes,
                validation=validation,
            )
            return
        if not completed:
            self._not(
                "median_unchanged_duration",
                "rigidity",
                label,
                f,
                method,
                f"to‘liq davr yo‘q (uzilishsiz ikki o‘zgarish kerak); kesilgan davrlar: {len(censored)}",
                0,
                validation=validation,
            )
            return
        median = km_median(completed, censored)
        if median is None:
            longest = max(completed + censored)
            self._not(
                "median_unchanged_duration",
                "rigidity",
                label,
                f,
                method,
                f"davrlarning yarmidan ko‘pi o‘zgarmasdan kesilgan: mediana {longest} {f}dan uzun",
                len(completed),
                validation=validation,
            )
            return
        self._param(
            "median_unchanged_duration",
            "rigidity",
            label,
            median,
            f,
            method,
            len(completed),
            "estimated",
            "−1/ln(1 − f) doimiy xavf farazidagi o‘rtacha davomiylik; Kaplan–Meier medianasi farazsiz. Ular keskin "
            "farq qilsa, o‘zgarishlar to‘planib keladi (qisqa va uzun davrlar aralash).",
            validation=validation,
        )

    # ------------------------------------------------------------------------------------------ B/C. drivers

    def _driver_model(self, name: str, levels: dict[date, float]) -> tuple[np.ndarray, np.ndarray, Any]:
        s = self.ctx.series
        positions = np.arange(int(s.index.min()), int(s.index.max()) + 1)
        price_levels = dict(zip(s.index.tolist(), s.price.tolist(), strict=True))
        y = changes_on_grid(price_levels, positions)
        idx = s.grid.index(list(levels))
        driver_levels = {int(i): v for i, v in zip(idx.tolist(), levels.values(), strict=True) if i >= 0}
        x = changes_on_grid(driver_levels, positions)
        return y, x, dl.fit_lag_model(y, {name: x}, dl.DEFAULT_MAX_LAG[s.freq])

    def _record_driver(
        self,
        comp: str,
        prefix: str,
        label: str,
        driver: str,
        y: np.ndarray,
        x: np.ndarray,
        model: Any,
        method_note: str,
        source: str,
    ) -> None:
        f = FREQ_LABEL_UZ[self.ctx.series.freq]
        method = (
            f"Δlog P_t = α + Σ_l β_l Δlog {driver}_(t−l) + ε; lag soni vaqt bo‘yicha siljuvchi boshlang‘ich nuqtali "
            f"tekshiruvda tanlanadi; HAC (Newey-West) xatolar. {method_note}"
        )
        if isinstance(model, str):
            for pid, lbl, unit in (
                (f"{prefix}_long_run", f"{label}: uzoq muddatli ta’sir (Σβ)", "elastiklik"),
                (f"{prefix}_response_lag", f"{label}: javob lagi", f),
                (f"{prefix}_asymmetry", f"{label}: assimetriya (o‘sish − pasayish)", "elastiklik"),
            ):
                self._not(pid, comp, lbl, unit, method, model, int(np.isfinite(y).sum()))
            return
        value, se = model.long_run(driver)
        validation = model.validation()
        validation["lag_profile"] = "; ".join(
            f"l{lag}: {coef:.4f} ± {s_e:.4f}" for lag, coef, s_e in model.lag_profile(driver)
        )
        note = None
        skill = model.skill
        if skill is None or skill <= 0:
            # In-sample significance that does not survive the out-of-sample test is not reported as a parameter.
            verdict = (
                "namunadan tashqari sinov baholanmadi (drift modeli xatosi nol: narx o‘zgarmagan)"
                if skill is None
                else f"vaqt bo‘yicha sinovda omilli model driftdan yaxshiroq bashorat qilmadi (skill {skill:.3f})"
            )
            reason = (
                f"{verdict}: tanlanma ichidagi baho {value:.3f} [{value - dl.Z95 * se:.3f}; "
                f"{value + dl.Z95 * se:.3f}] parametr sifatida berilmaydi; bu oynada o‘lchanadigan ta’sir aniqlanmadi"
            )
            for pid, lbl, unit in (
                (f"{prefix}_long_run", f"{label}: uzoq muddatli ta’sir (Σβ)", "elastiklik"),
                (f"{prefix}_response_lag", f"{label}: javob lagi", f),
                (f"{prefix}_asymmetry", f"{label}: assimetriya (o‘sish − pasayish)", "elastiklik"),
            ):
                self._not(pid, comp, lbl, unit, method, reason, model.n, validation)
            return
        self._param(
            f"{prefix}_long_run",
            comp,
            f"{label}: uzoq muddatli ta’sir (Σβ)",
            value,
            "elastiklik",
            method,
            model.n,
            "estimated",
            note,
            uncertainty={
                "se": _num(se),
                "ci_low": _num(value - dl.Z95 * se),
                "ci_high": _num(value + dl.Z95 * se),
                "level": 0.95,
                "method": "HAC",
            },
            validation=validation,
            source=source,
        )
        lag = model.response_lag(driver)
        if lag is None:
            self._not(
                f"{prefix}_response_lag",
                comp,
                f"{label}: javob lagi",
                f,
                method,
                "hech bir lag koeffitsienti 95 % darajada ahamiyatli emas",
                model.n,
            )
        else:
            self._param(
                f"{prefix}_response_lag",
                comp,
                f"{label}: javob lagi",
                float(lag),
                f,
                "birinchi 95 % ahamiyatli lag",
                model.n,
                "estimated",
                validation=validation,
                source=source,
            )
        asym = dl.asymmetry(y, x, model.lags)
        if isinstance(asym, str):
            self._not(
                f"{prefix}_asymmetry",
                comp,
                f"{label}: assimetriya (o‘sish − pasayish)",
                "elastiklik",
                "musbat va manfiy omil o‘zgarishlari alohida regressorlar",
                asym,
                model.n,
            )
        else:
            pos, se_p, neg, se_n, n_pos, n_neg = asym
            diff_se = math.sqrt(se_p**2 + se_n**2)
            self._param(
                f"{prefix}_asymmetry",
                comp,
                f"{label}: assimetriya (o‘sish − pasayish)",
                pos - neg,
                "elastiklik",
                "musbat va manfiy omil o‘zgarishlari alohida regressorlar (Σ lag); farq SE "
                "kovariatsiyasiz taxminiy",
                model.n,
                "estimated",
                uncertainty={
                    "se": _num(diff_se),
                    "ci_low": _num(pos - neg - dl.Z95 * diff_se),
                    "ci_high": _num(pos - neg + dl.Z95 * diff_se),
                    "level": 0.95,
                    "method": "HAC",
                },
                validation={
                    "positive_response": _num(pos),
                    "negative_response": _num(neg),
                    "n_positive": n_pos,
                    "n_negative": n_neg,
                },
                source=source,
            )

    def _sensitivity(self, inputs: list[dict[str, Any]]) -> None:
        fx = factor_levels(self.con, self.dataset, "usd_uzs", self.ctx.series.freq)
        label = "USD/UZS"
        if not fx.levels:
            for pid, lbl, unit in (
                ("fx_long_run", f"{label}: uzoq muddatli ta’sir (Σβ)", "elastiklik"),
                ("fx_response_lag", f"{label}: javob lagi", FREQ_LABEL_UZ[self.ctx.series.freq]),
                ("fx_asymmetry", f"{label}: assimetriya (o‘sish − pasayish)", "elastiklik"),
            ):
                self._not(
                    pid,
                    "sensitivity",
                    lbl,
                    unit,
                    "—",
                    "bu ma’lumotlar sinfiga mos USD/UZS kursi snapshotda yo‘q (obs.factor_observations)",
                )
            return
        for dataset_id, data_class in fx.datasets:
            inputs.append(
                {
                    "role": "usd_uzs",
                    "dataset_id": dataset_id,
                    "data_class": data_class,
                    "snapshot_id": self.snapshot_id,
                }
            )
        y, x, model = self._driver_model("usd_uzs", fx.levels)
        sources = ", ".join(d for d, _ in fx.datasets)
        self._record_driver(
            "sensitivity", "fx", label, "usd_uzs", y, x, model, f"Kurs manbasi: {sources}.", sources
        )

    def _pass_through(self, inputs: list[dict[str, Any]]) -> None:
        c = self.ctx
        label = "Ulgurji narx"
        f = FREQ_LABEL_UZ[c.series.freq]
        ids = (
            ("wholesale_long_run", f"{label}: uzoq muddatli ta’sir (Σβ)", "elastiklik"),
            ("wholesale_response_lag", f"{label}: javob lagi", f),
            ("wholesale_asymmetry", f"{label}: assimetriya (o‘sish − pasayish)", "elastiklik"),
        )
        if c.draft.market_type != "retail":
            for pid, lbl, unit in ids:
                self._not(
                    pid,
                    "pass_through",
                    lbl,
                    unit,
                    "—",
                    "qator o‘zi birja yoki ulgurji narx: chakana uzatish uchun shu mahsulotning chakana qatori "
                    "kerak",
                )
            return
        s = c.series
        found = wholesale_levels(self.con, self.dataset, s.product_key, s.freq)
        if isinstance(found, str):
            for pid, lbl, unit in ids:
                self._not(pid, "pass_through", lbl, unit, "—", found)
            return
        levels, chosen, datasets = found
        for dataset_id, data_class in datasets:
            inputs.append(
                {
                    "role": "wholesale",
                    "dataset_id": dataset_id,
                    "data_class": data_class,
                    "price_type": chosen,
                    "snapshot_id": self.snapshot_id,
                }
            )
        y, x, model = self._driver_model("wholesale", levels)
        sources = ", ".join(d for d, _ in datasets)
        self._record_driver(
            "pass_through",
            "wholesale",
            label,
            "wholesale",
            y,
            x,
            model,
            f"Ulgurji indeks: «{chosen}» narx turi bo‘yicha sotuvchilar medianasi ({sources}); "
            "minimal va maksimal narxlar o‘rtachalanmaydi.",
            sources,
        )

    # ------------------------------------------------------------------------------------------ E. competition

    def _competition(self) -> None:
        c = self.ctx
        s = c.series
        comp = "competition"
        units = c.peers.units
        if c.draft.entity.is_aggregate:
            reason = "agregat qator: sotuvchilar o‘rtasidagi raqobat xulqi undan aniqlanmaydi"
            for pid, lbl, unit in (
                ("independent_competitors", "Kuzatilgan mustaqil raqobatchilar", "ta"),
                ("residual_similarity", "Qoldiq harakatlar o‘xshashligi (mediana r)", "korrelyatsiya"),
                ("lead_lag", "Yetakchilik lagi (benchmarkka nisbatan)", FREQ_LABEL_UZ[s.freq]),
                ("dispersion_change", "Raqobatchilar narx tarqoqligining o‘zgarishi", "log birlik"),
            ):
                self._not(pid, comp, lbl, unit, "—", reason, len(s))
            return
        self._param(
            "independent_competitors",
            comp,
            "Kuzatilgan mustaqil raqobatchilar",
            float(len(units)),
            "ta",
            "oynada shu mahsulot va narx turi bo‘yicha kuzatilgan boshqa mustaqil birliklar (bir egaga "
            "tegishli korxonalar bitta)",
            len(s),
            "observed",
            "Kuzatuv qamrovi: bozor ulushi yoki raqobatchilar to‘liq ro‘yxati emas.",
        )
        levels = c.peers.unit_levels()
        own = dict(zip(s.index.tolist(), s.price.tolist(), strict=True))
        observed = set(own).union(*[set(v) for v in levels.values()])
        # Contiguous grid: a shift of k array positions must be k periods even where nobody was observed.
        positions = list(range(min(observed), max(observed) + 1))
        pos_arr = np.array(positions, dtype=np.int64)
        own_d = changes_on_grid(own, pos_arr)
        unit_d = {u: changes_on_grid(v, pos_arr) for u, v in levels.items()}
        all_d = np.vstack([own_d, *unit_d.values()]) if unit_d else own_d[None, :]
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter(
                "ignore", RuntimeWarning
            )  # all-NaN columns are periods nobody else observed
            market = np.nanmedian(np.where(np.isfinite(all_d), all_d, np.nan), axis=0) if unit_d else own_d
        resid_own = own_d - market
        corrs = []
        for _unit, d in unit_d.items():
            r = d - market
            ok = np.isfinite(resid_own) & np.isfinite(r)
            if ok.sum() >= MIN_OVERLAP and np.std(resid_own[ok]) > 1e-12 and np.std(r[ok]) > 1e-12:
                corrs.append((float(np.corrcoef(resid_own[ok], r[ok])[0, 1]), int(ok.sum())))
        if len(corrs) >= 2:
            values = np.array([v for v, _ in corrs])
            self._param(
                "residual_similarity",
                comp,
                "Qoldiq harakatlar o‘xshashligi (mediana r)",
                float(np.median(values)),
                "korrelyatsiya",
                "Δlog p dan bozor medianasi o‘zgarishi ayrilgan qoldiqlar korrelyatsiyasi, har mustaqil "
                "raqobatchi bilan; mediana",
                int(np.median([n for _, n in corrs])),
                "estimated",
                "O‘xshashlik kelishuv yoki aloqa isboti emas.",
                validation={
                    "pairs": len(corrs),
                    "max_r": _num(float(values.max())),
                    "min_r": _num(float(values.min())),
                },
            )
        else:
            self._not(
                "residual_similarity",
                comp,
                "Qoldiq harakatlar o‘xshashligi (mediana r)",
                "korrelyatsiya",
                "—",
                f"kamida {MIN_OVERLAP} umumiy intervalli raqobatchilar: {len(corrs)}; kamida 2 kerak",
            )
        self._lead_lag(own_d, unit_d, s)
        self._dispersion_change(levels, own, positions)

    def _lead_lag(self, own_d: np.ndarray, unit_d: dict[str, np.ndarray], s: ObsSeries) -> None:
        label = "Yetakchilik lagi (benchmarkka nisbatan)"
        f = FREQ_LABEL_UZ[s.freq]
        if len(unit_d) < 2:
            self._not("lead_lag", "competition", label, f, "—", "kamida 2 ta mustaqil raqobatchi kerak")
            return
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter(
                "ignore", RuntimeWarning
            )  # all-NaN columns are periods nobody else observed
            bench = np.nanmedian(np.vstack(list(unit_d.values())), axis=0)
        scores: dict[int, tuple[float, int]] = {}
        overlap = flat = 0
        for k in range(-3, 4):
            a = own_d[: own_d.size - k] if k >= 0 else own_d[-k:]
            b = bench[k:] if k >= 0 else bench[: bench.size + k]
            ok = np.isfinite(a) & np.isfinite(b)
            overlap = max(overlap, int(ok.sum()))
            if ok.sum() < MIN_OVERLAP:
                continue
            if np.std(a[ok]) < 1e-12 or np.std(b[ok]) < 1e-12:
                flat += 1
                continue
            scores[k] = (float(np.corrcoef(a[ok], b[ok])[0, 1]), int(ok.sum()))
        if not scores:
            reason = (
                "birlik yoki benchmark narxi umumiy intervallarda o‘zgarmagan: vaqt ketma-ketligi aniqlanmaydi"
                if flat
                else f"benchmark bilan umumiy intervallar {overlap} ta; kamida {MIN_OVERLAP} kerak"
            )
            self._not("lead_lag", "competition", label, f, "—", reason, overlap)
            return
        best = max(scores, key=lambda k: (abs(scores[k][0]), -abs(k)))
        r, n = scores[best]
        method = (
            "korxona Δlog p va benchmark (mustaqil raqobatchilar medianasi) Δlog orasidagi kesishgan korrelyatsiya, "
            "lag −3…+3; musbat lag — korxona o‘zgarishi benchmarkdan oldin"
        )
        validation = {f"r_lag_{k}": _num(v[0]) for k, v in sorted(scores.items())}
        if abs(r) < dl.Z95 / math.sqrt(n):
            self._not(
                "lead_lag", "competition", label, f, method, "hech bir lagda korrelyatsiya ahamiyatli emas", n
            )
            return
        self._param(
            "lead_lag",
            "competition",
            label,
            float(best),
            f,
            method,
            n,
            "estimated",
            "Vaqt bo‘yicha ketma-ketlik kuzatuvi: kelishuv isboti emas.",
            uncertainty={"se": _num(1 / math.sqrt(n)), "method": "1/√n (korrelyatsiya)"},
            validation=validation,
        )

    def _dispersion_change(
        self, levels: dict[str, dict[int, float]], own: dict[int, float], positions: Sequence[int]
    ) -> None:
        label = "Raqobatchilar narx tarqoqligining o‘zgarishi"
        spreads = []
        for pos in positions:
            values = [lv[pos] for lv in levels.values() if pos in lv] + ([own[pos]] if pos in own else [])
            if len(values) >= 3:
                q75, q25 = np.quantile(np.log(values), [0.75, 0.25])
                spreads.append(float(q75 - q25))
        if len(spreads) < 2 * MIN_COMMON:
            self._not(
                "dispersion_change",
                "competition",
                label,
                "log birlik",
                "—",
                f"kamida 3 birlik kuzatilgan davrlar: {len(spreads)}; kamida {2 * MIN_COMMON} kerak",
            )
            return
        half = len(spreads) // 2
        change = float(np.median(spreads[half:]) - np.median(spreads[:half]))
        self._param(
            "dispersion_change",
            "competition",
            label,
            change,
            "log birlik",
            "birliklar log narxlari IQR medianasi: oynaning ikkinchi yarmi − birinchi yarmi",
            len(spreads),
            "observed",
            "Bozor darajasidagi ko‘rsatkich (profil birligi ham kiradi).",
            validation={
                "first_half": _num(float(np.median(spreads[:half]))),
                "second_half": _num(float(np.median(spreads[half:]))),
            },
        )

    # ------------------------------------------------------------------------------------------ F. chain

    def _chain(self) -> None:
        c = self.ctx
        entity = c.draft.entity
        comp = "chain"
        ids = (
            ("same_owner_entities", "Bir egaga tegishli boshqa birliklar", "ta"),
            ("branch_deviation", "Egasining boshqa birliklariga nisbatan narx", "%"),
            (
                "centralized_change_share",
                "Egasining birliklari bilan bir vaqtdagi o‘zgarishlar ulushi",
                "ulush",
            ),
        )
        if entity.is_aggregate:
            for pid, lbl, unit in ids:
                self._not(pid, comp, lbl, unit, "—", "agregat qator: egalik tuzilmasi yo‘q")
            return
        if not (entity.owner_verified and entity.owner_id):
            for pid, lbl, unit in ids:
                self._not(
                    pid,
                    comp,
                    lbl,
                    unit,
                    "—",
                    "egalik tasdiqlanmagan: birlik mustaqil deb faraz qilinadi (o‘zi alohida raqobatchi)",
                )
            return
        same_owner = [
            e
            for e in self.entities.values()
            if e.entity_id != entity.entity_id and e.owner_verified and e.owner_id == entity.owner_id
        ]
        self._param(
            ids[0][0],
            comp,
            ids[0][1],
            float(len(same_owner)),
            "ta",
            "obs.entities: tasdiqlangan bir xil owner_id",
            len(same_owner),
            "observed",
        )
        siblings = c.peers.siblings
        s = c.series
        own = dict(zip(s.index.tolist(), s.price.tolist(), strict=True))
        pooled: dict[int, list[float]] = {}
        for sib in siblings:
            for pos, price in zip(sib.index.tolist(), sib.price.tolist(), strict=True):
                pooled.setdefault(int(pos), []).append(price)
        gaps = [math.log(own[p] / float(np.median(v))) for p, v in pooled.items() if p in own]
        if len(gaps) >= MIN_COMMON:
            self._param(
                ids[1][0],
                comp,
                ids[1][1],
                _pct(float(np.median(gaps))),
                "%",
                "davr bo‘yicha log(p / egasining boshqa birliklari medianasi) medianasi",
                len(gaps),
                "observed",
            )
        else:
            self._not(
                ids[1][0],
                comp,
                ids[1][1],
                "%",
                "—",
                f"egasining boshqa birliklari bilan umumiy davrlar: {len(gaps)}; kamida {MIN_COMMON}",
            )
        valid, changed = change_positions(s)
        own_changes = {int(s.index[i]): float(np.sign(s.log_changes()[i])) for i in np.flatnonzero(changed)}
        sib_changes: dict[int, set[float]] = {}
        for sib in siblings:
            _, sib_changed = change_positions(sib)
            d = sib.log_changes()
            for i in np.flatnonzero(sib_changed):
                sib_changes.setdefault(int(sib.index[i]), set()).add(float(np.sign(d[i])))
        if len(own_changes) >= 5 and siblings:
            shared = sum(1 for pos, sign in own_changes.items() if sign in sib_changes.get(pos, set()))
            self._param(
                ids[2][0],
                comp,
                ids[2][1],
                shared / len(own_changes),
                "ulush",
                "birlik narx o‘zgarishlaridan egasining boshqa birligi shu davrda shu yo‘nalishda o‘zgartirgan "
                "ulush",
                len(own_changes),
                "observed",
                "Markazlashgan narx belgilanishiga mos kelishi mumkin; tasdig‘i emas.",
            )
        else:
            self._not(
                ids[2][0],
                comp,
                ids[2][1],
                "ulush",
                "—",
                f"birlik o‘zgarishlari {len(own_changes)} ta va egasining kuzatilgan boshqa birliklari "
                f"{len(siblings)} ta; kamida 5 o‘zgarish va 1 birlik kerak",
            )

    # ------------------------------------------------------------------------------------------ G. local

    def _local(self) -> None:
        c = self.ctx
        entity = c.draft.entity
        comp = "local"
        scope = "district" if entity.district else ("region_id" if entity.region_id else None)
        if entity.is_aggregate or scope is None:
            reason = "agregat qator" if entity.is_aggregate else "birlikning hududi ko‘rsatilmagan"
            self._not(
                "local_competitors_observed",
                comp,
                "Hududda kuzatilgan mustaqil raqobatchilar",
                "ta",
                "—",
                reason,
            )
            self._not("local_relative_position", comp, "Hududiy benchmarkka nisbatan narx", "%", "—", reason)
            return
        where = entity.district if scope == "district" else entity.region_id

        def in_area(entity_id: object) -> bool:
            # A district is identified with its region (district names repeat across regions).
            other = self.entities[str(entity_id)]
            if scope == "district":
                return other.district == entity.district and other.region_id == entity.region_id
            return other.region_id == entity.region_id

        # Only the unit's entities inside the area: a chain's branch elsewhere is not a local price.
        local_units = {
            u: inside
            for u, series in c.peers.units.items()
            if (inside := [x for x in series if in_area(x.entity_id)])
        }
        geo = "tuman" if scope == "district" else "viloyat"
        note = f"Ma’muriy {geo} chegarasi iqtisodiy bozor chegarasi emas; raqobatchilar soni bozor ulushini bildirmaydi."
        self._param(
            "local_competitors_observed",
            comp,
            "Hududda kuzatilgan mustaqil raqobatchilar",
            float(len(local_units)),
            "ta",
            f"bir xil {geo} ({where}) bo‘yicha kuzatilgan mustaqil birliklar",
            len(c.series),
            "observed",
            note,
            validation={"scope": scope, "area": where},
        )
        levels = Peers(local_units, []).unit_levels()
        s = c.series
        gaps = []
        for pos, price in zip(s.index.tolist(), s.price.tolist(), strict=True):
            others = [lv[pos] for lv in levels.values() if pos in lv]
            if len(others) >= 2:
                gaps.append(math.log(price / float(np.median(others))))
        if len(gaps) >= MIN_COMMON:
            self._param(
                "local_relative_position",
                comp,
                "Hududiy benchmarkka nisbatan narx",
                _pct(float(np.median(gaps))),
                "%",
                f"log(p / shu {geo}dagi boshqa mustaqil birliklar medianasi) medianasi",
                len(gaps),
                "observed",
                note,
            )
        else:
            self._not(
                "local_relative_position",
                comp,
                "Hududiy benchmarkka nisbatan narx",
                "%",
                "—",
                f"shu {geo}da kamida 2 mustaqil birlik bilan umumiy davrlar: {len(gaps)}; kamida {MIN_COMMON}",
            )


@dataclass
class _Ctx:
    draft: ProfileDraft
    series: ObsSeries
    freq_reason: str
    peers: Peers
