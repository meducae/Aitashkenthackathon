"""Conditional one-month price scenario per observed seller (method `conditional_price_scenario`, version 1).

A deterministic what-if over observed per-entity daily prices of one dataset, product and price type (today: the
uzex.uz open-window published daily bounds per seller, wholesale exchange prices, never retail prices; uploaded
price observations; directive 06's synthetic test scenario, labelled synthetic). The result carries the base
dataset's class in its context, and the computed columns are marked simulation_output:

    scenario_i = base_i x (1 + m_i / 100),   m_i = s x fx + (1 - s) x local + internal_i

  base_i      the entity's observed price on the base day (as_of); no price that day: excluded and counted
  s           the FX-exposed cost share (import share); default the active parameter set's `import_share` with its
              record, an explicit value is a user assumption
  fx          change of FX-exposed costs, percent (a USD/UZS change passed through in full)
  local       change of the remaining costs, percent: a local cost assumption, not official inflation
  internal_i  the chosen entity's own change, percent; 0 for every other entity
The two cost shares are disjoint and pass through in full within the month (a stated assumption).

Optional historical-step rule: threshold_i = median |r| of the entity's non-zero daily changes r = 100 (p1/p0 - 1)
between consecutive trading days of the dataset calendar (|r| > 0.01 %) up to the base day, at least
MIN_HISTORY_MOVES of them. With the rule on, |m_i| < threshold_i keeps the base price; fewer moves: no result, with
the reason. Observations never change; the scenario is labelled simulation_output and is not a forecast."""

from __future__ import annotations

import statistics
from datetime import date, timedelta
from typing import Any, Literal

import pandas as pd
from pydantic import Field, model_validator
from sqlalchemy import Connection

from xray.contracts.analytics import AnalyticsContext, StrictModel
from xray.contracts.results import (
    AnalyticResult,
    ColumnRole,
    ColumnType,
    Fact,
    MethodInfo,
    QualityReport,
    SourceRef,
)
from xray.core.errors import UnprocessableData
from xray.core.schemas import DataContext, Eligibility, Provenance
from xray.core.timeutil import utcnow
from xray.modules.screening.signals.common import col, display_label, require_dataset, table
from xray.modules.simulation.calibration.targets import OBSERVED, trading_days
from xray.modules.simulation.parameters_api import current_parameters

KIND = "simulation.price_scenario"
TITLE = "Bir oylik shartli narx ssenariysi"
LOOKBACK_DAYS = 90
MIN_HISTORY_MOVES = 3
NONZERO_PCT = 0.01  # |r| above 0.01 % is a move
PRICE_TYPES = ("range_min", "range_max", "retail_shelf")
PRICE_TYPE_UZ = {
    "range_min": "sotuvchi · e’lon qilingan minimal narx",
    "range_max": "sotuvchi · e’lon qilingan maksimal narx",
    "retail_shelf": "sotuvchi · javondagi narx",
}
BASE_CLASSES = (*OBSERVED, "synthetic_evaluation")  # never simulation output or estimates as a base
NOTE_SCENARIO_CLASS_UZ = (
    "Asos narxlar — ko‘rsatilgan ma’lumotlar to‘plamidan (sinfi yuqorida). Ssenariy ustunlari hisoblangan "
    "(simulation_output): kuzatuv emas."
)
NOTE_SYNTHETIC_UZ = "Sun’iy sinov ma’lumoti: haqiqiy sotuvchilar va haqiqiy narxlar emas."

METHOD = MethodInfo(
    method_id="conditional_price_scenario",
    version="1",
    description_uz=(
        "Har bir sotuvchi uchun: ssenariy narxi = asos narx × (1 + (s·valyuta + (1−s)·mahalliy + ichki) / 100); "
        "s — valyutaga bog‘liq xarajat ulushi, ichki o‘zgarish faqat tanlangan sotuvchiga. Asos — asos kunidagi "
        "kuzatilgan narx. Ixtiyoriy tarixiy qadam qoidasi: modellangan |o‘zgarish| sotuvchining nol bo‘lmagan kunlik "
        "o‘zgarishlari medianasidan kichik bo‘lsa, narx o‘zgarmaydi."
    ),
    parameters={
        "lookback_days": LOOKBACK_DAYS,
        "min_history_moves": MIN_HISTORY_MOVES,
        "nonzero_pct": NONZERO_PCT,
    },
    requirements={
        "base": "Sotuvchi darajasidagi kunlik narxlar: kuzatilgan yoki belgilangan sun’iy sinov ma’lumoti; "
        "simulyatsiya natijasi yoki baholangan qiymat emas.",
        "positive": "Asos narx musbat; har bir sotuvchi uchun jami o‘zgarish −100% dan katta.",
        "base_day": "Asos kunida narxi bo‘lmagan sotuvchi chiqariladi va sanaladi.",
        "unit": "Bir qatorda bitta o‘lchov birligi.",
    },
)

NOTES_UZ = [
    "Bir oylik shartli hisob («agar … bo‘lsa»): prognoz emas. Kuzatilgan narxlar o‘zgarmaydi; ssenariy narxlari "
    "alohida, simulyatsiya natijasi sifatida ko‘rsatiladi.",
    "«Mahalliy xarajat» — foydalanuvchi kiritgan mahalliy xarajat farazi, rasmiy inflyatsiya emas (inflyatsiya "
    "indeksi o‘z birligi, davri, manbasi va bog‘lash modelini talab qiladi).",
    "Xarajat o‘zgarishlari oy ichida narxga to‘liq o‘tadi deb faraz qilinadi; ustama va talab o‘zgarmaydi.",
]
NOTE_WHOLESALE_UZ = "Birja (ulgurji) narxlari: chakana narx emas."
_NONZERO_UZ = f"{NONZERO_PCT:g}".replace(".", ",")
NOTE_THRESHOLD_UZ = (
    "Tarixiy qadam qoidasi taxminiy: bir oylik modellangan o‘zgarish sotuvchining kunlik qadami (ketma-ket savdo "
    "kunlari orasidagi nol bo‘lmagan o‘zgarishlar medianasi) bilan solishtiriladi; "
    f"{_NONZERO_UZ} % dan oshmagan harakatlar hisobga olinmaydi; kam savdo qiladigan sotuvchida natija ko‘pincha "
    "berilmaydi."
)


class PriceScenarioRequest(StrictModel):
    dataset_id: str = Field(min_length=1, max_length=120)
    product_key: str = Field(min_length=1, max_length=200)
    price_type: Literal["range_min", "range_max", "retail_shelf"]
    as_of: date | None = None  # default: the latest day with prices
    fx_pct: float = Field(default=0.0, ge=-90.0, le=500.0)
    local_cost_pct: float = Field(default=0.0, ge=-90.0, le=500.0)
    internal_pct: float = Field(default=0.0, ge=-90.0, le=500.0)
    chosen_entity_id: str | None = Field(default=None, max_length=200)
    import_share_pct: float | None = Field(default=None, ge=0.0, le=100.0)  # None: the active parameter set
    use_history_threshold: bool = False

    @model_validator(mode="after")
    def _check(self) -> PriceScenarioRequest:
        if self.internal_pct != 0 and not self.chosen_entity_id:
            raise ValueError("internal_pct needs chosen_entity_id")
        return self


ENTITY_COLUMNS = [
    col("entity_id", ColumnType.string, ColumnRole.identifier, "Sotuvchi"),
    col("base_date", ColumnType.date, ColumnRole.dimension, "Asos kuni"),
    col("base_price", ColumnType.number, ColumnRole.measure, "Asos narx (kuzatilgan)"),
    col("unit", ColumnType.string, ColumnRole.annotation, "Birlik"),
    col("modelled_change_pct", ColumnType.number, ColumnRole.measure, "Modellangan o‘zgarish", "%"),
    col("scenario_price", ColumnType.number, ColumnRole.measure, "Ssenariy narxi (hisoblangan, shartli)"),
    col("diff", ColumnType.number, ColumnRole.measure, "Farq (hisoblangan)"),
    col("diff_pct", ColumnType.number, ColumnRole.measure, "Farq (hisoblangan)", "%"),
    col("threshold_pct", ColumnType.number, ColumnRole.measure, "Tarixiy qadam (median |r|)", "%"),
    col("history_moves", ColumnType.integer, ColumnRole.measure, "Nol bo‘lmagan kunlik o‘zgarishlar", "ta"),
    col("status", ColumnType.string, ColumnRole.annotation, "Holat"),
    col("internal_applied", ColumnType.boolean, ColumnRole.annotation, "Ichki o‘zgarish qo‘llandi"),
]
ASSUMPTION_COLUMNS = [
    col("name", ColumnType.string, ColumnRole.identifier, "Kiritma"),
    col("value", ColumnType.number, ColumnRole.measure, "Qiymat"),
    col("unit", ColumnType.string, ColumnRole.annotation, "Birlik"),
    col("source", ColumnType.string, ColumnRole.annotation, "Manba"),
]
LOOKBACK_COLUMNS = [
    col("obs_date", ColumnType.date, ColumnRole.dimension, "Kun"),
    col("price", ColumnType.number, ColumnRole.measure, "Kuzatilgan narx"),
    col("data_class", ColumnType.string, ColumnRole.annotation, "Ma’lumot sinfi"),
    col("source_file_id", ColumnType.string, ColumnRole.identifier, "Manba fayl"),
    col("source_line", ColumnType.integer, ColumnRole.identifier, "Manba satri"),
]


def _series(con: Any, req: PriceScenarioRequest, data_class: str) -> pd.DataFrame:
    """The dataset's rows of its own class only (one class per analysis)."""
    agg = "min" if req.price_type == "range_min" else "max" if req.price_type == "range_max" else "median"
    frame = con.execute(
        f"SELECT entity_id, CAST(obs_date AS DATE) AS d, {agg}(price_value) AS price, any_value(unit) AS unit, "
        "count(DISTINCT unit) AS units, any_value(data_class) AS data_class, min(_file_id) AS source_file_id, "
        "min(_line) AS source_line, count(*) AS n_obs FROM obs.price_observations WHERE dataset_id = ? "
        "AND product_key = ? AND price_type = ? AND freq = 'day' AND eligible AND data_class = ? AND price_value > 0 "
        + ("AND obs_date <= ? " if req.as_of else "")
        + "GROUP BY entity_id, d ORDER BY entity_id, d",
        [req.dataset_id, req.product_key, req.price_type, data_class, *([req.as_of] if req.as_of else [])],
    ).df()
    frame["d"] = pd.to_datetime(frame["d"]).dt.date
    return frame


def _threshold(rows: pd.DataFrame, position: dict[date, int]) -> tuple[float | None, int]:
    values = dict(zip(rows["d"], rows["price"].astype(float), strict=True))
    moves = []
    for d0, d1 in zip(rows["d"].iloc[:-1], rows["d"].iloc[1:], strict=True):
        if position[d1] - position[d0] != 1 or values[d0] <= 0:
            continue
        r = 100.0 * (values[d1] / values[d0] - 1.0)
        if abs(r) > NONZERO_PCT:
            moves.append(abs(r))
    return (statistics.median(moves) if len(moves) >= MIN_HISTORY_MOVES else None), len(moves)


def price_scenario(ctx: AnalyticsContext, conn: Connection, req: PriceScenarioRequest) -> AnalyticResult:
    con = ctx.duck()
    info = require_dataset(con, req.dataset_id)
    if info.provenance.value not in BASE_CLASSES:
        raise UnprocessableData(
            "Shartli ssenariy asosi kuzatilgan yoki sun’iy sinov narxlari bo‘lishi kerak (bu to‘plam: "
            f"{info.provenance.value}).",
            code="base_class_not_allowed",
        )
    frame = _series(con, req, info.provenance.value)
    params = req.model_dump(mode="json")
    if frame.empty:
        raise UnprocessableData(
            "Tanlangan mahsulot va narx turi bo‘yicha kunlik kuzatuv yo‘q.", code="no_prices"
        )
    if int(frame["units"].max()) > 1 or frame["unit"].nunique() > 1:
        raise UnprocessableData("Qatorda bir nechta o‘lchov birligi: aralashtirilmaydi.", code="mixed_units")
    as_of = req.as_of or max(frame["d"])
    unit = str(frame["unit"].iloc[0])
    window_start = as_of - timedelta(days=LOOKBACK_DAYS)
    recent = frame[frame["d"] >= window_start]
    entities = sorted(recent["entity_id"].astype(str).unique())
    if req.chosen_entity_id and req.chosen_entity_id not in entities:
        raise UnprocessableData("Tanlangan sotuvchi oxirgi 90 kunda kuzatilmagan.", code="unknown_entity")

    if req.import_share_pct is not None:
        share = req.import_share_pct / 100.0
        share_source = "foydalanuvchi farazi"
        share_record: dict[str, Any] | None = None
    else:
        active = current_parameters(conn)
        share_record = next(p for p in active.parameters if p["name"] == "import_share")
        share = float(share_record["value"])
        share_source = (
            f"parametrlar to‘plami {active.id or 'boshlang‘ich ro‘yxat'}: {share_record.get('identifiability')}"
            f"{', ' + str(share_record['source']) if share_record.get('source') else ''}"
        )

    m_common = share * req.fx_pct + (1.0 - share) * req.local_cost_pct
    if min(m_common, m_common + (req.internal_pct if req.chosen_entity_id else 0.0)) <= -100.0:
        raise UnprocessableData(
            "Jami modellangan o‘zgarish −100% yoki undan past: ssenariy narxi musbat bo‘lmaydi.",
            code="scenario_price_not_positive",
        )
    days, basis = trading_days(con, req.dataset_id, set(frame["d"]))
    position = {d: i for i, d in enumerate(days)}
    rows: list[list[Any]] = []
    counts = {"applied": 0, "below_threshold_kept": 0, "insufficient_history": 0, "no_price_on_day": 0}
    pairs: list[tuple[float, float]] = []
    for entity in entities:
        own = frame[frame["entity_id"].astype(str) == entity]
        on_day = own[own["d"] == as_of]
        internal = req.internal_pct if entity == req.chosen_entity_id else 0.0
        m = m_common + internal
        threshold, n_moves = _threshold(own[own["d"] <= as_of], position)
        if on_day.empty:
            counts["no_price_on_day"] += 1
            rows.append(
                [entity, None, None, unit, m, None, None, None, threshold, n_moves, "no_price_on_day", False]
            )
            continue
        base = float(on_day["price"].iloc[0])
        if req.use_history_threshold and threshold is None:
            status, scenario = "insufficient_history", None
        elif req.use_history_threshold and threshold is not None and abs(m) < threshold:
            status, scenario = "below_threshold_kept", base
        else:
            status, scenario = "applied", base * (1.0 + m / 100.0)
        counts[status] += 1
        if scenario is not None:
            pairs.append((base, scenario))
        rows.append(
            [
                entity,
                as_of,
                base,
                unit,
                m,
                scenario,
                None if scenario is None else scenario - base,
                None if scenario is None else 100.0 * (scenario / base - 1.0),
                threshold,
                n_moves,
                status,
                status == "applied" and internal != 0.0,
            ]
        )
    covered = len(entities) - counts["no_price_on_day"]
    assumptions = [
        ["fx_pct", req.fx_pct, "%", "foydalanuvchi farazi: valyutaga bog‘liq xarajatlar o‘zgarishi"],
        [
            "local_cost_pct",
            req.local_cost_pct,
            "%",
            "foydalanuvchi farazi: mahalliy xarajat (inflyatsiya emas)",
        ],
        ["internal_pct", req.internal_pct, "%", f"foydalanuvchi farazi: faqat {req.chosen_entity_id or '—'}"],
        ["import_share_pct", 100.0 * share, "%", share_source],
    ]
    lookback: list[list[Any]] = []
    if req.chosen_entity_id:
        own = recent[recent["entity_id"].astype(str) == req.chosen_entity_id]
        lookback = [
            [r.d, float(r.price), r.data_class, r.source_file_id, int(r.source_line)]
            for r in own[own["d"] <= as_of].itertuples(index=False)
        ]
    mean_base = statistics.fmean(b for b, _ in pairs) if pairs else None
    mean_scen = statistics.fmean(s for _, s in pairs) if pairs else None
    notes = [NOTE_SCENARIO_CLASS_UZ, *NOTES_UZ]
    if req.use_history_threshold:
        notes.append(NOTE_THRESHOLD_UZ)
    if req.price_type in ("range_min", "range_max") and info.provenance.value in OBSERVED:
        notes.insert(0, NOTE_WHOLESALE_UZ)
    if info.provenance == Provenance.synthetic_evaluation:
        notes.insert(0, NOTE_SYNTHETIC_UZ)
    reasons = []
    if counts["insufficient_history"]:
        reasons.append(
            f"{counts['insufficient_history']} sotuvchida tarixiy qadam uchun kamida {MIN_HISTORY_MOVES} ta nol "
            "bo‘lmagan kunlik o‘zgarish yo‘q: natija berilmadi."
        )
    if counts["no_price_on_day"]:
        reasons.append(f"{counts['no_price_on_day']} sotuvchining asos kunida narxi yo‘q: chiqarildi.")
    return AnalyticResult(
        kind=KIND,
        title_uz=TITLE,
        # the base dataset's class and label; the computed columns are marked by the scenario_data_class fact
        context=DataContext(
            dataset_id=req.dataset_id,
            dataset_label=f"{display_label(info)} · {PRICE_TYPE_UZ[req.price_type]}",
            provenance=info.provenance,
            snapshot_id=ctx.snapshot_id,
            coverage_start=window_start,
            coverage_end=as_of,
            notes=notes,
        ),
        params=params | {"as_of": as_of.isoformat(), "import_share_pct": 100.0 * share},
        eligibility=Eligibility(eligible=bool(pairs), reasons=reasons, requirements=METHOD.requirements),
        tables=[
            table("entities", "Sotuvchilar: asos va shartli ssenariy", ENTITY_COLUMNS, rows),
            table("assumptions", "Kiritmalar va ularning manbasi", ASSUMPTION_COLUMNS, assumptions),
            table(
                "lookback", "Tanlangan sotuvchining kuzatilgan narxlari (90 kun)", LOOKBACK_COLUMNS, lookback
            ),
        ],
        facts=[
            Fact(name="covered", label_uz="Asos kunida narxi bor sotuvchilar", value=covered, unit="ta"),
            Fact(
                name="entities",
                label_uz="Oxirgi 90 kunda kuzatilgan sotuvchilar",
                value=len(entities),
                unit="ta",
            ),
            Fact(name="mean_base", label_uz="O‘rtacha asos narx (teng vazn)", value=mean_base, unit=unit),
            Fact(
                name="mean_scenario",
                label_uz="O‘rtacha ssenariy narxi (teng vazn)",
                value=mean_scen,
                unit=unit,
            ),
            Fact(name="import_share_pct", label_uz="Valyutaga bog‘liq ulush", value=100.0 * share, unit="%"),
            Fact(
                name="scenario_data_class",
                label_uz="Ssenariy ustunlari sinfi (hisoblangan)",
                value=Provenance.simulation_output.value,
            ),
        ],
        quality=QualityReport(
            eligible_observations=len(pairs),  # sellers with a scenario price
            excluded_observations=counts["no_price_on_day"] + counts["insufficient_history"],
            exclusion_reasons={
                k: counts[k] for k in ("no_price_on_day", "insufficient_history") if counts[k]
            },
            coverage={"calendar": basis, "status_counts": counts, "import_share_record": share_record},
            limitations=notes,
        ),
        method=METHOD,
        source_refs=[
            SourceRef(
                dataset_id=req.dataset_id,
                provenance=info.provenance,
                snapshot_id=ctx.snapshot_id,
                table="obs.price_observations",
                observation_count=int(recent["n_obs"].sum()),
                period_start=window_start,
                period_end=as_of,
                filters={"product_key": req.product_key, "price_type": req.price_type, "freq": "day"},
                method_id=METHOD.method_id,
                method_version=METHOD.version,
            )
        ],
        computed_at=utcnow(),
    )
