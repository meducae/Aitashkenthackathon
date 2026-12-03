"""A price explanation (explanation.engine) as a stored-result shape the analyst can cite, computed and never stored.

The /explanation endpoint stores every run (service.create); the analyst's tool calls the engine directly instead, so
a model's question writes nothing. Every number is the engine's own: shares and the prediction interval are its
percentages, factor intervals are its log-point bounds put through its own pct(), and the path's prices follow the
contract's mapping price = base_price · e^log (dna.py ExplanationPathStep)."""

from __future__ import annotations

import math
from typing import Any

from xray.contracts.dna import ExplanationOut
from xray.contracts.results import (
    AnalyticResult,
    ColumnRole,
    ColumnType,
    Fact,
    MethodInfo,
    QualityReport,
    ResultColumn,
    ResultTable,
    SourceRef,
)
from xray.core.schemas import Eligibility
from xray.core.timeutil import utcnow

KIND = "explanation.price_change"
METHOD_ID = "price_explanation"


def _column(
    name: str, type_: ColumnType, label: str, role: ColumnRole, unit: str | None = None
) -> ResultColumn:
    return ResultColumn(name=name, type=type_, role=role, label_uz=label, unit=unit)


def _table(name: str, title: str, columns: list[ResultColumn], rows: list[list[Any]]) -> ResultTable:
    return ResultTable(
        name=name, title_uz=title, columns=columns, rows=rows, row_count=len(rows), truncated=False
    )


def explanation_result(out: ExplanationOut, params: dict[str, Any]) -> AnalyticResult:
    from xray.modules.explanation.engine import MODEL_VERSION, pct

    S, N, D, INT = ColumnType.string, ColumnType.number, ColumnType.date, ColumnType.integer
    unit = out.unit_label

    def price(log_value: float | None) -> float | None:
        if log_value is None or out.base_price is None:
            return None
        return round(out.base_price * math.exp(log_value), 2)

    factors = [
        [
            f.factor,
            str(f.details.get("label_uz") or f.factor),
            f.factor_class,
            f.evidence_state,
            str(f.details.get("state_uz") or f.evidence_state),
            f.contribution_pct,
            pct(f.interval.ci_low) if f.interval else None,
            pct(f.interval.ci_high) if f.interval else None,
        ]
        for f in out.factors
    ]
    path = [
        [
            step.period,
            price(step.observed_log),
            price(step.expected_log),
            price(step.expected_low_log),
            price(step.expected_high_log),
            pct(step.residual_log),
            step.n_obs,
        ]
        for step in out.path
    ]
    unavailable = [
        [v.get("factor"), v.get("label_uz"), v.get("missing_source")] for v in out.unavailable_variables
    ]
    band = out.prediction_interval
    tables = [
        _table(
            "factors",
            "Omillar hissasi",
            [
                _column("factor", S, "Omil kodi", ColumnRole.identifier),
                _column("factor_label", S, "Omil", ColumnRole.dimension),
                _column("factor_class", S, "Omil turi", ColumnRole.dimension),
                _column("evidence_state", S, "Dalil holati kodi", ColumnRole.identifier),
                _column("evidence_state_label", S, "Dalil holati", ColumnRole.annotation),
                _column("contribution_pct", N, "Hissa", ColumnRole.measure, "%"),
                _column("contribution_low_pct", N, "Hissa, 95 % quyi chegara", ColumnRole.measure, "%"),
                _column("contribution_high_pct", N, "Hissa, 95 % yuqori chegara", ColumnRole.measure, "%"),
            ],
            factors,
        ),
        _table(
            "path",
            "Kuzatilgan va kutilgan narx yo‘li",
            [
                _column("period", D, "Davr", ColumnRole.dimension),
                _column("observed_price", N, "Kuzatilgan narx", ColumnRole.measure, unit),
                _column("expected_price", N, "Kutilgan narx (omillar bo‘yicha)", ColumnRole.measure, unit),
                _column("expected_low_price", N, "Kutilgan narx, 95 % quyi", ColumnRole.measure, unit),
                _column("expected_high_price", N, "Kutilgan narx, 95 % yuqori", ColumnRole.measure, unit),
                _column("residual_pct", N, "Izohlanmagan qism", ColumnRole.measure, "%"),
                _column("observations", INT, "Kuzatuvlar", ColumnRole.measure),
            ],
            path,
        ),
    ]
    if unavailable:
        tables.append(
            _table(
                "unavailable",
                "Ma’lumoti yo‘q omillar",
                [
                    _column("factor", S, "Omil kodi", ColumnRole.identifier),
                    _column("factor_label", S, "Omil", ColumnRole.dimension),
                    _column("missing_source", S, "Yetishmayotgan manba", ColumnRole.annotation),
                ],
                unavailable,
            )
        )
    facts = [
        Fact(
            name="observed_change_pct",
            label_uz="Kuzatilgan o‘zgarish",
            value=out.observed_change_pct,
            unit="%",
        ),
        Fact(
            name="expected_change_pct", label_uz="Kutilgan o‘zgarish", value=out.expected_change_pct, unit="%"
        ),
        Fact(
            name="residual_change_pct", label_uz="Izohlanmagan qism", value=out.residual_change_pct, unit="%"
        ),
        Fact(
            name="expected_low_pct",
            label_uz="Kutilgan o‘zgarish, 95 % quyi",
            value=band.ci_low if band else None,
            unit="%",
        ),
        Fact(
            name="expected_high_pct",
            label_uz="Kutilgan o‘zgarish, 95 % yuqori",
            value=band.ci_high if band else None,
            unit="%",
        ),
        Fact(name="decomposition_valid", label_uz="Dekompozitsiya yaroqli", value=out.decomposition_valid),
        Fact(name="base_price", label_uz="Asos davr narxi", value=out.base_price, unit=unit),
    ]
    observations = sum(step.n_obs for step in out.path)
    return AnalyticResult(
        kind=KIND,
        title_uz=f"Narx o‘zgarishi izohi: {out.entity_label or 'bozor qatori'}",
        context=out.context,
        params=params,
        eligibility=Eligibility(eligible=True),
        tables=tables,
        facts=facts,
        quality=QualityReport(eligible_observations=observations, limitations=list(out.limitations)),
        method=MethodInfo(
            method_id=METHOD_ID,
            version=MODEL_VERSION,
            description_uz=(
                "Narx o‘zgarishini tashqi omillar, mavsumiylik va umumiy bozor zarbasiga ajratish; qolgani "
                "izohlanmagan qism. Hisoblanadi, saqlanmaydi."
            ),
            parameters={"drivers": params.get("drivers")},
        ),
        source_refs=[
            SourceRef(
                dataset_id=out.context.dataset_id,
                provenance=out.context.provenance,
                table="obs.price_observations",
                observation_count=observations,
                period_start=out.path[0].period if out.path else out.event_start,
                period_end=out.event_end,
                filters={
                    k: v for k, v in params.items() if k in ("product_key", "entity_id", "price_type") and v
                },
                method_id=METHOD_ID,
            )
        ],
        computed_at=utcnow(),
    )
