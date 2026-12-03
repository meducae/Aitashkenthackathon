"""A store's DNA as its history of price decisions (directive 06 frame 4), computed on the current snapshot.

One series per request: dataset × entity × product × price type, at the source frequency on the dataset's grid. A
decision is a price change between two adjacent grid periods (never across a gap); every decision carries its original
rows. Parity with hackathonuzdec2 `movements()`: the adjacent-period change, consecutive rises and the date the rise
started. Up, down and unchanged counts, frequencies with Wilson intervals and the typical step (median absolute
non-zero move, at least 3 moves).

Rules: district or city averages never yield a store's policy (422 aggregate_not_a_store); a published range bound's
history is the bound's, never the store's own pricing; the same-day USD/UZS change is shown as context, never as a
cause; parallel moves by other units are checkable questions with their rows, never findings."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal, cast

import duckdb
import numpy as np

from xray.contracts.analytics import AnalyticsContext
from xray.contracts.dna import (
    DecisionHistoryOut,
    DecisionHistoryQuery,
    DecisionOrigin,
    DecisionRow,
    DocumentedEvent,
    FactorContext,
    HistoryPeriod,
    ParallelMove,
    ParallelPeer,
    PriceDecision,
    SeriesKind,
    Uncertainty,
)
from xray.core.errors import UnprocessableData
from xray.core.schemas import OBSERVED_FAMILY, DataContext, Provenance
from xray.modules.market_dna.estimate import CHANGE_TOL, MIN_INTERVALS, MODEL_VERSION, not_posted_note, wilson
from xray.modules.screening.stats.common import REGISTRY_SAMPLE, REGISTRY_SAMPLE_LABEL
from xray.modules.screening.stats.obs_series import (
    AVERAGE_PRICE_TYPES,
    FREQ_LABEL_UZ,
    FREQ_RANK,
    POSTED_PRICE_TYPES,
    RANGE_BOUND_PRICE_TYPES,
    TRANSACTION_PRICE_TYPES,
    AsOfCut,
    DatasetInfo,
    EntityInfo,
    Grid,
    as_of_reasons,
    cut_sql,
    entities,
    factor_scope,
    grid_for,
    has_evidence,
    lag_known,
    period_of,
    position_dates,
    publication_lags,
    require_dataset,
)

UPLOAD_SOURCE = "price_observation_csv"  # CSV v1 uploads (sources catalog)
FACTOR = "usd_uzs"
MIN_STEP_MOVES = 3
MAX_PEERS = 20
CADENCE_DAYS = {"day": 1, "week": 7, "month": 31}

EMPTY_HISTORY_UZ = "Bu do‘kon uchun kuzatuv yuklanmagan."
# The promo column: yes | no | unknown as in retail.observations, or the promotion's own text (e.g. "-10%"). Only a
# known no -> yes or yes -> no between adjacent periods is an event; unknown or empty never is.
PROMO_NO = frozenset({"no", "yo'q", "yoq", "false", "0", "нет", "йўқ"})
PROMO_UNKNOWN = frozenset({"", "unknown", "noma'lum", "null", "n/a", "-"})
PROMO_YES_WORDS = frozenset({"yes", "ha", "true", "1", "да", "ҳа"})
APOSTROPHES = str.maketrans({"‘": "'", "’": "'", "ʻ": "'", "ʼ": "'", "`": "'", "´": "'"})
ZERO_DISCOUNT = re.compile(r"[-+]?0+(?:[.,]0+)?\s*%?")

SERIES_KIND_LABELS_UZ: dict[str, str] = {
    "posted": "Sotuvchi e’lon qilgan narx",
    "published_bound": "E’lon qilingan chegara (kunlik minimal yoki maksimal narx): do‘konning o‘z narx siyosati emas",
    "published_quote": "Birja kotirovkasi (taklif yoki bitim narxi ekanligi ko‘rsatilmagan)",
    "transaction": "Bitim narxi (davr medianasi): sotuvchi e’lon qilgan narx emas",
}


@dataclass
class _Period:
    """One grid period of one entity: its median price and original rows."""

    key: date
    position: int
    price: float
    shown: date  # the latest observation date inside the period
    rows: list[DecisionRow] = field(default_factory=list)
    promo: Literal["yes", "no", "unknown"] = "unknown"
    promo_text: str = ""  # the promotion's own text when it is more than a yes
    events: list[tuple[str, str, str]] = field(default_factory=list)  # (type, note, source)
    distinct_prices: int = 1


@dataclass
class _Change:
    position: int
    pct: float
    log: float


def _promo(values: list[str]) -> tuple[Literal["yes", "no", "unknown"], str]:
    """A period's promo state from its rows: yes when any row says so, no when every row says no, else unknown."""
    texts = [v.strip() for v in values]

    def word(t: str) -> str:
        w = t.lower().translate(APOSTROPHES)
        return "0" if ZERO_DISCOUNT.fullmatch(w) else w  # "0%" is no discount

    yes = [t for t in texts if word(t) not in PROMO_NO | PROMO_UNKNOWN]
    if yes:
        own = next((t for t in yes if word(t) not in PROMO_YES_WORDS), "")
        return "yes", own
    if texts and all(word(t) in PROMO_NO for t in texts):
        return "no", ""
    return "unknown", ""


def _series_kind(price_type: str) -> SeriesKind:
    if price_type in POSTED_PRICE_TYPES:
        return "posted"
    if price_type in RANGE_BOUND_PRICE_TYPES:
        return "published_bound"
    if price_type == "exchange_quote":
        return "published_quote"
    if price_type in TRANSACTION_PRICE_TYPES:
        return "transaction"
    if price_type in AVERAGE_PRICE_TYPES:
        raise UnprocessableData(
            "O‘rtacha narx (tuman yoki shahar) do‘konning narx qarorlari tarixini bermaydi.",
            code="aggregate_not_a_store",
            extra={"price_type": price_type},
        )
    raise UnprocessableData(
        f"«{price_type}» narx turi uchun narx qarorlari tarixi tuzilmaydi.",
        code="unsupported_price_type",
        extra={"price_type": price_type},
    )


def _origin(con: duckdb.DuckDBPyConnection, info: DatasetInfo) -> tuple[DecisionOrigin, str]:
    row = con.execute(
        "SELECT source_id FROM meta.datasets WHERE dataset_id = ?", [info.dataset_id]
    ).fetchone()
    source_id = str(row[0]) if row else ""
    if info.provenance == Provenance.synthetic_evaluation.value:
        label = REGISTRY_SAMPLE_LABEL if info.dataset_id == REGISTRY_SAMPLE else f"Sun’iy sinov: {info.label}"
        return "synthetic_test", label
    if info.provenance == Provenance.simulation_output.value:
        return "computed_scenario", f"Hisoblangan ssenariy: {info.label}"
    if source_id == UPLOAD_SOURCE:
        return "uploaded", f"Yuklangan kuzatuv (CSV v1): {info.label}"
    if info.provenance == Provenance.observed_authorized.value:
        return "authorized_source", f"Ruxsat bilan olingan manba: {info.label}"
    return "public_source", f"Ochiq manba: {info.label}"


def _context(
    con: duckdb.DuckDBPyConnection, info: DatasetInfo, snapshot_id: str
) -> tuple[DataContext, date | None]:
    """The dataset's own class: decisions are observed changes, not estimates."""
    built_at, built_date = _context_built(con)
    context = DataContext(
        dataset_id=info.dataset_id,
        dataset_label=REGISTRY_SAMPLE_LABEL if info.dataset_id == REGISTRY_SAMPLE else info.label,
        provenance=Provenance(info.provenance),
        snapshot_id=snapshot_id,
        coverage_start=info.coverage_start,
        coverage_end=info.coverage_end,
        as_of=cast(datetime | None, built_at),
        notes=list(info.notes),
    )
    return context, built_date


NOT_ASSESSED_UZ = "Snapshot qurilgan sana yo‘q: kuzatuvning eskirganligi baholanmadi."


def staleness(as_of: date, built: date, freq: str) -> tuple[bool, str | None]:
    """Directive 05 item 7: stale when the latest observation is older than 2 × cadence + 7 days at the build date."""
    limit = 2 * CADENCE_DAYS[freq] + 7
    age = (built - as_of).days
    if age <= limit:
        return False, None
    return (
        True,
        f"Oxirgi kuzatuv {as_of:%d.%m.%Y}, snapshot {built:%d.%m.%Y} da qurilgan: {age} kun (chegara {limit} kun).",
    )


def snapshot_built(con: duckdb.DuckDBPyConnection) -> date | None:
    """The snapshot's build date, or None when the snapshot does not state it."""
    return _context_built(con)[1]


def _context_built(con: duckdb.DuckDBPyConnection) -> tuple[object, date | None]:
    built = con.execute("SELECT max(built_at) FROM meta.snapshot").fetchone()
    built_at = built[0] if built else None
    return built_at, built_at.date() if isinstance(built_at, datetime) else cast(date | None, built_at)


def _entity(known: dict[str, EntityInfo], entity_id: str, dataset_id: str) -> EntityInfo:
    entity = known.get(entity_id)
    if entity is None:
        raise UnprocessableData(
            f"«{entity_id}» birligi «{dataset_id}» to‘plamida yo‘q.",
            code="unknown_entity",
            extra={"entity_id": entity_id},
        )
    if entity.is_aggregate:
        raise UnprocessableData(
            "Tuman yoki shahar o‘rtachasidan do‘konning narx siyosati tuzilmaydi.",
            code="aggregate_not_a_store",
            extra={"entity_id": entity_id, "entity_type": entity.entity_type},
        )
    return entity


def _price_type(con: duckdb.DuckDBPyConnection, req: DecisionHistoryQuery, cut: AsOfCut | None) -> str | None:
    """The price type to read; None when the unit has no rows of this product and the product has several types (the
    history is empty whatever the type, so no choice is forced)."""
    product_types = [
        str(r[0])
        for r in con.execute(
            "SELECT DISTINCT price_type FROM obs.price_observations WHERE dataset_id = ? AND product_key = ? ORDER BY 1",
            [req.dataset_id, req.product_key],
        ).fetchall()
    ]
    if not product_types:
        raise UnprocessableData(
            f"«{req.product_key}» mahsuloti «{req.dataset_id}» to‘plamida yo‘q.",
            code="unknown_product_key",
            extra={"product_key": req.product_key},
        )
    if req.price_type is not None:
        if req.price_type not in product_types:
            raise UnprocessableData(
                f"«{req.price_type}» narx turi bu mahsulot uchun yo‘q.",
                code="unknown_price_type",
                extra={"known": ", ".join(product_types)},
            )
        return req.price_type
    join, clause, cut_params = cut_sql(cut)  # the choice is made on the rows available by the cut
    own = [
        str(r[0])
        for r in con.execute(
            f"SELECT DISTINCT price_type FROM obs.price_observations{join} WHERE dataset_id = ? AND product_key = ?"
            f" AND entity_id = ? AND eligible{clause} ORDER BY 1",
            [req.dataset_id, req.product_key, req.entity_id, *cut_params],
        ).fetchall()
    ]
    if not own:
        eligible = [
            str(r[0])
            for r in con.execute(
                f"SELECT DISTINCT price_type FROM obs.price_observations{join} WHERE dataset_id = ? AND product_key = ?"
                f" AND eligible{clause} ORDER BY 1",
                [req.dataset_id, req.product_key, *cut_params],
            ).fetchall()
        ]
        return eligible[0] if len(eligible) == 1 else None
    candidates = own
    if len(candidates) > 1:
        raise UnprocessableData(
            "Bir nechta narx turi bor: price_type ni tanlang (turlar aralashtirilmaydi).",
            code="price_type_required",
            extra={"known": ", ".join(candidates)},
        )
    return candidates[0]


def _freq(
    con: duckdb.DuckDBPyConnection, req: DecisionHistoryQuery, price_type: str, cut: AsOfCut | None
) -> str:
    """The source frequency: the entity's own rows first, else the product's; mixed resolves to the coarsest."""
    join, cut_clause, cut_params = cut_sql(cut)
    for clause, params in (
        (" AND entity_id = ?", [req.entity_id]),
        ("", []),
    ):
        rows = con.execute(
            f"SELECT DISTINCT freq FROM obs.price_observations{join} WHERE dataset_id = ? AND product_key = ?"
            f" AND price_type = ? AND eligible{clause}{cut_clause}",
            [req.dataset_id, req.product_key, price_type, *params, *cut_params],
        ).fetchall()
        freqs = [str(r[0]) for r in rows if str(r[0]) in FREQ_RANK]
        if freqs:
            return max(freqs, key=FREQ_RANK.__getitem__)
    return "day"


def _periods(
    con: duckdb.DuckDBPyConnection,
    grid: Grid,
    freq: str,
    where: str,
    params: list[object],
    with_events: bool,
    cut: AsOfCut | None,
) -> tuple[dict[str, list[_Period]], int]:
    """Per entity, its periods on the grid (ascending), and the count of rows on non-trading days (left out)."""
    # Documented events (CSV v1.1 omil_* columns) from obs.observation_evidence, snapshot contract 2.4.0; USING keeps
    # the unqualified scope columns unambiguous.
    events = ", e.event_type, e.event_note, e.event_source" if with_events else ""
    join = " LEFT JOIN obs.observation_evidence e USING (dataset_id, observation_id)" if with_events else ""
    cut_join, cut_clause, cut_params = cut_sql(cut)
    rows = con.execute(
        "SELECT entity_id, obs_date, observation_id, CAST(price AS VARCHAR), price_value, _file_id, _line,"
        f" coalesce(CAST(promo AS VARCHAR), ''){events} FROM obs.price_observations{join}{cut_join} WHERE {where}"
        f" AND eligible AND price_value > 0{cut_clause}"
        " ORDER BY entity_id, obs_date, observation_id",
        [*params, *cut_params],
    ).fetchall()
    grouped: dict[str, dict[date, list[tuple[object, ...]]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        grouped[str(r[0])][period_of(r[1], freq)].append(r)
    out: dict[str, list[_Period]] = {}
    off_grid = 0
    for entity_id, by_period in grouped.items():
        keys = sorted(by_period)
        positions = grid.index(keys)
        periods = []
        for key, pos in zip(keys, positions.tolist(), strict=True):
            members = by_period[key]
            if pos < 0:
                off_grid += len(members)
                continue
            values = [float(m[4]) for m in members]  # type: ignore[arg-type]
            promo, promo_text = _promo([str(m[7]) for m in members])
            period = _Period(
                key=key,
                position=int(pos),
                price=float(np.median(values)),
                shown=max(cast(date, m[1]) for m in members),
                rows=[
                    DecisionRow(
                        dataset_id=str(params[0]),
                        observation_id=str(m[2]),
                        obs_date=m[1],  # type: ignore[arg-type]
                        price=str(m[3]),
                        file_id=str(m[5]),
                        line=int(m[6]),  # type: ignore[call-overload]
                    )
                    for m in members
                ],
                promo=promo,
                promo_text=promo_text,
                distinct_prices=len({round(v, 6) for v in values}),
            )
            if with_events:
                period.events = [(str(m[8]), str(m[9] or ""), str(m[10] or "")) for m in members if m[8]]
            periods.append(period)
        out[entity_id] = periods
    return out, off_grid


def _changes(periods: list[_Period]) -> tuple[int, list[_Change]]:
    """Valid adjacent intervals and the changes among them (|Δlog p| > CHANGE_TOL)."""
    valid = 0
    changes = []
    for prev, cur in zip(periods, periods[1:], strict=False):
        if cur.position - prev.position != 1:
            continue
        valid += 1
        log = math.log(cur.price / prev.price)
        if abs(log) > CHANGE_TOL:
            changes.append(_Change(cur.position, 100.0 * (cur.price / prev.price - 1.0), log))
    return valid, changes


def _round(value: float | None, digits: int = 6) -> float | None:
    return None if value is None or not math.isfinite(value) else round(value, digits) + 0.0


def _share(count: int, n: int) -> tuple[float | None, Uncertainty | None]:
    if n < MIN_INTERVALS:
        return None, None
    low, high = wilson(count, n)
    return _round(count / n), Uncertainty(
        ci_low=_round(low), ci_high=_round(high), level=0.95, method="Wilson"
    )


def _factor_rows(
    con: duckdb.DuckDBPyConnection, info: DatasetInfo, cut: AsOfCut | None
) -> list[tuple[object, ...]]:
    scope, params = factor_scope(info)
    join, clause, cut_params = cut_sql(cut)  # the factor's own dataset decides its availability
    return con.execute(
        f"SELECT obs_date, value, unit, source_url, dataset_id, _file_id, _line FROM obs.factor_observations{join}"
        f" WHERE factor_id = ? AND {scope}{clause} ORDER BY obs_date, dataset_id",
        [FACTOR, *params, *cut_params],
    ).fetchall()


def _fx_context(factor: list[tuple[object, ...]], day: date) -> FactorContext | None:
    """The factor's observation on `day` and its change against the previous observation (one row per date)."""
    by_date: dict[date, tuple[object, ...]] = {}
    for r in factor:
        by_date.setdefault(r[0], r)  # type: ignore[arg-type]
    row = by_date.get(day)
    if row is None:
        return None
    earlier = [d for d in by_date if d < day]
    previous = max(earlier) if earlier else None
    change = None
    if previous is not None:
        before = float(by_date[previous][1])  # type: ignore[arg-type]
        change = _round(100.0 * (float(row[1]) / before - 1.0)) if before else None  # type: ignore[arg-type]
    return FactorContext(
        factor_id=FACTOR,
        obs_date=day,
        value=float(row[1]),  # type: ignore[arg-type]
        unit=str(row[2]),
        previous_date=previous,
        change_pct=change,
        dataset_id=str(row[4]),
        file_id=str(row[5]),
        line=int(row[6]),  # type: ignore[call-overload]
        source_url=str(row[3]) if row[3] else None,
    )


def _peer_question(label: str, day: date, direction: str, independent: int, siblings: int) -> str:
    """Reported only when at least one independent unit moved; the owner's other units are named, never counted."""
    way = "oshirdi" if direction == "up" else "pasaytirdi"
    own = (
        f" Egasining yana {siblings} ta birligi ham shu kuni {way}: bu markaziy narx qarori bo‘lishi mumkin, mustaqil "
        "harakat sifatida sanalmadi."
        if siblings
        else ""
    )
    return (
        f"{label} va yana {independent} ta mustaqil birlik {day:%d.%m.%Y} da narxni bir yo‘nalishda {way}. Shu sanada "
        "umumiy xarajat omili (ulgurji narx, kurs) yoki hujjatlangan sabab bormi? Asl satrlarni solishtiring; bu "
        f"tekshiriladigan savol, xulosa emas.{own}"
    )


def decision_history(ctx: AnalyticsContext, req: DecisionHistoryQuery) -> DecisionHistoryOut:
    con = ctx.duck()
    info = require_dataset(con, req.dataset_id)
    known = entities(con, req.dataset_id)
    entity = _entity(known, req.entity_id, req.dataset_id)
    cut = AsOfCut.of(con, req.as_of)
    chosen = _price_type(con, req, cut)
    origin, origin_label = _origin(con, info)
    context, built = _context(con, info, ctx.snapshot_id)
    if chosen is None:
        return _no_rows(con, req, entity, context, origin, origin_label, cut)
    price_type = chosen
    kind = _series_kind(price_type)
    freq = _freq(con, req, price_type, cut)
    grid = grid_for(con, info, freq)
    with_events = has_evidence(con)
    f = FREQ_LABEL_UZ[freq]
    limitations: list[str] = []
    if kind != "posted":
        limitations.append(not_posted_note(price_type))
    if kind == "published_bound":
        limitations.append(
            "Bu e’lon qilingan chegaraning o‘zgarishlar tarixi: do‘konning o‘z narx siyosati deb o‘qilmaydi."
        )

    by_entity, off_grid = _periods(
        con,
        grid,
        freq,
        "dataset_id = ? AND product_key = ? AND price_type = ? AND entity_id = ?",
        [req.dataset_id, req.product_key, price_type, req.entity_id],
        with_events,
        cut,
    )
    periods = by_entity.get(req.entity_id, [])
    if not periods:
        limitations.insert(0, EMPTY_HISTORY_UZ)
    unit_join, unit_clause, unit_params = cut_sql(cut)
    unit_row = con.execute(
        f"SELECT any_value(price_unit_label) FROM obs.price_observations{unit_join} WHERE dataset_id = ?"
        f" AND product_key = ? AND price_type = ?{unit_clause}",
        [req.dataset_id, req.product_key, price_type, *unit_params],
    ).fetchone()
    unit_label = str(unit_row[0]) if unit_row and unit_row[0] is not None else None

    valid, changes = _changes(periods)
    by_position = {p.position: p for p in periods}
    ups = [c for c in changes if c.log > 0]
    downs = [c for c in changes if c.log < 0]
    up_frequency, up_ci = _share(len(ups), valid)
    down_frequency, down_ci = _share(len(downs), valid)
    if periods and valid < MIN_INTERVALS:
        limitations.append(
            f"{valid} ta yaroqli ketma-ket interval ({f}): chastota kamida {MIN_INTERVALS} ta interval bilan beriladi."
        )

    def step(values: list[float]) -> float | None:
        return _round(float(np.median(values))) if len(values) >= MIN_STEP_MOVES else None

    abs_moves = [abs(by_position[c.position].price - by_position[c.position - 1].price) for c in changes]
    typical_pct = step([abs(c.pct) for c in changes])
    typical_abs = step(abs_moves)
    if periods and len(changes) < MIN_STEP_MOVES:
        limitations.append(
            f"{len(changes)} ta o‘zgarish: odatiy siljish kamida {MIN_STEP_MOVES} ta o‘zgarishdan."
        )

    factor = _factor_rows(con, info, cut)
    if not factor:
        limitations.append(
            "USD/UZS kursi bu ma’lumot sinfi uchun snapshotda yo‘q: kurs konteksti ko‘rsatilmaydi."
        )
    decisions: list[PriceDecision] = []
    run = 0
    run_start: date | None = None
    change_at = {c.position: c for c in changes}
    for prev, cur in zip(periods, periods[1:], strict=False):
        adjacent = cur.position - prev.position == 1
        c = change_at.get(cur.position) if adjacent else None
        if c is not None and c.log > 0:
            run += 1
            run_start = cur.shown if run == 1 else run_start
        else:
            run, run_start = 0, None
        if c is None:
            continue
        decisions.append(
            PriceDecision(
                obs_date=cur.shown,
                previous_date=prev.shown,
                previous_price=prev.price,
                price=cur.price,
                change=_round(cur.price - prev.price) or 0.0,
                change_pct=_round(c.pct) or 0.0,
                direction="up" if c.log > 0 else "down",
                consecutive_rises=run,
                rise_started=run_start,
                rows=prev.rows + cur.rows,
                usd_uzs=_fx_context(factor, cur.shown),
            )
        )

    events: list[DocumentedEvent] = []
    source_label = context.dataset_label
    for prev, cur in zip(periods, periods[1:], strict=False):
        if cur.position - prev.position != 1:
            continue  # across a gap the change date is unknown
        if prev.promo == "yes" and cur.promo == "no":
            named = f" «{prev.promo_text}»" if prev.promo_text else ""
            events.append(
                DocumentedEvent(
                    obs_date=cur.shown,
                    kind="promo_ended",
                    note_uz=f"Chegirma{named} tugadi: keyingi kuzatuvda chegirma yo‘q.",
                    source=f"{source_label}: promo ustuni",
                    rows=prev.rows + cur.rows,
                )
            )
        elif prev.promo == "no" and cur.promo == "yes":
            named = f": «{cur.promo_text}»" if cur.promo_text else ""
            events.append(
                DocumentedEvent(
                    obs_date=cur.shown,
                    kind="promo_started",
                    note_uz=f"Chegirma boshlandi{named}.",
                    source=f"{source_label}: promo ustuni",
                    rows=prev.rows + cur.rows,
                )
            )
    for p in periods:
        for event_type, note, source in p.events:
            events.append(
                DocumentedEvent(obs_date=p.shown, kind=event_type, note_uz=note, source=source, rows=p.rows)
            )
    events.sort(key=lambda e: e.obs_date)
    if not with_events:
        limitations.append(
            "Hujjatlangan hodisalar (omil turi, izohi, manbasi) uchun obs.observation_evidence jadvali snapshotda "
            "hali yo‘q (CSV v1.1, snapshot shartnomasi 2.4.0): faqat chegirma (promo) ustuni o‘qiladi."
        )

    parallel = _parallel_moves(
        con, grid, freq, req, price_type, entity, known, decisions, change_at, periods, cut
    )
    if parallel:
        limitations.append(
            "Parallel harakat — mutaxassis uchun tekshiriladigan savol: kelishuv yoki qoidabuzarlik xulosasi emas."
        )
    if off_grid:
        limitations.append(f"Savdo kuni bo‘lmagan sanalardagi {off_grid} ta kuzatuv hisobga olinmadi.")
    conflicts = sum(1 for p in periods if p.distinct_prices > 1)
    if conflicts:
        limitations.append(
            f"{conflicts} ta davrda bir nechta turli narx bor: davr narxi ularning medianasi, asl satrlar ko‘rsatiladi."
        )

    as_of = periods[-1].shown if periods else None
    stale, stale_reason = False, None
    reference = (
        req.as_of or built
    )  # staleness at the cutoff when one is asked, else at the snapshot's build date
    if as_of is not None and reference is None:
        limitations.append(NOT_ASSESSED_UZ)
    if as_of is not None and reference is not None:
        stale, stale_reason = staleness(as_of, reference, freq)
    reasons: list[str] = []
    if cut is not None:
        limitations.append(
            _cut_note(cut, lag_known(*publication_lags(con, cut, [req.dataset_id])[req.dataset_id]), freq)
        )
        used = [r for p in periods for r in p.rows] + [
            r for m in parallel for peer in m.peers for r in peer.rows
        ]
        reasons = as_of_reasons(
            con,
            cut,
            [req.dataset_id, *(str(f[4]) for f in factor)],
            [r.file_id for r in used] + [str(f[5]) for f in factor],
        )
    return DecisionHistoryOut(
        context=context,
        origin=origin,
        origin_label_uz=origin_label,
        series_kind=kind,
        series_kind_label_uz=SERIES_KIND_LABELS_UZ[kind],
        entity_id=entity.entity_id,
        entity_label=entity.display_label,
        owner_id=_owner(entity, context),
        product_key=req.product_key,
        price_type=price_type,
        unit_label=unit_label,
        freq=freq,  # type: ignore[arg-type]
        first_date=periods[0].shown if periods else None,
        last_date=as_of,
        as_of=as_of,
        stale=stale,
        stale_reason_uz=stale_reason,
        observations=sum(len(p.rows) for p in periods),
        valid_intervals=valid,
        changes=len(changes),
        ups=len(ups),
        downs=len(downs),
        unchanged=valid - len(changes),
        up_frequency=up_frequency,
        up_frequency_ci=up_ci,
        down_frequency=down_frequency,
        down_frequency_ci=down_ci,
        typical_step_pct=typical_pct,
        typical_step_abs=typical_abs,
        median_up_pct=step([c.pct for c in ups]),
        median_down_pct=step([c.pct for c in downs]),
        decisions=decisions,
        events=events,
        parallel_moves=parallel,
        model_version=MODEL_VERSION,
        limitations=limitations,
        periods=[
            HistoryPeriod(
                period=p.shown,
                price=p.price,
                observation_ids=[r.observation_id for r in p.rows],
                missing_from=(
                    position_dates(grid, [periods[i - 1].position + 1])[0]
                    if i > 0 and p.position - periods[i - 1].position > 1
                    else None
                ),
            )
            for i, p in enumerate(periods)
        ],
        requested_as_of=req.as_of,
        retrospective=bool(reasons),
        retrospective_reasons_uz=reasons,
    )


def _cut_note(cut: AsOfCut, known: bool, freq: str) -> str:
    """The cutoff as the dataset's own availability decides it: its stated lag, else the end of each period."""
    head = f"Holat {cut.as_of:%d.%m.%Y} sanasida maʼlum bo‘lgan kuzatuvlar bo‘yicha (xray.warehouse.asof)"
    if known:
        return f"{head}: to‘plamning e’lon qilingan nashr kechikishi bilan."
    if freq == "day":
        return (
            f"{head}: nashr kechikishi ko‘rsatilmagan, kuzatuv ertasi kundan maʼlum hisoblanadi, shuning uchun shu "
            "sananing o‘zi emas, oldingi kungacha bo‘lgan kuzatuvlar kiradi."
        )
    period = "haftasi" if freq == "week" else "oyi"
    return (
        f"{head}: nashr kechikishi ko‘rsatilmagan, kuzatuv o‘z {period} tugagach maʼlum hisoblanadi, shuning uchun "
        "hali tugamagan davr kirmaydi."
    )


def _no_rows_cut_note(
    con: duckdb.DuckDBPyConnection, req: DecisionHistoryQuery, cut: AsOfCut, freqs: list[str]
) -> str:
    freq = max(freqs, key=FREQ_RANK.__getitem__) if freqs else "day"
    return _cut_note(cut, lag_known(*publication_lags(con, cut, [req.dataset_id])[req.dataset_id]), freq)


def _owner(entity: EntityInfo, context: DataContext) -> str | None:
    """A verified owner, named for observed sources only: sample and simulated sellers appear as codes alone."""
    return entity.owner_id if entity.owner_verified and context.provenance.value in OBSERVED_FAMILY else None


def _no_rows(
    con: duckdb.DuckDBPyConnection,
    req: DecisionHistoryQuery,
    entity: EntityInfo,
    context: DataContext,
    origin: DecisionOrigin,
    origin_label: str,
    cut: AsOfCut | None,
) -> DecisionHistoryOut:
    """The unit has no rows of a product with several price types: an empty history, no series kind chosen."""
    join, clause, cut_params = cut_sql(cut)
    freqs = [
        str(r[0])
        for r in con.execute(
            f"SELECT DISTINCT freq FROM obs.price_observations{join} WHERE dataset_id = ? AND product_key = ?"
            f" AND eligible{clause}",
            [req.dataset_id, req.product_key, *cut_params],
        ).fetchall()
        if str(r[0]) in FREQ_RANK
    ]
    reasons = as_of_reasons(con, cut, [req.dataset_id], []) if cut is not None else []
    return DecisionHistoryOut(
        context=context,
        origin=origin,
        origin_label_uz=origin_label,
        series_kind=None,
        series_kind_label_uz="Narx turi tanlanmagan: bu birlikda mahsulot kuzatuvi yo‘q.",
        entity_id=entity.entity_id,
        entity_label=entity.display_label,
        owner_id=_owner(entity, context),
        product_key=req.product_key,
        price_type=None,
        unit_label=None,
        freq=max(freqs, key=FREQ_RANK.__getitem__) if freqs else "day",  # type: ignore[arg-type]
        first_date=None,
        last_date=None,
        as_of=None,
        stale=False,
        stale_reason_uz=None,
        observations=0,
        valid_intervals=0,
        changes=0,
        ups=0,
        downs=0,
        unchanged=0,
        up_frequency=None,
        up_frequency_ci=None,
        down_frequency=None,
        down_frequency_ci=None,
        typical_step_pct=None,
        typical_step_abs=None,
        median_up_pct=None,
        median_down_pct=None,
        decisions=[],
        events=[],
        parallel_moves=[],
        model_version=MODEL_VERSION,
        limitations=[
            EMPTY_HISTORY_UZ,
            *([_no_rows_cut_note(con, req, cut, freqs)] if cut is not None else []),
        ],
        requested_as_of=req.as_of,
        retrospective=bool(reasons),
        retrospective_reasons_uz=reasons,
    )


def _tail(probs: list[float], x: int) -> float:
    """P(at least x successes) of independent Bernoulli trials with these probabilities (Poisson-binomial)."""
    dist = [1.0]
    for q in probs:
        nxt = [0.0] * (len(dist) + 1)
        for k, mass in enumerate(dist):
            nxt[k] += mass * (1.0 - q)
            nxt[k + 1] += mass * q
        dist = nxt
    return float(min(1.0, sum(dist[x:])))


def _parallel_moves(
    con: duckdb.DuckDBPyConnection,
    grid: Grid,
    freq: str,
    req: DecisionHistoryQuery,
    price_type: str,
    entity: EntityInfo,
    known: dict[str, EntityInfo],
    decisions: list[PriceDecision],
    change_at: dict[int, _Change],
    periods: list[_Period],
    cut: AsOfCut | None,
) -> list[ParallelMove]:
    """Same-way moves by independent units beyond chance: each unit's chance of moving that way in a period is its own
    rate (1 − Π(1 − p) over its entities, conservative); a period is reported when P(at least the observed count) is
    below 0.05 / the series' decisions (Bonferroni). Verified siblings are listed, never counted."""
    if not decisions:
        return []
    peers_periods, _ = _periods(
        con,
        grid,
        freq,
        "dataset_id = ? AND product_key = ? AND price_type = ? AND entity_id <> ?",
        [req.dataset_id, req.product_key, price_type, req.entity_id],
        False,
        cut,
    )
    own_unit = entity.competitor_unit
    stats: dict[str, tuple[EntityInfo, set[int], dict[int, _Change], dict[int, _Period], float, float]] = {}
    for peer_id, peer_periods in peers_periods.items():
        peer = known.get(peer_id)
        if peer is None or peer.is_aggregate:
            continue
        valid, peer_changes = _changes(peer_periods)
        if valid < MIN_INTERVALS:
            continue
        by_pos = {p.position: p for p in peer_periods}
        valid_positions = {p.position for p in peer_periods if p.position - 1 in by_pos}
        up = sum(1 for c in peer_changes if c.log > 0) / valid
        down = sum(1 for c in peer_changes if c.log < 0) / valid
        stats[peer_id] = (peer, valid_positions, {c.position: c for c in peer_changes}, by_pos, up, down)
    threshold = 0.05 / len(decisions)
    moves = []
    for period in periods:
        own = change_at.get(period.position)
        if own is None:
            continue
        up_move = own.log > 0
        units: dict[str, list[float]] = defaultdict(list)
        moved_units: set[str] = set()
        listed: list[ParallelPeer] = []
        for peer, valid_positions, moved_at, by_pos, up, down in stats.values():
            if period.position not in valid_positions:
                continue
            c = moved_at.get(period.position)
            same_way = c is not None and (c.log > 0) == up_move
            sibling = peer.competitor_unit == own_unit
            if not sibling:
                units[peer.competitor_unit].append(up if up_move else down)
                if same_way:
                    moved_units.add(peer.competitor_unit)
            if same_way and c is not None:
                rows = by_pos[period.position - 1].rows + by_pos[period.position].rows
                listed.append(
                    ParallelPeer(
                        entity_id=peer.entity_id,
                        entity_label=peer.display_label,
                        change_pct=_round(c.pct) or 0.0,
                        same_owner=sibling,
                        rows=rows,
                    )
                )
        if not moved_units:
            continue
        probs = [1.0 - math.prod(1.0 - q for q in qs) for qs in units.values()]
        p_value = _tail(probs, len(moved_units))
        if p_value > threshold:
            continue
        listed.sort(key=lambda peer: peer.entity_id)
        direction: Literal["up", "down"] = "up" if up_move else "down"
        moves.append(
            ParallelMove(
                obs_date=period.shown,
                direction=direction,
                change_pct=_round(own.pct) or 0.0,
                peers=listed[:MAX_PEERS],
                peers_total=len(listed),
                independent_peers=len(moved_units),
                expected_same_way=_round(sum(probs)) or 0.0,
                p_value=float(f"{p_value:.6g}"),  # significant digits: small p-values keep their precision
                question_uz=_peer_question(
                    entity.display_label,
                    period.shown,
                    direction,
                    len(moved_units),
                    sum(1 for peer in listed if peer.same_owner),
                ),
            )
        )
    return moves
