"""H07 (product comparability) and H14 (data integrity): deterministic checks on the event's own observations,
evaluated before any economic reading. A problem found by either gates the hypotheses its registry entry names."""

from __future__ import annotations

import json
from typing import Any

from xray.contracts.hypotheses import DateRange, HypothesisVersionOut, OpenRef
from xray.modules.hypotheses.evaluators.base import (
    EVENT_OBSERVATIONS,
    Draft,
    EvalContext,
    Link,
    Metric,
    Outcome,
    Test,
    entity_changes,
    evaluated,
    median,
    requirement,
)
from xray.modules.screening.stats.obs_series import AVERAGE_PRICE_TYPES

COMPOSITION_TOLERANCE_PP = 1.0  # matched-entity change vs the event change
# Code version of every method this module implements; seeding refuses a registry version whose method_version differs.
METHODS = {"comparability.product_identity": "1.0.0", "integrity.lineage_checks": "1.1.0"}


def _period(ctx: EvalContext) -> DateRange:
    return DateRange(start=ctx.event.baseline_period.start, end=ctx.event.observation_end)


def comparability(ctx: EvalContext, version: HypothesisVersionOut) -> Outcome:
    e, rows = ctx.event, ctx.rows
    units = rows[["unit", "price_unit_label", "currency"]].drop_duplicates()
    specs = sorted(rows["spec_label"].unique().tolist())
    entity_ids = sorted(rows["entity_id"].unique().tolist())
    marks = ", ".join("?" for _ in entity_ids)
    other = ctx.con.execute(
        "SELECT entity_id, product_key, count(*) FROM obs.price_observations WHERE dataset_id = ? AND product_id = ?"
        f" AND product_key <> ? AND entity_id IN ({marks}) AND obs_date BETWEEN ? AND ? GROUP BY 1, 2 ORDER BY 1, 2",
        [
            e.source_dataset_ids[0],
            e.product_id,
            e.product_key,
            *entity_ids,
            e.baseline_period.start,
            e.observation_end,
        ],
    ).fetchall()
    base_day, end_day = e.baseline_period.start, rows["obs_date"].max()
    at_base = set(rows.loc[rows["obs_date"] == base_day, "entity_id"])
    at_end = set(rows.loc[rows["obs_date"] == end_day, "entity_id"])
    # A switch: the entity sells another key of the same product while the event key is missing at the base or end.
    switched = sorted({str(r[0]) for r in other if str(r[0]) not in (at_base & at_end)})
    changes = entity_changes(ctx, entity_ids)
    matched = [c[2] for c in changes.values()]
    matched_change = median(matched) if matched else None
    composition_changed = at_base != at_end and (
        matched_change is None or abs(matched_change - e.percentage_change) > COMPOSITION_TOLERANCE_PP
    )
    aggregate = e.owner_verification == "aggregate" or e.price_type in AVERAGE_PRICE_TYPES
    notes_row = ctx.con.execute(
        "SELECT comparability_notes FROM norm.product_keys WHERE product_key = ?", [e.product_key]
    ).fetchone()
    notes = (
        json.loads(notes_row[0])
        if notes_row and isinstance(notes_row[0], str)
        else (notes_row[0] if notes_row else [])
    )
    problems: list[str] = []
    if len(units) > 1:
        problems.append(f"birliklar aralash: {len(units)} xil birlik yoki valyuta")
    if len(specs) > 1:
        problems.append(f"spetsifikatsiya almashgan: {', '.join(specs[:4])}")
    if switched:
        problems.append(f"qadoq yoki nav almashgan: {', '.join(switched[:5])}")
    if composition_changed:
        problems.append("baza va oxirda turli sotuvchilar to‘plami: median tarkibi o‘zgargan")

    key = "check:comparability"
    draft = Draft(
        key=key,
        kind="quality_check",
        data_class=ctx.data_class,
        title_uz="Mahsulot taqqoslanuvchanligi tekshiruvi",
        values={
            "unit_variants": len(units),
            "spec_labels": len(specs),
            "switched_entities": len(switched),
            "entities_at_base": len(at_base),
            "entities_at_end": len(at_end),
            "matched_entities": len(matched),
            "matched_change_pct": None if matched_change is None else round(matched_change, 6),
            "event_change_pct": e.percentage_change,
            "composition_changed": composition_changed,
            "aggregate_series": aggregate,
        },
        units={"matched_change_pct": "%", "event_change_pct": "%"},
        dataset_id=e.source_dataset_ids[0],
        observation_ids=list(e.source_observation_ids),
        observation_count=e.source_observation_count,
        period=_period(ctx),
        method_id=version.method_id,
        method_version=version.method_version,
        parameters={"composition_tolerance_pp": COMPOSITION_TOLERANCE_PP},
        limitations_uz=[f"Mahsulot kaliti izohi: {n}" for n in notes],
        open_ref=OpenRef(
            kind="lineage", dataset_id=e.source_dataset_ids[0], observation_ids=e.source_observation_ids
        ),
        derived_from=[EVENT_OBSERVATIONS],
    )
    same_key = not switched and len(specs) == 1 and len(units) == 1
    reqs = [
        requirement(
            version, "H07.R1", True, f"{e.source_observation_count} ta kuzatuv; {len(specs)} spetsifikatsiya"
        ),
        requirement(
            version,
            "H07.R2",
            bool(matched) and same_key,
            f"baza va oxirda kuzatilgan bir xil sotuvchilar: {len(matched)}"
            + ("" if same_key else "; kalit, birlik yoki qadoq bir xil emas"),
        ),
        requirement(
            version,
            "H07.R3",
            not problems and not notes,
            "tasnif muammosi topilmadi"
            if not problems and not notes
            else "tasnif va qadoq hujjat bilan tekshirilishi kerak",
        ),
    ]
    metrics = [
        Metric(
            "matched_change_pct",
            "Bir xil sotuvchilar bo‘yicha o‘zgarish (median)",
            draft.values["matched_change_pct"],
            key,
            "%",
        ),
        Metric("switched_entities", "Qadoq yoki nav almashgan sotuvchilar", len(switched), key),
    ]
    if problems:
        test = Test(
            "H07.identity",
            "Mahsulot bir xilligi",
            version.method_id,
            version.method_version,
            "supports",
            {"problems": len(problems)},
            "; ".join(problems),
            [key],
        )
        out = evaluated(
            "SUPPORTING_EVIDENCE",
            "Taqqoslash muammosi: " + "; ".join(problems) + ".",
            reqs,
            drafts=[draft],
            links=[Link(key, "SUPPORTS")],
            tests=[test],
            metrics=metrics,
            gate=True,
        )
    elif aggregate:
        test = Test(
            "H07.identity",
            "Mahsulot bir xilligi",
            version.method_id,
            version.method_version,
            "inconclusive",
            {"problems": 0},
            "Agregat o‘rtacha: savat tarkibi e’lon qilinmaydi.",
            [key],
        )
        out = evaluated(
            "INCONCLUSIVE",
            "Kalit, birlik va spetsifikatsiya bir xil; agregat o‘rtacha savatining tarkibi e’lon qilinmagan, shuning uchun "
            "tarkib o‘zgarishini istisno qilib bo‘lmaydi.",
            reqs,
            drafts=[draft],
            links=[Link(key, "UNRESOLVED")],
            tests=[test],
            metrics=metrics,
        )
    else:
        test = Test(
            "H07.identity",
            "Mahsulot bir xilligi",
            version.method_id,
            version.method_version,
            "contradicts",
            {"problems": 0},
            "Bir sotuvchi, bir kalit, bir birlik; qadoq almashmagan.",
            [key],
        )
        out = evaluated(
            "CONTRADICTING_EVIDENCE",
            "Taqqoslash tekshiruvlari o‘tdi: bir xil mahsulot taqqoslangan.",
            reqs,
            drafts=[draft],
            links=[Link(key, "CONTRADICTS")],
            tests=[test],
            metrics=metrics,
        )
    out.datasets_read.add(e.source_dataset_ids[0])
    return out


def integrity(ctx: EvalContext, version: HypothesisVersionOut) -> Outcome:
    e, rows = ctx.event, ctx.rows
    files = {
        str(r[0]): str(r[1])
        for r in ctx.con.execute("SELECT file_id, sha256 FROM meta.source_files").fetchall()
    }
    unknown_files = sorted({f for f in rows["file_id"] if len(files.get(f, "")) != 64})
    # Exchange deals (price class transaction): one seller may close several deals a day at different prices, so a
    # conflict is one deal recorded with two prices, not two deals on one day (1.1.0).
    per_deal = e.price_class == "transaction"
    identity = ["observation_id"] if per_deal else ["entity_id", "obs_date"]
    conflicts = int((rows.groupby(identity)["price_value"].nunique() > 1).sum())
    duplicates = int(rows.duplicated([*identity, "price_value"]).sum())
    classes = sorted(rows["data_class"].unique().tolist())
    wrong_class = [c for c in classes if c != e.data_origin.value]
    units = len(rows[["unit", "price_unit_label", "currency"]].drop_duplicates())
    not_accepted = int((rows["reliability_state"] != "accepted").sum())
    ids = rows["observation_id"].tolist()
    # A registry finding names the deal (record_id), its observations are deal:price_type: match both (1.1.0).
    keys = sorted({*ids, *(i.rsplit(":", 1)[0] for i in ids if ":" in i)})
    findings: list[Any] = []
    if keys:
        marks = ", ".join("?" for _ in keys)
        findings = ctx.con.execute(
            "SELECT f.rule_id, coalesce(r.classification, ''), count(*) FROM meta.quality_findings f"
            " LEFT JOIN meta.quality_rules r ON r.rule_id = f.rule_id AND r.dataset_id = f.dataset_id"
            f" WHERE f.dataset_id = ? AND f.record_id IN ({marks}) GROUP BY 1, 2 ORDER BY 1",
            [e.source_dataset_ids[0], *keys],
        ).fetchall()
    invalid_findings = sum(
        int(f[2]) for f in findings if "verified_invalid" in str(f[1]) or str(f[1]).startswith("A")
    )
    other_findings = sum(int(f[2]) for f in findings) - invalid_findings
    missing = e.observation_coverage.missing or 0
    critical: list[str] = []
    if unknown_files:
        critical.append(f"manbasi tekshirilmaydigan fayllar: {len(unknown_files)}")
    if conflicts:
        critical.append(f"{'bir bitim' if per_deal else 'bir kun va birlik'} uchun zid narxlar: {conflicts}")
    if wrong_class:
        critical.append(f"boshqa ma’lumot sinfi: {', '.join(wrong_class)}")
    if units > 1:
        critical.append(f"birliklar aralash: {units}")
    if invalid_findings:
        critical.append(f"yaroqsiz deb tasdiqlangan qatorlar: {invalid_findings}")
    minor: list[str] = []
    if duplicates:
        minor.append(f"aynan takror qatorlar: {duplicates}")
    if not_accepted:
        minor.append(f"holati «accepted» emas: {not_accepted}")
    if other_findings:
        minor.append(f"sifat qoidasi topilmalari: {other_findings}")
    if missing:
        minor.append(f"kutilgan davrlarda kuzatuv yo‘q: {missing}")
    key = "check:integrity"
    draft = Draft(
        key=key,
        kind="quality_check",
        data_class=ctx.data_class,
        title_uz="Ma’lumot yaxlitligi tekshiruvi",
        values={
            "observations": len(rows),
            "unverifiable_files": len(unknown_files),
            "conflicting_cells": conflicts,
            "duplicate_rows": duplicates,
            "other_class_rows": int(rows["data_class"].isin(wrong_class).sum()),
            "unit_variants": units,
            "not_accepted_rows": not_accepted,
            "invalid_findings": invalid_findings,
            "other_findings": other_findings,
            "missing_periods": missing,
        },
        dataset_id=e.source_dataset_ids[0],
        observation_ids=list(e.source_observation_ids),
        observation_count=e.source_observation_count,
        period=_period(ctx),
        method_id=version.method_id,
        method_version=version.method_version,
        limitations_uz=[
            "Xom manba qatorlarini qayta o‘qish (sources/verify) bu usul versiyasida bajarilmaydi."
        ],
        open_ref=OpenRef(
            kind="lineage", dataset_id=e.source_dataset_ids[0], observation_ids=e.source_observation_ids
        ),
        derived_from=[EVENT_OBSERVATIONS],
    )
    reqs = [
        requirement(
            version,
            "H14.R1",
            not unknown_files,
            "har bir kuzatuvning manba fayli va sha256 bor"
            if not unknown_files
            else f"sha256 siz fayllar: {', '.join(unknown_files[:5])}",
        ),
        requirement(version, "H14.R2", True, f"{len(findings)} xil sifat qoidasi topilmasi tekshirildi"),
    ]
    metrics = [
        Metric("conflicting_cells", "Zid narxli kataklar", conflicts, key),
        Metric("missing_periods", "Kuzatuvsiz kutilgan davrlar", missing, key),
    ]
    if critical:
        test = Test(
            "H14.lineage",
            "Kuzatuvlar yaxlitligi",
            version.method_id,
            version.method_version,
            "supports",
            {"critical": len(critical), "minor": len(minor)},
            "; ".join(critical),
            [key],
        )
        out = evaluated(
            "SUPPORTING_EVIDENCE",
            "Jiddiy ma’lumot muammosi: " + "; ".join(critical) + ".",
            reqs,
            drafts=[draft],
            links=[Link(key, "SUPPORTS")],
            tests=[test],
            metrics=metrics,
            gate=True,
        )
    elif minor:
        test = Test(
            "H14.lineage",
            "Kuzatuvlar yaxlitligi",
            version.method_id,
            version.method_version,
            "inconclusive",
            {"critical": 0, "minor": len(minor)},
            "; ".join(minor),
            [key],
        )
        out = evaluated(
            "MIXED_EVIDENCE",
            "Jiddiy muammo yo‘q, lekin kichik muammolar bor: " + "; ".join(minor) + ".",
            reqs,
            drafts=[draft],
            links=[Link(key, "UNRESOLVED")],
            tests=[test],
            metrics=metrics,
        )
    else:
        test = Test(
            "H14.lineage",
            "Kuzatuvlar yaxlitligi",
            version.method_id,
            version.method_version,
            "contradicts",
            {"critical": 0, "minor": 0},
            "Barcha tekshiruvlar o‘tdi.",
            [key],
        )
        out = evaluated(
            "CONTRADICTING_EVIDENCE",
            "Barcha kuzatuvlar manbaga qaytariladi va izchil.",
            reqs,
            drafts=[draft],
            links=[Link(key, "CONTRADICTS")],
            tests=[test],
            metrics=metrics,
        )
    out.datasets_read.add(e.source_dataset_ids[0])
    out.files_read.update(str(f) for f in rows["file_id"].unique())
    return out
