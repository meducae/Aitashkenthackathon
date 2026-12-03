"""A unit's price decision history (market_dna.history, directive 06 frame 4) as a citable analyst result.

Every number is the service's own (DecisionHistoryOut); nothing is recomputed. Parallel moves stay what the service
says they are: a checkable question for a specialist with its chance test, never a finding."""

from __future__ import annotations

from typing import Any

from xray.contracts.dna import DecisionHistoryOut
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

KIND = "market_dna.decision_history"
METHOD_ID = "market_dna.decision_history"
PARALLEL_NOTE_UZ = (
    "Parallel harakatlar mutaxassis tekshiradigan savol: bir xil yo‘nalishdagi o‘zgarish kelishuv yoki sababning "
    "isboti emas."
)


def _column(
    name: str, type_: ColumnType, label: str, role: ColumnRole, unit: str | None = None
) -> ResultColumn:
    return ResultColumn(name=name, type=type_, role=role, label_uz=label, unit=unit)


def _table(name: str, title: str, columns: list[ResultColumn], rows: list[list[Any]]) -> ResultTable:
    return ResultTable(
        name=name, title_uz=title, columns=columns, rows=rows, row_count=len(rows), truncated=False
    )


def decision_history_result(out: DecisionHistoryOut, params: dict[str, Any]) -> AnalyticResult:
    S, N, D, INT = ColumnType.string, ColumnType.number, ColumnType.date, ColumnType.integer
    unit = out.unit_label
    decisions = [
        [
            d.obs_date,
            d.previous_date,
            d.previous_price,
            d.price,
            d.change,
            d.change_pct,
            d.direction,
            d.consecutive_rises,
            d.rise_started,
            d.usd_uzs.change_pct if d.usd_uzs else None,
            ", ".join(r.observation_id for r in d.rows),
        ]
        for d in out.decisions
    ]
    parallel = [
        [
            m.obs_date,
            m.direction,
            m.change_pct,
            m.peers_total,
            m.independent_peers,
            m.expected_same_way,
            m.p_value,
        ]
        for m in out.parallel_moves
    ]
    events = [[e.obs_date, e.kind, e.note_uz, e.source] for e in out.events]
    tables = [
        _table(
            "decisions",
            "Narx qarorlari",
            [
                _column("obs_date", D, "Sana", ColumnRole.dimension),
                _column("previous_date", D, "Oldingi davr", ColumnRole.dimension),
                _column("previous_price", N, "Oldingi narx", ColumnRole.measure, unit),
                _column("price", N, "Narx", ColumnRole.measure, unit),
                _column("change", N, "O‘zgarish", ColumnRole.measure, unit),
                _column("change_pct", N, "O‘zgarish", ColumnRole.measure, "%"),
                _column("direction", S, "Yo‘nalish", ColumnRole.dimension),
                _column("consecutive_rises", INT, "Ketma-ket ko‘tarilishlar", ColumnRole.measure),
                _column("rise_started", D, "Ko‘tarilish boshlangan", ColumnRole.annotation),
                _column("usd_uzs_change_pct", N, "USD/UZS o‘zgarishi (kontekst)", ColumnRole.annotation, "%"),
                _column("observation_ids", S, "Kuzatuvlar", ColumnRole.identifier),
            ],
            decisions,
        ),
    ]
    if parallel:
        tables.append(
            _table(
                "parallel_moves",
                "Parallel harakatlar (tekshiriladigan savol)",
                [
                    _column("obs_date", D, "Sana", ColumnRole.dimension),
                    _column("direction", S, "Yo‘nalish", ColumnRole.dimension),
                    _column("change_pct", N, "O‘zgarish", ColumnRole.measure, "%"),
                    _column("peers_total", INT, "Bir xil harakat qilganlar", ColumnRole.measure),
                    _column("independent_peers", INT, "Mustaqil birliklar", ColumnRole.measure),
                    _column("expected_same_way", N, "Tasodifan kutilgan", ColumnRole.measure),
                    _column("p_value", N, "p qiymat", ColumnRole.measure),
                ],
                parallel,
            )
        )
    if events:
        tables.append(
            _table(
                "events",
                "Hujjatlashtirilgan hodisalar",
                [
                    _column("obs_date", D, "Sana", ColumnRole.dimension),
                    _column("kind", S, "Turi", ColumnRole.dimension),
                    _column("note", S, "Izoh", ColumnRole.annotation),
                    _column("source", S, "Manba", ColumnRole.annotation),
                ],
                events,
            )
        )
    up_ci, down_ci = out.up_frequency_ci, out.down_frequency_ci
    facts = [
        Fact(name="entity_label", label_uz="Birlik", value=out.entity_label),
        Fact(name="origin", label_uz="Kelib chiqishi", value=out.origin_label_uz),
        Fact(name="series_kind", label_uz="Qator turi", value=out.series_kind_label_uz),
        Fact(name="observations", label_uz="Kuzatuvlar", value=out.observations, unit="kuzatuv"),
        Fact(name="valid_intervals", label_uz="Yaroqli oraliqlar", value=out.valid_intervals, unit="oraliq"),
        Fact(name="changes", label_uz="O‘zgarishlar", value=out.changes, unit="o‘zgarish"),
        Fact(name="ups", label_uz="Ko‘tarilishlar", value=out.ups, unit="o‘zgarish"),
        Fact(name="downs", label_uz="Pasayishlar", value=out.downs, unit="o‘zgarish"),
        Fact(name="unchanged", label_uz="O‘zgarmagan oraliqlar", value=out.unchanged, unit="oraliq"),
        Fact(name="up_frequency", label_uz="Ko‘tarilish ulushi", value=out.up_frequency, unit="ulush"),
        Fact(
            name="up_frequency_low",
            label_uz="Ko‘tarilish ulushi, 95 % quyi",
            value=up_ci.ci_low if up_ci else None,
        ),
        Fact(
            name="up_frequency_high",
            label_uz="Ko‘tarilish ulushi, 95 % yuqori",
            value=up_ci.ci_high if up_ci else None,
        ),
        Fact(name="down_frequency", label_uz="Pasayish ulushi", value=out.down_frequency, unit="ulush"),
        Fact(
            name="down_frequency_low",
            label_uz="Pasayish ulushi, 95 % quyi",
            value=down_ci.ci_low if down_ci else None,
        ),
        Fact(
            name="down_frequency_high",
            label_uz="Pasayish ulushi, 95 % yuqori",
            value=down_ci.ci_high if down_ci else None,
        ),
        Fact(name="typical_step_pct", label_uz="Odatiy qadam", value=out.typical_step_pct, unit="%"),
        Fact(name="typical_step_abs", label_uz="Odatiy qadam", value=out.typical_step_abs, unit=unit),
        Fact(name="median_up_pct", label_uz="Ko‘tarilish medianasi", value=out.median_up_pct, unit="%"),
        Fact(name="median_down_pct", label_uz="Pasayish medianasi", value=out.median_down_pct, unit="%"),
        Fact(
            name="first_date",
            label_uz="Birinchi kuzatuv",
            value=out.first_date.isoformat() if out.first_date else None,
        ),
        Fact(
            name="last_date",
            label_uz="Oxirgi kuzatuv",
            value=out.last_date.isoformat() if out.last_date else None,
        ),
        Fact(name="stale", label_uz="Eskirgan", value=out.stale, note=out.stale_reason_uz),
    ]
    limitations = list(out.limitations)
    if out.stale and out.stale_reason_uz:
        limitations.append(out.stale_reason_uz)
    if parallel:
        limitations.append(PARALLEL_NOTE_UZ)
    return AnalyticResult(
        kind=KIND,
        title_uz=f"Narx qarorlari tarixi: {out.entity_label}",
        context=out.context,
        params=params,
        eligibility=Eligibility(eligible=True),
        tables=tables,
        facts=facts,
        quality=QualityReport(eligible_observations=out.observations, limitations=limitations),
        method=MethodInfo(
            method_id=METHOD_ID,
            version=out.model_version,
            description_uz=(
                "Birlikning narx qarorlari: qo‘shni davrlar orasidagi o‘zgarishlar, ketma-ket ko‘tarilishlar, "
                "hujjatlashtirilgan hodisalar va tasodif bilan solishtirilgan parallel harakatlar."
            ),
            parameters={"freq": out.freq},
        ),
        source_refs=[
            SourceRef(
                dataset_id=out.context.dataset_id,
                provenance=out.context.provenance,
                table="obs.price_observations",
                observation_count=out.observations,
                period_start=out.first_date,
                period_end=out.last_date,
                filters={k: v for k, v in params.items() if v},
                method_id=METHOD_ID,
            )
        ],
        computed_at=utcnow(),
    )
