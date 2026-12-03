"""AnalyticResult views over stored run artefacts: price paths with intervals, baseline comparison and paged
simulated observations. Every number is read from the artefact of a finished run; nothing is recomputed from the
model, so a result is reproducible from the stored outputs and their sha256."""

from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from typing import Any, Literal
from uuid import UUID

import numpy as np
import pandas as pd
from pydantic import Field
from sqlalchemy import Connection, select

from xray.contracts.analytics import StrictModel
from xray.contracts.results import (
    AnalyticResult,
    ColumnRole,
    ColumnType,
    Fact,
    MethodInfo,
    QualityReport,
    SourceRef,
)
from xray.contracts.simulation import ScenarioSpecV1
from xray.core.errors import UnprocessableData
from xray.core.schemas import ApiModel, DataContext, Eligibility, Provenance
from xray.core.timeutil import utcnow
from xray.db.schema import sim
from xray.modules.screening.signals.common import col, table
from xray.modules.simulation.artifacts import open_artifact
from xray.modules.simulation.runs import get_run_row, get_scenario_row, scenario_for_baseline, split_spec

LABEL = "Simulyatsiya — virtual bozor (V-agentlar)"
NOTE_VIRTUAL = "Simulyatsiya natijasi: virtual agentlar, haqiqiy korxonalar va haqiqiy narxlar emas."
NOTE_NOT_FORECAST = (
    "Kontrfaktual ssenariy: mustaqil tasdiqlanmagan bashorat modeli emas, kelajak narxlari prognozi sifatida "
    "talqin qilinmaydi."
)
MIN_REPLICATES_95 = 40
NOTE_MONTE_CARLO = (
    "Oraliqlar — replikatsiyalar orasidagi 2,5–97,5 persentil: faqat Monte-Karlo shovqini, parametrlar noaniqligi "
    f"kiritilmagan; «95% oraliq» deb faqat kamida {MIN_REPLICATES_95} replikatsiyada ataladi."
)


def interval_label(replicates: int) -> str:
    return (
        "95% oraliq (Monte-Karlo)"
        if replicates >= MIN_REPLICATES_95
        else f"{replicates} replikatsiya oralig‘i"
    )


def uz_number(value: float, decimals: int = 0) -> str:
    """Uzbek style: a space between thousands, a decimal comma (1 541 365 364; 492,06; −0,125)."""
    text = f"{abs(value):,.{decimals}f}".replace(",", " ").replace(".", ",")
    return f"−{text}" if value < 0 and text.strip("0, ") else text


def interval_note(replicates: int, lo: float, hi: float, decimals: int = 0) -> str:
    return f"{interval_label(replicates)}: {uz_number(lo, decimals)} … {uz_number(hi, decimals)}"


NOTE_CHANGE_FREQ = (
    "Kunlik narx o‘zgarish chastotasi kunlik sotuvchi ma’lumoti bilan tasdiqlanmagan: ssenariy farazi."
)


def sim_context(run_row: dict[str, Any]) -> DataContext:
    return DataContext(
        dataset_id=f"sim:{run_row['id']}",
        dataset_label=LABEL,
        provenance=Provenance.simulation_output,
        snapshot_id=None,
        as_of=run_row.get("finished_at"),
        notes=[NOTE_VIRTUAL, NOTE_NOT_FORECAST],
    )


class ResultsQuery(StrictModel):
    product_key: list[str] = Field(default_factory=list, max_length=30)
    freq: Literal["day", "week"] = "week"


class CompareRequest(StrictModel):
    baseline_run_id: str
    scenario_run_id: str
    product_key: list[str] = Field(default_factory=list, max_length=30)
    freq: Literal["day", "week"] = "week"


class ObservationsQuery(StrictModel):
    replicate: int = Field(default=0, ge=0)
    product_key: str | None = None
    entity_id: str | None = None
    region_id: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


class SimObservation(ApiModel):
    dataset_id: str
    data_class: str
    observation_id: str
    obs_date: date
    entity_id: str
    owner_id: str | None
    branch_id: str | None
    product_key: str
    region_id: str | None
    price_type: str
    price_value: float
    price_unit_label: str
    quantity: float | None
    promo: str | None
    source_file_id: str
    source_line: int


class ObservationPage(ApiModel):
    items: list[SimObservation]
    total: int
    limit: int
    offset: int
    data_class: Literal["simulation_output"] = "simulation_output"


RUN_METHOD = MethodInfo(
    method_id="market_digital_twin",
    version="1",
    description_uz=(
        "Vektorlashtirilgan kunlik model: tashqi omillar → ulgurji → tannarx → zaxira → talab → narx siyosati "
        "(log P* = log C + log(1+ustama), qisman moslashish, menyu xarajati chegarasi, assimetriya, kechikish) → "
        "taqsimot → zaxira. Oraliq — replikatsiyalar bo‘yicha 2,5–97,5 persentil."
    ),
)


GENERIC_PRICE_UNIT = "so‘m/birlik"


def _summary_unit(run_row: dict[str, Any]) -> str | None:
    unit = (run_row.get("summary") or {}).get("unit")
    return unit if isinstance(unit, str) and unit else None


def row_unit(run_row: dict[str, Any]) -> str:
    """The price unit a run records in its summary (the showcase does), else so‘m/birlik. Labels only."""
    return _summary_unit(run_row) or GENERIC_PRICE_UNIT


def unit_for_products(records: list[dict[str, Any]], products: list[str]) -> str:
    """The one unit that a parameter set gives the price levels of all the products (price_level:<product>, else the
    generic price_level), else so‘m/birlik when they differ."""
    by_name = {r.get("name"): r.get("unit") for r in records if isinstance(r, dict)}
    generic = by_name.get("price_level") or GENERIC_PRICE_UNIT
    units = {by_name.get(f"price_level:{p}") or generic for p in products}
    return units.pop() if len(units) == 1 else GENERIC_PRICE_UNIT


def run_price_unit(conn: Connection, run_row: dict[str, Any]) -> str:
    """The unit of a run's prices, for labels only: the summary's unit, else the unit its parameter set gives the
    price levels of its products (a calibrated set carries so‘m/kg), else so‘m/birlik."""
    recorded = _summary_unit(run_row)
    if recorded:
        return recorded
    set_id = (run_row.get("summary") or {}).get("parameter_set_id")
    if not set_id:
        return GENERIC_PRICE_UNIT
    records = conn.execute(
        select(sim.parameter_sets.c.parameters).where(sim.parameter_sets.c.id == UUID(str(set_id)))
    ).scalar_one_or_none()
    stored = conn.execute(
        select(sim.scenarios.c.spec).where(sim.scenarios.c.id == run_row["scenario_id"])
    ).scalar_one_or_none()
    if not records or stored is None:
        return GENERIC_PRICE_UNIT
    spec, _ = split_spec(stored)
    return unit_for_products(list(records), list(spec.products))


def quantity_unit(price_unit: str) -> str:
    """The quantity unit that goes with a price unit: so‘m/kg → kg; otherwise birlik."""
    head, _, tail = price_unit.partition("/")
    return tail if head == "so‘m" and tail else "birlik"


def _require_artifact(row: dict[str, Any]) -> str:
    if row["status"] != "succeeded" or not row.get("artifact_key"):
        raise UnprocessableData("Hisob hali tugallanmagan.", code="run_not_ready")
    return str(row["artifact_key"])


def _period(frame: pd.DataFrame, freq: str) -> pd.DataFrame:
    dates = pd.to_datetime(frame["obs_date"])
    if freq == "week":
        frame = frame.assign(period=(dates - pd.to_timedelta(dates.dt.weekday, unit="D")).dt.date)
    else:
        frame = frame.assign(period=dates.dt.date)
    return frame


def _product_day(key: str, products: list[str]) -> tuple[pd.DataFrame, dict[str, Any]]:
    con = open_artifact(key)
    try:
        where, params = "", []
        if products:
            where = f"WHERE p.product_key IN ({', '.join('?' * len(products))})"
            params = list(products)
        frame = con.execute(
            f"SELECT p.*, CAST(d.obs_date AS DATE) AS obs_date FROM sim.product_day p "
            f"JOIN sim.dates d ON d.day = p.day {where}",
            params,
        ).df()
        factors = con.execute(
            "SELECT f.*, CAST(d.obs_date AS DATE) AS obs_date FROM sim.factor_day f JOIN sim.dates d ON d.day = f.day"
        ).df()
        regions = con.execute(
            f"SELECT p.replicate, p.product_key, p.region_id, p.price_mean, p.n_active, p.sales, "
            f"CAST(d.obs_date AS DATE) AS obs_date FROM sim.region_day p JOIN sim.dates d ON d.day = p.day {where}",
            params,
        ).df()
        checks = con.execute(
            "SELECT name, min(value) AS lo, max(value) AS hi, avg(value) AS mean FROM sim.checks "
            "GROUP BY name"
        ).df()
        wholesale = con.execute(
            f"SELECT p.replicate, p.product_key, p.wholesale_index, CAST(d.obs_date AS DATE) AS obs_date "
            f"FROM sim.wholesale_day p JOIN sim.dates d ON d.day = p.day {where}",
            params,
        ).df()
        meta = con.execute("SELECT * FROM meta.run").df().iloc[0].to_dict()
    finally:
        con.close()
    meta["factors"] = factors
    meta["regions"] = regions
    meta["wholesale"] = wholesale
    meta["checks"] = checks
    return frame, meta


def _interval(values: pd.Series) -> tuple[float | None, float | None, float | None]:
    v = values.to_numpy(dtype=float)
    v = v[np.isfinite(v)]
    if not len(v):
        return None, None, None
    return float(v.mean()), float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))


def _per_replicate(frame: pd.DataFrame) -> pd.DataFrame:
    """Per product, period and replicate: the period mean of the daily sales-weighted price and the rest."""
    return (
        frame.groupby(["product_key", "period", "replicate"])
        .agg(
            price_wavg=("price_wavg", "mean"),
            price_p10=("price_p10", "mean"),
            price_p90=("price_p90", "mean"),
            sales=("sales", "sum"),
            expenditure=("expenditure", "sum"),
            cost_mean=("cost_mean", "mean"),
            price_changes=("price_changes", "sum"),
            n_active=("n_active", "mean"),
        )
        .reset_index()
    )


def run_results(run_row: dict[str, Any], q: ResultsQuery, unit: str | None = None) -> AnalyticResult:
    key = _require_artifact(run_row)
    frame, meta = _product_day(key, q.product_key)
    frame = _period(frame, q.freq)
    per_rep = _per_replicate(frame)  # then across replicates
    rows = []
    for (product, period), part in per_rep.groupby(["product_key", "period"], sort=True):
        mean, lo, hi = _interval(part["price_wavg"])
        rows.append(
            [
                product,
                period,
                mean,
                lo,
                hi,
                float(part["price_p10"].mean()),
                float(part["price_p90"].mean()),
                float(part["sales"].mean()),
                float(part["expenditure"].mean()),
                float(part["cost_mean"].mean()),
                float(part["price_changes"].mean()),
                float(part["n_active"].mean()),
                int(part["replicate"].nunique()),
            ]
        )
    unit = unit or row_unit(run_row)
    qunit = quantity_unit(unit)
    columns = [
        col("product_key", ColumnType.string, ColumnRole.identifier, "Mahsulot"),
        col("period", ColumnType.date, ColumnRole.dimension, "Hafta" if q.freq == "week" else "Kun"),
        col(
            "price_wavg", ColumnType.number, ColumnRole.measure, "Savdo bilan tortilgan narx (o‘rtacha)", unit
        ),
        col("price_wavg_lo", ColumnType.number, ColumnRole.measure, "Narx — 2,5% (replikatsiyalar)", unit),
        col("price_wavg_hi", ColumnType.number, ColumnRole.measure, "Narx — 97,5% (replikatsiyalar)", unit),
        col("price_p10", ColumnType.number, ColumnRole.measure, "Agentlar narxi — 10-persentil", unit),
        col("price_p90", ColumnType.number, ColumnRole.measure, "Agentlar narxi — 90-persentil", unit),
        col("sales", ColumnType.number, ColumnRole.measure, "Simulyatsiya savdosi", qunit),
        col("expenditure", ColumnType.number, ColumnRole.measure, "Simulyatsiya xarajati", "so‘m"),
        col("cost_mean", ColumnType.number, ColumnRole.measure, "O‘rtacha tannarx", unit),
        col("price_changes", ColumnType.number, ColumnRole.measure, "Narx o‘zgarishlari", "agent-kun"),
        col("n_active", ColumnType.number, ColumnRole.measure, "Faol agentlar", "agent"),
        col("replicates", ColumnType.integer, ColumnRole.annotation, "Replikatsiyalar"),
    ]
    factors = _period(meta["factors"], q.freq)
    frows = []
    for period, part in factors.groupby("period", sort=True):
        per = part.groupby("replicate")[["usd_uzs", "price_level_cost", "fuel_index"]].mean()
        fx, fx_lo, fx_hi = _interval(per["usd_uzs"])
        frows.append(
            [period, fx, fx_lo, fx_hi, float(per["price_level_cost"].mean()), float(per["fuel_index"].mean())]
        )
    fcols = [
        col("period", ColumnType.date, ColumnRole.dimension, "Davr"),
        col("usd_uzs", ColumnType.number, ColumnRole.measure, "USD/UZS (simulyatsiya)", "so‘m/USD"),
        col("usd_uzs_lo", ColumnType.number, ColumnRole.measure, "USD/UZS — 2,5%", "so‘m/USD"),
        col("usd_uzs_hi", ColumnType.number, ColumnRole.measure, "USD/UZS — 97,5%", "so‘m/USD"),
        col(
            "price_level_cost",
            ColumnType.number,
            ColumnRole.measure,
            "Umumiy narx darajasi (xarajat)",
            "indeks",
        ),
        col("fuel_index", ColumnType.number, ColumnRole.measure, "Yoqilg‘i va transport indeksi", "indeks"),
    ]
    regions = _period(meta["regions"], q.freq)
    rrows = []
    if not regions.empty:
        per_region = (
            regions.groupby(["product_key", "region_id", "period", "replicate"])
            .agg(price_mean=("price_mean", "mean"), n_active=("n_active", "mean"), sales=("sales", "sum"))
            .reset_index()
        )
        for (product, region, period), part in per_region.groupby(
            ["product_key", "region_id", "period"], sort=True
        ):
            mean, lo, hi = _interval(part["price_mean"])
            rrows.append(
                [
                    product,
                    region,
                    period,
                    mean,
                    lo,
                    hi,
                    float(part["n_active"].mean()),
                    float(part["sales"].mean()),
                ]
            )
    rcols = [
        col("product_key", ColumnType.string, ColumnRole.identifier, "Mahsulot"),
        col("region_id", ColumnType.string, ColumnRole.dimension, "Hudud (virtual)"),
        col("period", ColumnType.date, ColumnRole.dimension, "Hafta" if q.freq == "week" else "Kun"),
        col("price_mean", ColumnType.number, ColumnRole.measure, "Hudud o‘rtacha narxi", unit),
        col("price_mean_lo", ColumnType.number, ColumnRole.measure, "Hudud narxi — 2,5%", unit),
        col("price_mean_hi", ColumnType.number, ColumnRole.measure, "Hudud narxi — 97,5%", unit),
        col("n_active", ColumnType.number, ColumnRole.measure, "Faol agentlar", "agent"),
        col("sales", ColumnType.number, ColumnRole.measure, "Simulyatsiya savdosi", qunit),
    ]
    crows, ccols = _chain_table(frame, meta["wholesale"], q.freq, unit)
    checks = {r["name"]: r for r in meta["checks"].to_dict("records")}
    facts = [
        Fact(name="replicates", label_uz="Replikatsiyalar", value=int(meta["replicates"]), unit="ta"),
        Fact(name="agents", label_uz="Virtual agentlar", value=int(run_row["n_agents"]), unit="agent"),
        Fact(
            name="min_price",
            label_uz="Eng kichik narx (tekshiruv)",
            value=_num(checks, "min_price", "lo"),
            unit=unit,
        ),
        Fact(
            name="min_quantity",
            label_uz="Eng kichik miqdor (tekshiruv)",
            value=_num(checks, "min_quantity", "lo"),
            unit=qunit,
        ),
        Fact(
            name="inventory_identity_residual",
            label_uz="Zaxira balansi qoldig‘i (max)",
            value=_num(checks, "max_inventory_identity_residual", "hi"),
            unit=qunit,
        ),
        Fact(
            name="price_change_frequency",
            label_uz="Kunlik narx o‘zgarish chastotasi",
            value=_num(checks, f"price_change_frequency_{run_row['role']}", "mean"),
            unit="ulush",
            note=NOTE_CHANGE_FREQ,
        ),
    ]
    return AnalyticResult(
        kind="simulation.run_results",
        title_uz="Simulyatsiya: narx yo‘llari",
        context=sim_context(run_row),
        params=q.model_dump(mode="json"),
        eligibility=Eligibility(eligible=bool(rows)),
        tables=[
            table("price_paths", "Narx yo‘llari va oraliqlari", columns, rows),
            table("factors", "Tashqi omillar yo‘li", fcols, frows),
            table("region_paths", "Hududlar bo‘yicha narx tarqalishi", rcols, rrows),
            table(
                "chain_paths", "Narx zanjiri: ulgurji indeks → tannarx tarkibi → javon narxi", ccols, crows
            ),
        ],
        facts=facts,
        quality=QualityReport(
            eligible_observations=len(frame),
            limitations=[NOTE_VIRTUAL, NOTE_NOT_FORECAST, NOTE_CHANGE_FREQ, NOTE_MONTE_CARLO],
        ),
        method=RUN_METHOD,
        source_refs=[_ref(run_row, "sim.product_day", len(frame))],
        computed_at=utcnow(),
    )


COST_PARTS = ("cost_procurement", "cost_distribution", "cost_operating")


def _chain_table(
    frame: pd.DataFrame, wholesale: pd.DataFrame, freq: str, unit: str
) -> tuple[list[list[Any]], list[Any]]:
    """Per product and period: wholesale index (replicate interval), the cost components as the engine forms them
    (artefacts written before engine 1.x lack them: null), mean cost and the sales-weighted shelf price."""
    parts = [c for c in COST_PARTS if c in frame.columns]
    w = _period(wholesale, freq).groupby(["product_key", "period", "replicate"])["wholesale_index"].mean()
    agg = {c: (c, "mean") for c in ("cost_mean", "price_wavg", *parts)}
    per_rep = frame.groupby(["product_key", "period", "replicate"]).agg(**agg).join(w).reset_index()
    rows = []
    for (product, period), part in per_rep.groupby(["product_key", "period"], sort=True):
        mean, lo, hi = _interval(part["wholesale_index"])
        rows.append(
            [
                product,
                period,
                mean,
                lo,
                hi,
                *[float(part[c].mean()) if c in parts else None for c in COST_PARTS],
                float(part["cost_mean"].mean()),
                float(part["price_wavg"].mean()),
            ]
        )
    columns = [
        col("product_key", ColumnType.string, ColumnRole.identifier, "Mahsulot"),
        col("period", ColumnType.date, ColumnRole.dimension, "Hafta" if freq == "week" else "Kun"),
        col(
            "wholesale_index",
            ColumnType.number,
            ColumnRole.measure,
            "Ulgurji narx indeksi (boshida 1)",
            "indeks",
        ),
        col("wholesale_index_lo", ColumnType.number, ColumnRole.measure, "Ulgurji indeks — 2,5%", "indeks"),
        col("wholesale_index_hi", ColumnType.number, ColumnRole.measure, "Ulgurji indeks — 97,5%", "indeks"),
        col("cost_procurement", ColumnType.number, ColumnRole.measure, "Xarid tannarxi (ulgurji)", unit),
        col(
            "cost_distribution",
            ColumnType.number,
            ColumnRole.measure,
            "Tarqatish (yoqilg‘i, transport)",
            unit,
        ),
        col("cost_operating", ColumnType.number, ColumnRole.measure, "Do‘kon xarajatlari", unit),
        col("cost_mean", ColumnType.number, ColumnRole.measure, "Jami tannarx", unit),
        col("price_wavg", ColumnType.number, ColumnRole.measure, "Javon narxi (savdo bilan tortilgan)", unit),
    ]
    return rows, columns


def _num(checks: dict[str, Any], name: str, field: str) -> float | None:
    row = checks.get(name)
    if row is None:
        return None
    value = float(row[field])
    return value if np.isfinite(value) else None


def _ref(run_row: dict[str, Any], tbl: str, count: int) -> SourceRef:
    return SourceRef(
        dataset_id=f"sim:{run_row['id']}",
        provenance=Provenance.simulation_output,
        table=tbl,
        observation_count=count,
        method_id=RUN_METHOD.method_id,
        method_version=run_row["engine_version"],
        filters={"artifact_sha256": run_row["artifact_sha256"]},
    )


RUN_FIELDS_EQUAL = ("seed", "horizon_days", "n_agents", "n_products", "parameter_set_id", "engine_version")
SPEC_FIELDS_EQUAL = ("products", "regions", "start_date", "population", "demand", "pricing", "replicates")


def comparability_differences(base_row: dict[str, Any], scen_row: dict[str, Any]) -> list[str]:
    """What differs between two unpaired runs besides the treatment (shocks, coordination tests)."""
    out = [k for k in RUN_FIELDS_EQUAL if str(base_row.get(k)) != str(scen_row.get(k))]
    b, s = base_row.get("scenario_spec") or {}, scen_row.get("scenario_spec") or {}
    return out + [f"spec.{k}" for k in SPEC_FIELDS_EQUAL if b.get(k) != s.get(k)]


def compare_runs(
    base_row: dict[str, Any], scen_row: dict[str, Any], req: CompareRequest, unit: str | None = None
) -> AnalyticResult:
    """Scenario minus baseline per product and period, paired by replicate (common random numbers)."""
    for row in (base_row, scen_row):
        _require_artifact(row)
    paired = scen_row["paired_run_id"] == base_row["id"]
    differences = [] if paired else comparability_differences(base_row, scen_row)
    if differences:
        raise UnprocessableData(
            "Hisoblar taqqoslanmaydi: faqat zarbalar va sinov mexanizmlari farq qilishi mumkin; farq: "
            + ", ".join(differences),
            code="runs_not_comparable",
        )
    base, _ = _product_day(base_row["artifact_key"], req.product_key)
    scen, _ = _product_day(scen_row["artifact_key"], req.product_key)
    keys = ["replicate", "product_key", "day"]
    merged = base[[*keys, "obs_date", "price_wavg", "sales", "expenditure"]].merge(
        scen[[*keys, "price_wavg", "sales", "expenditure"]], on=keys, suffixes=("_b", "_s")
    )
    merged = _period(merged, req.freq)
    per = (
        merged.groupby(["product_key", "period", "replicate"])
        .agg(
            pb=("price_wavg_b", "mean"),
            ps=("price_wavg_s", "mean"),
            qb=("sales_b", "sum"),
            qs=("sales_s", "sum"),
        )
        .reset_index()
    )
    per["diff"] = per["ps"] - per["pb"]
    per["diff_pct"] = 100.0 * (per["ps"] / per["pb"] - 1.0)
    per["q_diff_pct"] = 100.0 * (per["qs"] / per["qb"].where(per["qb"] > 0) - 1.0)
    rows = []
    for (product, period), part in per.groupby(["product_key", "period"], sort=True):
        d, d_lo, d_hi = _interval(part["diff"])
        dp, dp_lo, dp_hi = _interval(part["diff_pct"])
        qd, _, _ = _interval(part["q_diff_pct"])
        rows.append(
            [
                product,
                period,
                float(part["pb"].mean()),
                float(part["ps"].mean()),
                d,
                d_lo,
                d_hi,
                dp,
                dp_lo,
                dp_hi,
                qd,
                int(part["replicate"].nunique()),
            ]
        )
    unit = unit or row_unit(scen_row)
    columns = [
        col("product_key", ColumnType.string, ColumnRole.identifier, "Mahsulot"),
        col("period", ColumnType.date, ColumnRole.dimension, "Davr"),
        col("price_baseline", ColumnType.number, ColumnRole.measure, "Bazaviy narx", unit),
        col("price_scenario", ColumnType.number, ColumnRole.measure, "Ssenariy narxi", unit),
        col("diff", ColumnType.number, ColumnRole.measure, "Farq", unit),
        col("diff_lo", ColumnType.number, ColumnRole.measure, "Farq — 2,5%", unit),
        col("diff_hi", ColumnType.number, ColumnRole.measure, "Farq — 97,5%", unit),
        col("diff_pct", ColumnType.number, ColumnRole.measure, "Farq", "%"),
        col("diff_pct_lo", ColumnType.number, ColumnRole.measure, "Farq — 2,5%", "%"),
        col("diff_pct_hi", ColumnType.number, ColumnRole.measure, "Farq — 97,5%", "%"),
        col("quantity_diff_pct", ColumnType.number, ColumnRole.measure, "Miqdor farqi", "%"),
        col("replicates", ColumnType.integer, ColumnRole.annotation, "Juftlangan replikatsiyalar"),
    ]
    last = per[per["period"] == per["period"].max()] if not per.empty else per
    d_last, lo_last, hi_last = (
        _interval(last.groupby("replicate")["diff_pct"].mean()) if not last.empty else (None, None, None)
    )
    n_rep = int(last["replicate"].nunique()) if not last.empty else 0
    return AnalyticResult(
        kind="simulation.compare",
        title_uz="Bazaviy va ssenariy farqi",
        context=sim_context(scen_row),
        params=req.model_dump(mode="json"),
        eligibility=Eligibility(eligible=bool(rows)),
        tables=[table("differences", "Ssenariy − bazaviy", columns, rows)],
        facts=[
            Fact(name="paired", label_uz="Bir xil tasodifiy sonlar bilan juftlangan", value=paired),
            Fact(
                name="final_period_diff_pct",
                label_uz="Oxirgi davrdagi narx farqi",
                value=d_last,
                unit="%",
                note=interval_note(n_rep, lo_last, hi_last, 3)
                if lo_last is not None and hi_last is not None
                else None,
            ),
        ],
        quality=QualityReport(
            eligible_observations=len(merged),
            limitations=[NOTE_VIRTUAL, NOTE_NOT_FORECAST, NOTE_MONTE_CARLO],
        ),
        method=RUN_METHOD,
        source_refs=[
            _ref(base_row, "sim.product_day", len(base)),
            _ref(scen_row, "sim.product_day", len(scen)),
        ],
        computed_at=utcnow(),
    )


def observations_page(run_row: dict[str, Any], q: ObservationsQuery) -> ObservationPage:
    key = _require_artifact(run_row)
    where: list[str] = ["replicate = ?"]
    params: list[object] = [q.replicate]
    for column, value in (
        ("product_key", q.product_key),
        ("entity_id", q.entity_id),
        ("region_id", q.region_id),
    ):
        if value is not None:
            where.append(f"{column} = ?")
            params.append(value)
    if q.date_from is not None:
        where.append("obs_date >= ?")
        params.append(q.date_from)
    if q.date_to is not None:
        where.append("obs_date <= ?")
        params.append(q.date_to)
    clause = " AND ".join(where)
    con = open_artifact(key)
    try:
        count_row = con.execute(
            f"SELECT count(*) FROM obs.price_observations WHERE {clause}", params
        ).fetchone()
        total = int(count_row[0]) if count_row else 0
        rows = con.execute(
            f"""SELECT dataset_id, data_class, observation_id, obs_date, entity_id, owner_id, branch_id, product_key,
                region_id, price_type, price_value, price_unit_label, CAST(quantity AS DOUBLE), promo, _file_id, _line
                FROM obs.price_observations WHERE {clause} ORDER BY _line LIMIT ? OFFSET ?""",
            [*params, q.limit, q.offset],
        ).fetchall()
    finally:
        con.close()
    names = list(SimObservation.model_fields)
    return ObservationPage(
        items=[SimObservation(**dict(zip(names, r, strict=True))) for r in rows],
        total=total,
        limit=q.limit,
        offset=q.offset,
    )


def run_cards(run_row: dict[str, Any]) -> AnalyticResult:
    """Detector cards stored in the run artefact (detector output only; the truth is never part of an artefact)."""
    from xray.modules.simulation.evaluation.detect import read_cards

    key = _require_artifact(run_row)
    con = open_artifact(key)
    try:
        cards = read_cards(con)
        start = con.execute("SELECT CAST(min(obs_date) AS DATE) FROM sim.dates").fetchone()
    finally:
        con.close()
    first = start[0] if start else None
    rows = [
        [
            r["detector"],
            int(r["replicate"]),
            int(r["rank"]),
            r["product_key"],
            r["direction"],
            first + timedelta(days=int(r["start_day"])) if first else None,
            first + timedelta(days=int(r["end_day"])) if first else None,
            len(r["units"]),
            ", ".join(r["units"]),
            r["d_pp"],
            bool(r["control_moved"]),
            bool(r["repeated"]),
        ]
        for r in cards.to_dict("records")
    ]
    columns = [
        col("detector", ColumnType.string, ColumnRole.dimension, "Detektor"),
        col("replicate", ColumnType.integer, ColumnRole.dimension, "Replikatsiya"),
        col("rank", ColumnType.integer, ColumnRole.annotation, "Navbat o‘rni"),
        col("product_key", ColumnType.string, ColumnRole.identifier, "Mahsulot"),
        col("direction", ColumnType.string, ColumnRole.dimension, "Yo‘nalish"),
        col("start_date", ColumnType.date, ColumnRole.dimension, "Boshlanish"),
        col("end_date", ColumnType.date, ColumnRole.dimension, "Tugash"),
        col("units", ColumnType.integer, ColumnRole.measure, "Birliklar soni", "ta"),
        col("unit_ids", ColumnType.string, ColumnRole.annotation, "Birliklar (virtual kodlar)"),
        col("d_pp", ColumnType.number, ColumnRole.measure, "d (guruh − nazorat)", "f.p."),
        col("control_moved", ColumnType.boolean, ColumnRole.annotation, "Nazorat ham siljigan"),
        col("repeated", ColumnType.boolean, ColumnRole.annotation, "Takroriy"),
    ]
    return AnalyticResult(
        kind="simulation.cards",
        title_uz="Simulyatsiya: detektor kartalari",
        context=sim_context(run_row),
        params={},
        eligibility=Eligibility(eligible=True),
        tables=[table("cards", "Detektor kartalari (tartib — ehtimol emas)", columns, rows)],
        facts=[Fact(name="cards", label_uz="Kartalar", value=len(rows), unit="ta")],
        quality=QualityReport(
            eligible_observations=len(rows),
            limitations=[
                NOTE_VIRTUAL,
                "Statistik signal — tahlilchi uchun yo‘nalish, qoidabuzarlik xulosasi emas.",
            ],
        ),
        method=RUN_METHOD,
        source_refs=[_ref(run_row, "eval.cards", len(rows))],
        computed_at=utcnow(),
    )


class PathPoint(ApiModel):
    product_key: str
    period: date
    price_wavg: float | None  # mean across replicates of the period's sales-weighted price
    price_wavg_lo: float | None  # 2.5th percentile across replicates
    price_wavg_hi: float | None  # 97.5th percentile across replicates
    price_p10: float | None  # agents' 10th percentile, mean across replicates (dispersion, not an interval)
    price_p90: float | None
    replicates: int
    # cumulative change from the base period, per replicate against its own base: 100 x (P_t,r / P_0,r - 1); then
    # the mean and the 2.5/97.5th percentiles across replicates. 0 in the base period; None where no replicate has a
    # base (no sales in the base period) -- never re-based on a later period
    change_pct: float | None
    change_pct_lo: float | None
    change_pct_hi: float | None
    change_replicates: int  # replicates with a base, i.e. in the change band


class RunPaths(ApiModel):
    """A finished run's simulated price paths with what identifies the run, for a counterfactual comparison
    (directive 07): the stored spec and its sha256 let a caller check that the run belongs to the spec it issued."""

    run_id: str
    role: str  # baseline | scenario
    status: str
    paired_run_id: str | None  # a scenario's baseline, or a baseline's scenario (common random numbers)
    scenario_id: str  # the stored spec's id
    spec: ScenarioSpecV1
    spec_sha256: str  # sha256 of the stored spec (canonical JSON, evaluation mechanisms included)
    engine_version: str
    parameter_set_id: str | None
    seed: str
    replicates: int
    artifact_sha256: str | None
    freq: Literal["day", "week"]
    base_period: date  # the period holding the spec's day 0 (start_date); for weeks its Monday, possibly a partial week
    unit: str
    interval_label: str
    data_class: Literal["simulation_output"] = "simulation_output"
    notes: list[str]
    paths: list[PathPoint]


def spec_sha256(stored: dict[str, Any]) -> str:
    canonical = json.dumps(stored, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def run_paths(
    conn: Connection,
    run_id: UUID | str,
    *,
    product_keys: list[str] | None = None,
    freq: Literal["day", "week"] = "day",
) -> RunPaths:
    """Read from the stored artefact only (nothing is re-simulated). NotFound for an unknown run; UnprocessableData
    run_not_ready unless the run succeeded."""
    row = get_run_row(conn, UUID(str(run_id)))
    key = _require_artifact(row)
    stored = get_scenario_row(conn, row["scenario_id"])["spec"]
    spec, _ = split_spec(stored)
    if row["role"] == "scenario":
        paired = row["paired_run_id"]
    else:
        partner = scenario_for_baseline(conn, row["id"])
        paired = partner["id"] if partner else None
    frame, meta = _product_day(key, list(product_keys or []))
    per_rep = _per_replicate(_period(frame, freq))
    base_period = _period(pd.DataFrame({"obs_date": [spec.start_date]}), freq)["period"].iloc[0]
    base = per_rep.loc[per_rep["period"] == base_period, ["product_key", "replicate", "price_wavg"]].rename(
        columns={"price_wavg": "base_wavg"}
    )
    per_rep = per_rep.merge(base, on=["product_key", "replicate"], how="left")
    ok = np.isfinite(per_rep["base_wavg"].to_numpy(float)) & (per_rep["base_wavg"].to_numpy(float) > 0)
    per_rep["change_pct"] = np.where(
        ok,
        100.0 * (per_rep["price_wavg"].to_numpy(float) / per_rep["base_wavg"].to_numpy(float) - 1.0),
        np.nan,
    )
    points = []
    for (product, period), part in per_rep.groupby(["product_key", "period"], sort=True):
        mean, lo, hi = _interval(part["price_wavg"])
        change, change_lo, change_hi = _interval(part["change_pct"])
        points.append(
            PathPoint(
                product_key=str(product),
                period=period,
                price_wavg=mean,
                price_wavg_lo=lo,
                price_wavg_hi=hi,
                price_p10=float(part["price_p10"].mean()),
                price_p90=float(part["price_p90"].mean()),
                replicates=int(part["replicate"].nunique()),
                change_pct=change,
                change_pct_lo=change_lo,
                change_pct_hi=change_hi,
                change_replicates=int(np.isfinite(part["change_pct"].to_numpy(float)).sum()),
            )
        )
    replicates = int(meta["replicates"])  # from the artefact, as run_results reads it
    return RunPaths(
        run_id=str(row["id"]),
        role=row["role"],
        status=row["status"],
        paired_run_id=str(paired) if paired else None,
        scenario_id=str(row["scenario_id"]),
        spec=spec,
        spec_sha256=spec_sha256(stored),
        engine_version=row["engine_version"],
        parameter_set_id=str(row["parameter_set_id"]) if row["parameter_set_id"] else None,
        seed=str(row["seed"]),
        replicates=replicates,
        artifact_sha256=row["artifact_sha256"],
        freq=freq,
        base_period=base_period,
        unit=run_price_unit(conn, row),
        interval_label=interval_label(replicates),
        notes=[NOTE_VIRTUAL, NOTE_NOT_FORECAST, NOTE_MONTE_CARLO],
        paths=points,
    )
