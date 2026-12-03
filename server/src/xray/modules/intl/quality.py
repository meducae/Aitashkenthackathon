"""The benchmark's data-quality rules and the reviewers' decisions on them (directive 11 §20, README decision 69).

The flags come from the engine (contracts/intl.py, QualityFlag). Session data's build sends them to the record-decision
queue (providers.quality_findings) and writes the reviewers' decisions back into meta.quality_findings. A comparison is
identified by its comparison_id under its foreign dataset.

What a decision does to a comparison:
  reject, keep_quarantined   no deviation: eligible is false and the decision is the reason; the flags stay, so the
                             finding is reported again at the next build and the decision keeps applying
  accept_with_limitations    the figure stays, with a limitation
  accept                     the figure stays, with a note that a reviewer accepted it as a valid extreme
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb

from xray.contracts.intl import BenchmarkComparison


@dataclass(frozen=True)
class QualityRule:
    rule_id: str
    code: str  # QualityFlag.code
    title: str
    classification: (
        str  # A verified_invalid | B suspicious | C legitimate_unusual | D incomplete | E unverified_rule
    )
    severity: str
    excludes: bool  # whether a finding hides the figure before a decision


QUALITY_RULES: tuple[QualityRule, ...] = (
    QualityRule("intl.extreme_deviation", "extreme_deviation", "Xalqaro farq ±60% dan katta", "B", "medium", False),
    QualityRule("intl.stated_pack_unit", "stated_pack_unit", "Xorijiy narx qadoq uchun e’lon qilingan", "B", "medium", False),
)  # fmt: skip
RULE_BY_CODE = {r.code: r for r in QUALITY_RULES}
REJECTED = ("reject", "keep_quarantined")
ORDER = {
    "reject": 0,
    "keep_quarantined": 1,
    "accept_with_limitations": 2,
    "accept": 3,
}  # the strictest decision wins


def _has_decisions(con: duckdb.DuckDBPyConnection) -> bool:
    row = con.execute(
        "SELECT count(*) FROM information_schema.columns WHERE table_schema = 'meta' AND table_name = "
        "'quality_findings' AND column_name = 'decision'"
    ).fetchone()
    return bool(row and row[0])


def decisions(con: duckdb.DuckDBPyConnection, comparisons: list[BenchmarkComparison]) -> dict[str, str]:
    """comparison_id -> the strictest recorded decision on any of its findings."""
    observed = [c for c in comparisons if not c.demo and c.quality_flags]
    if not observed or not _has_decisions(con):
        return {}
    ids = sorted({c.comparison_id for c in observed})
    datasets = sorted({c.foreign.dataset_id for c in observed})
    rows = con.execute(
        f"""SELECT record_id, decision FROM meta.quality_findings
            WHERE decision IS NOT NULL AND rule_id IN ({", ".join("?" * len(QUALITY_RULES))})
              AND dataset_id IN ({", ".join("?" * len(datasets))}) AND record_id IN ({", ".join("?" * len(ids))})""",
        [*(r.rule_id for r in QUALITY_RULES), *datasets, *ids],
    ).fetchall()
    out: dict[str, str] = {}
    for record_id, decision in rows:
        if decision in ORDER and (record_id not in out or ORDER[decision] < ORDER[out[record_id]]):
            out[str(record_id)] = str(decision)
    return out


def apply(
    con: duckdb.DuckDBPyConnection, comparisons: list[BenchmarkComparison]
) -> list[BenchmarkComparison]:
    found = decisions(con, comparisons)
    if not found:
        return comparisons
    out = []
    for original in comparisons:
        c = original
        decision = found.get(original.comparison_id)
        if decision in REJECTED:
            c = c.model_copy(
                update={
                    "eligible": False,
                    "difference_uzs": None,
                    "difference_pct": None,
                    "price_level_ratio": None,
                    "reasons": [  # first: the series and market watch quote the first reason
                        "Ma’lumot sifati ko‘rigi: taqqoslash rad etilgan (birlik, qadoq yoki spetsifikatsiya mos "
                        "emas deb topilgan); farq ko‘rsatilmaydi.",
                        *c.reasons,
                    ],
                }
            )
        elif decision == "accept_with_limitations":
            c = c.model_copy(
                update={
                    "limitations": [*c.limitations, "Ma’lumot sifati ko‘rigi: cheklov bilan qabul qilingan."]
                }
            )
        elif decision == "accept":
            c = c.model_copy(
                update={
                    "limitations": [
                        *c.limitations,
                        "Ma’lumot sifati ko‘rigi: katta farq tekshirilgan va haqiqiy deb qabul qilingan.",
                    ]
                }
            )
        out.append(c)
    return out
