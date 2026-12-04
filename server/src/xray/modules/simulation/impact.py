"""Consumer impact of a paired baseline and scenario run (directive 04, consumer_impact_engine), computed only from
the stored artefact of the scenario run (sim.impact_region_day), so every value is reproducible.

Per replicate, product, region and day the engine stored, over agents active in both variants:
  q_ref             Q_reference = the baseline run's simulated quantities (data class simulation_output; never real
                    sales volumes)
  fixed_basket_diff sum (P_scenario - P_baseline) x Q_reference
  exp_baseline      sum P_baseline x Q_baseline   (simulated expenditure)
  exp_scenario      sum P_scenario x Q_scenario
  q_baseline, q_scenario
  dcs               consumer surplus change on the scenario's constant-elasticity demand curve:
                    -A (P_s^(e+1) - P_b^(e+1)) / (e+1), A = Q_s / P_s^e  (e = -1: -A ln(P_s / P_b)); not defined for the
                    logit model (reported as unavailable)

Reported per group with the mean across replicates and the 2.5th-97.5th percentile across replicates: Monte Carlo
noise only (parameters fixed); labelled a 95 % interval only with at least MIN_REPLICATES_95 replicates.
Per-unit impact = fixed_basket_diff / q_ref. The illustrative basket multiplies the per-unit impact by an explicitly
stated number of units per day; it is labelled illustrative, not a household consumption estimate.

A positive fixed-basket difference is simulated excess expenditure under the scenario's assumptions; it is not a
legally established damage or a cartel overcharge. Lower expenditure caused by lower consumption is not lower harm:
the quantity change and the consumer-surplus change are reported separately for that reason."""

from __future__ import annotations

import math
from typing import Any, Literal
from uuid import UUID

import numpy as np
import pandas as pd
from pydantic import Field
from sqlalchemy import Connection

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
from xray.core.ids import uuid7
from xray.core.schemas import Eligibility, Provenance
from xray.core.timeutil import utcnow
from xray.db.schema import sim
from xray.modules.screening.signals.common import col, table
from xray.modules.simulation.artifacts import open_artifact
from xray.modules.simulation.results import (
    NOTE_MONTE_CARLO,
    interval_label,
    interval_note,
    quantity_unit,
    row_unit,
    sim_context,
)

METHOD = MethodInfo(
    method_id="consumer_impact",
    version="1",
    description_uz=(
        "Qat’iy savat farqi: Σ (P_ssenariy − P_bazaviy) × Q_mos, Q_mos — bazaviy hisobning simulyatsiya qilingan "
        "miqdorlari. Alohida: simulyatsiya qilingan xarajat, miqdor o‘zgarishi va iste’molchi ortiqchaligi o‘zgarishi "
        "(doimiy elastiklik talab egri chizig‘ida). Oraliq — replikatsiyalar bo‘yicha 2,5–97,5 persentil."
    ),
    parameters={"interval": "2.5-97.5 persentil (replikatsiyalar)"},
    requirements={
        "paired": "Bazaviy va ssenariy hisoblari bir xil tasodifiy sonlar bilan juftlangan bo‘lishi kerak.",
    },
)
LIMITATIONS = [
    "Simulyatsiya natijasi: virtual bozor (V-agentlar), haqiqiy korxonalar va haqiqiy savdo hajmi emas.",
    "Q_mos — bazaviy simulyatsiya miqdorlari; haqiqiy aholi iste’moli emas.",
    "Ijobiy farq — ssenariy farazlari ostidagi simulyatsiya qilingan ortiqcha xarajat; huquqiy zarar yoki kartel "
    "ustamasi emas.",
    "Iste’mol kamayishi zarar kamayishi degani emas: miqdor va iste’molchi ortiqchaligi alohida ko‘rsatiladi.",
    "Iste’molchi ortiqchaligi talab egri chizig‘ida (zaxira tugashi cheklovisiz) hisoblanadi.",
    "Ikkala hisobda ham faol bo‘lgan agentlar qatnashadi; bozorga kirgan yoki chiqqan agentlar savatda yo‘q.",
    NOTE_MONTE_CARLO,
]
FIELDS = ("q_ref", "fixed_basket_diff", "exp_baseline", "exp_scenario", "q_baseline", "q_scenario", "dcs")


class ImpactQuery(StrictModel):
    product_key: list[str] = Field(default_factory=list, max_length=30)
    region_id: list[str] = Field(default_factory=list, max_length=14)
    day_from: int | None = Field(default=None, ge=0)
    day_to: int | None = Field(default=None, ge=0)
    group_by: Literal["product", "region", "month", "product_region", "total"] = "product"
    illustrative_units_per_day: float = Field(default=1.0, gt=0.0, le=1e6)


def _load(key: str, q: ImpactQuery) -> tuple[pd.DataFrame, dict[str, Any]]:
    con = open_artifact(key)
    try:
        where: list[str] = ["1=1"]
        params: list[object] = []
        if q.product_key:
            where.append(f"i.product_key IN ({', '.join('?' * len(q.product_key))})")
            params.extend(q.product_key)
        if q.region_id:
            where.append(f"i.region_id IN ({', '.join('?' * len(q.region_id))})")
            params.extend(q.region_id)
        if q.day_from is not None:
            where.append("i.day >= ?")
            params.append(q.day_from)
        if q.day_to is not None:
            where.append("i.day <= ?")
            params.append(q.day_to)
        frame = con.execute(
            f"""SELECT i.*, CAST(d.obs_date AS DATE) AS obs_date FROM sim.impact_region_day i
                JOIN sim.dates d ON d.day = i.day WHERE {" AND ".join(where)}""",
            params,
        ).df()
        meta = con.execute("SELECT * FROM meta.run").df().iloc[0].to_dict()
    finally:
        con.close()
    return frame, meta


def _group_keys(group_by: str) -> list[str]:
    return {
        "product": ["product_key"],
        "region": ["region_id"],
        "month": ["month"],
        "product_region": ["product_key", "region_id"],
        "total": [],
    }[group_by]


def summarize(frame: pd.DataFrame, q: ImpactQuery, logit: bool) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame()
    frame = frame.assign(month=pd.to_datetime(frame["obs_date"]).dt.to_period("M").dt.to_timestamp().dt.date)
    keys = _group_keys(q.group_by)
    per_rep = frame.groupby(["replicate", *keys], dropna=False)[list(FIELDS)].sum().reset_index()
    per_rep["per_unit_diff"] = np.where(
        per_rep["q_ref"] > 0,
        per_rep["fixed_basket_diff"] / per_rep["q_ref"].where(per_rep["q_ref"] > 0, 1),
        np.nan,
    )
    per_rep["exp_change"] = per_rep["exp_scenario"] - per_rep["exp_baseline"]
    per_rep["q_change_pct"] = np.where(
        per_rep["q_baseline"] > 0,
        100.0 * (per_rep["q_scenario"] / per_rep["q_baseline"].where(per_rep["q_baseline"] > 0, 1) - 1.0),
        np.nan,
    )
    measures = [
        "fixed_basket_diff",
        "per_unit_diff",
        "exp_baseline",
        "exp_scenario",
        "exp_change",
        "q_ref",
        "q_change_pct",
        "dcs",
    ]
    rows = []
    groups = per_rep.groupby(keys, dropna=False) if keys else [((), per_rep)]
    for key, part in groups:
        key_t = key if isinstance(key, tuple) else (key,)
        row: dict[str, Any] = dict(zip(keys, key_t, strict=True))
        row["replicates"] = int(part["replicate"].nunique())
        for m in measures:
            vals = part[m].to_numpy(dtype=float)
            vals = vals[np.isfinite(vals)]
            if m == "dcs" and logit:
                vals = np.array([])
            row[m] = float(vals.mean()) if len(vals) else None
            row[f"{m}_lo"] = float(np.percentile(vals, 2.5)) if len(vals) else None
            row[f"{m}_hi"] = float(np.percentile(vals, 97.5)) if len(vals) else None
        in_group = frame.loc[_mask(frame, keys, key_t)]
        n_days = int(in_group["day"].nunique())
        n_products = int(in_group["product_key"].nunique())
        row["days"] = n_days
        row["illustrative_basket_diff"] = (
            row["per_unit_diff"]
            * q.illustrative_units_per_day
            * n_days
            * (1 if "product_key" in keys else n_products)
            if row["per_unit_diff"] is not None
            else None
        )
        rows.append(row)
    return pd.DataFrame(rows)


def _mask(frame: pd.DataFrame, keys: list[str], key: tuple[Any, ...]) -> Any:
    mask = pd.Series(True, index=frame.index)
    for k, v in zip(keys, key, strict=True):
        mask &= frame[k] == v
    return mask


def consumer_impact(
    scenario_row: dict[str, Any],
    baseline_row: dict[str, Any] | None,
    q: ImpactQuery,
    unit: str | None = None,
) -> AnalyticResult:
    price_unit = unit or row_unit(scenario_row)
    qunit = quantity_unit(price_unit)
    context = sim_context(scenario_row)
    params = q.model_dump(mode="json")
    if baseline_row is None or not scenario_row.get("artifact_key"):
        return AnalyticResult(
            kind="simulation.consumer_impact",
            title_uz="Iste’molchiga ta’sir (simulyatsiya)",
            context=context,
            params=params,
            eligibility=Eligibility(
                eligible=False,
                reasons=["Juftlangan bazaviy hisob yo‘q yoki hisob tugallanmagan."],
                requirements=METHOD.requirements,
            ),
            method=METHOD,
            quality=QualityReport(limitations=LIMITATIONS),
            computed_at=utcnow(),
        )
    frame, meta = _load(scenario_row["artifact_key"], q)
    logit = '"logit"' in str(meta.get("spec", ""))
    summary = summarize(frame, q, logit)
    keys = _group_keys(q.group_by)
    columns = []
    if "product_key" in keys:
        columns.append(col("product_key", ColumnType.string, ColumnRole.identifier, "Mahsulot"))
    if "region_id" in keys:
        columns.append(col("region_id", ColumnType.string, ColumnRole.dimension, "Hudud"))
    if "month" in keys:
        columns.append(col("month", ColumnType.date, ColumnRole.dimension, "Oy"))
    columns.append(col("replicates", ColumnType.integer, ColumnRole.annotation, "Replikatsiyalar"))
    columns.append(col("days", ColumnType.integer, ColumnRole.annotation, "Kunlar"))
    labels = {
        "fixed_basket_diff": ("Qat’iy savat farqi Σ(Ps−Pb)·Q_mos", "so‘m"),
        "per_unit_diff": ("Bir birlikka farq", price_unit),
        "exp_baseline": ("Bazaviy simulyatsiya xarajati", "so‘m"),
        "exp_scenario": ("Ssenariy simulyatsiya xarajati", "so‘m"),
        "exp_change": ("Simulyatsiya xarajati o‘zgarishi", "so‘m"),
        "q_ref": ("Q_mos (bazaviy simulyatsiya miqdori)", qunit),
        "q_change_pct": ("Miqdor o‘zgarishi", "%"),
        "dcs": ("Iste’molchi ortiqchaligi o‘zgarishi", "so‘m"),
    }
    for name, (label, column_unit) in labels.items():
        columns.append(col(name, ColumnType.number, ColumnRole.measure, label, column_unit))
        columns.append(
            col(f"{name}_lo", ColumnType.number, ColumnRole.measure, f"{label} — 2,5%", column_unit)
        )
        columns.append(
            col(f"{name}_hi", ColumnType.number, ColumnRole.measure, f"{label} — 97,5%", column_unit)
        )
    columns.append(
        col(
            "illustrative_basket_diff",
            ColumnType.number,
            ColumnRole.measure,
            f"Namunaviy savat farqi ({q.illustrative_units_per_day:g} {qunit}/kun)",
            "so‘m",
            "Namunaviy: bir birlikka farq × kunlik birliklar × kunlar. Uy xo‘jaligi iste’moli bahosi emas.",
        )
    )
    names = [c.name for c in columns]
    rows = [[r.get(n) for n in names] for r in summary.to_dict("records")] if not summary.empty else []
    totals = summarize(frame, q.model_copy(update={"group_by": "total"}), logit)
    total = totals.iloc[0].to_dict() if not totals.empty else {}
    facts = [
        Fact(
            name="fixed_basket_diff",
            label_uz="Qat’iy savat farqi (jami)",
            value=total.get("fixed_basket_diff"),
            unit="so‘m",
            note=_interval(total, "fixed_basket_diff", "so‘m"),
        ),
        Fact(
            name="per_unit_diff",
            label_uz="Bir birlikka o‘rtacha farq",
            value=total.get("per_unit_diff"),
            unit=price_unit,
            note=_interval(total, "per_unit_diff", price_unit),
        ),
        Fact(
            name="exp_change",
            label_uz="Simulyatsiya xarajati o‘zgarishi",
            value=total.get("exp_change"),
            unit="so‘m",
            note=_interval(total, "exp_change", "so‘m"),
        ),
        Fact(name="q_change_pct", label_uz="Miqdor o‘zgarishi", value=total.get("q_change_pct"), unit="%"),
        Fact(
            name="dcs",
            label_uz="Iste’molchi ortiqchaligi o‘zgarishi",
            value=total.get("dcs"),
            unit="so‘m",
            note="Logit modelda hisoblanmaydi." if logit else _interval(total, "dcs", "so‘m"),
        ),
        Fact(
            name="q_reference_source",
            label_uz="Q_mos manbasi",
            value="baseline_simulated_quantities",
            note="Bazaviy hisobning simulyatsiya miqdorlari (Simulyatsiya).",
        ),
    ]
    return AnalyticResult(
        kind="simulation.consumer_impact",
        title_uz="Iste’molchiga ta’sir (simulyatsiya)",
        context=context,
        params=params,
        eligibility=Eligibility(
            eligible=not frame.empty, reasons=[] if not frame.empty else ["Tanlovda kuzatuv yo‘q."]
        ),
        tables=[table("impact", "Iste’molchiga ta’sir", columns, rows)],
        facts=facts,
        quality=QualityReport(
            eligible_observations=len(frame),
            limitations=LIMITATIONS
            + (["Logit talab modelida iste’molchi ortiqchaligi hisoblanmaydi."] if logit else []),
            coverage={
                "intervals": _interval_data(
                    total,
                    [
                        ("fixed_basket_diff", "so‘m"),
                        ("per_unit_diff", price_unit),
                        ("exp_change", "so‘m"),
                        *([] if logit else [("dcs", "so‘m")]),
                    ],
                )
            },
        ),
        method=METHOD,
        source_refs=[
            SourceRef(
                dataset_id=f"sim:{scenario_row['id']}",
                provenance=Provenance.simulation_output,
                table="sim.impact_region_day",
                observation_count=len(frame),
                filters=params,
                method_id=METHOD.method_id,
                method_version=METHOD.version,
            ),
            SourceRef(
                dataset_id=f"sim:{baseline_row['id']}",
                provenance=Provenance.simulation_output,
                table="sim.product_day",
                method_id=METHOD.method_id,
                method_version=METHOD.version,
            ),
        ],
        computed_at=utcnow(),
    )


DECIMALS = {"so‘m": 0}  # so‘m totals carry no decimals; amounts per unit (so‘m/kg, so‘m/birlik) carry 2


def _interval(row: dict[str, Any], name: str, unit: str) -> str | None:
    lo, hi = row.get(f"{name}_lo"), row.get(f"{name}_hi")
    if not _finite(lo, hi):
        return None
    return interval_note(int(row.get("replicates") or 0), float(lo), float(hi), DECIMALS.get(unit, 2))  # type: ignore[arg-type]


def _interval_data(row: dict[str, Any], names: list[tuple[str, str]]) -> dict[str, dict[str, Any]]:
    """The facts' replicate intervals as data, for clients that format them with the unit like the values."""
    replicates = int(row.get("replicates") or 0)
    return {
        name: {
            "lo": float(row[f"{name}_lo"]),
            "hi": float(row[f"{name}_hi"]),
            "unit": unit,
            "replicates": replicates,
            "label_uz": interval_label(replicates),
        }
        for name, unit in names
        if _finite(row.get(f"{name}_lo"), row.get(f"{name}_hi"))
    }


def _finite(*values: Any) -> bool:
    return all(v is not None and math.isfinite(float(v)) for v in values)


def persist_summary(conn: Connection, baseline_id: UUID, scenario_id: UUID, artifact_key: str) -> int:
    """Store the per-product, whole-horizon fixed-basket summary of a finished pair in sim.consumer_impacts."""
    q = ImpactQuery(group_by="product")
    frame, meta = _load(artifact_key, q)
    logit = '"logit"' in str(meta.get("spec", ""))
    summary = summarize(frame, q, logit)
    if summary.empty:
        return 0
    horizon = int(meta["horizon_days"])
    for row in summary.to_dict("records"):
        conn.execute(
            sim.consumer_impacts.insert().values(
                id=uuid7(),
                baseline_run_id=baseline_id,
                scenario_run_id=scenario_id,
                product_key=row["product_key"],
                geo_scope={"regions": "all"},
                period={"day_from": 0, "day_to": horizon - 1},
                method="fixed_basket",
                reference_quantities={
                    "source": "baseline_simulated_quantities",
                    "data_class": "simulation_output",
                    "note": "Haqiqiy savdo hajmi emas.",
                },
                values={
                    k: row[k]
                    for k in (
                        "fixed_basket_diff",
                        "per_unit_diff",
                        "exp_baseline",
                        "exp_scenario",
                        "exp_change",
                        "q_ref",
                        "q_change_pct",
                        "dcs",
                        "days",
                        "replicates",
                    )
                },
                uncertainty={
                    k: [row[f"{k}_lo"], row[f"{k}_hi"]]
                    for k in ("fixed_basket_diff", "per_unit_diff", "exp_change", "dcs")
                },
            )
        )
    return len(summary)
