"""The data-quality review queue at build time (directive 11 §20, README decision 69) for observation datasets.

One queue, fed by data's build checks, data's §20 audit and other modules' guards (QUALITY_FEEDS). A reviewer marks
each item an artefact (reject, keep_quarantined: quarantined) or a valid extreme (accept, accept_with_limitations:
re-admitted) through POST /sources/decisions; the next build applies the latest decision per record. Every engine
honours it by reading `obs.price_observations.eligible` (and `meta.quality_findings.decision` where it needs to know a
step was reviewed). The organizer registry keeps its own rules and decisions (registry.py).

Order (agreed with surveillance, 2026-12-03):
1. data's own checks while writing (conflicting_price);
2. the recorded decisions applied to reliability_state and eligible;
3. the feeds, on the cleaned rows (eligible only);
4. their open findings marked: an excluding rule quarantines an undecided record.
A decided record keeps its finding row (with its decision) even when the cleaned rows no longer re-find it.

A feed is `fn(con, dataset_id) -> list[(rule_id, record_id, detail)]`, imported lazily from "module:function"; it only
reads `con`. A missing or failing feed is reported in the build's stats, never a build failure.
"""

from __future__ import annotations

import importlib
import logging
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import duckdb

log = logging.getLogger("xray.warehouse.quality")

SEVERITY = {"A": "high", "B": "medium", "C": "low", "D": "medium", "E": "low"}
STATE = {
    "accept": "accepted",
    "accept_with_limitations": "accepted_with_limitations",
    "reject": "rejected",
    "keep_quarantined": "quarantined",
}
ADMITTED = ("accepted", "accepted_with_limitations")


@dataclass(frozen=True)
class Rule:
    rule_id: str
    title: str  # Uzbek, one line
    classification: (
        str  # A verified_invalid | B suspicious | C legitimate_unusual | D incomplete | E unverified_rule
    )
    excludes: bool  # an undecided finding quarantines the record
    note: str | None = None


@dataclass(frozen=True)
class QualityFeed:
    id: str
    owner: str  # the session owning `entry`
    entry: str  # "module:function"
    rules: tuple[Rule, ...]
    datasets: tuple[str, ...] | None = None  # None: every observation dataset except demo datasets


CONFLICTING_PRICE = Rule(
    "conflicting_price",
    "Bitta shartnoma, kun va narx turi uchun ikki xil narx",
    "B",
    excludes=True,
    note="Ma’lumot qurishda topiladi (observed.write_prices); narxlar o‘rtachalanmaydi.",
)
# Data's own checks that quarantine while writing: (rule, the reliability_state they leave).
BUILD_RULES: dict[str, tuple[Rule, ...]] = {"uzex_monitoring": (CONFLICTING_PRICE,)}

QUALITY_FEEDS: tuple[QualityFeed, ...] = (
    # data's own §20 audit (audit.py); the rules are declared there
    QualityFeed("data.audit20", "data", "xray.warehouse.build.audit:findings", ()),
    QualityFeed(
        "surveillance.guard",
        "surveillance",
        "xray.modules.surveillance.guard:quality_items",
        (
            Rule(
                "price_data_guard.scale_break",
                "Narx miqyosi uzilishi: oldingi kuzatuvning 10 baravari yoki 1/10 qismi",
                "B",
                excludes=False,  # often a level shift (unit or contract change); the guard keeps the step out of rules
            ),
            Rule(
                "price_data_guard.data_conflict",
                "Bir kunda bir qatorda bir nechta har xil narx",
                "B",
                excludes=True,
            ),
        ),
    ),
    QualityFeed(
        "intl.quality",
        "intl",
        "xray.modules.intl.providers:quality_findings",
        (
            Rule("intl.extreme_deviation", "Xalqaro farq ±60% dan katta", "B", excludes=False),
            Rule("intl.stated_pack_unit", "Xorijiy narx qadoq uchun e’lon qilingan", "B", excludes=False),
        ),
        datasets=("kz_stat_retail_monthly",),
    ),
)


def _feed_fn(
    feed: QualityFeed,
) -> Callable[[duckdb.DuckDBPyConnection, str], list[tuple[str, str, str | None]]]:
    module, func = feed.entry.split(":")
    return getattr(importlib.import_module(module), func)


def apply(
    con: duckdb.DuckDBPyConnection,
    decisions: list[tuple[str, str, str, str | None, Any]],
    feeds: tuple[QualityFeed, ...] = QUALITY_FEEDS,
) -> dict[str, Any]:
    """decisions: the latest decision per (dataset_id, record_id): (dataset_id, record_id, decision, rule_id, at)."""
    datasets = [
        r[0]
        for r in con.execute(
            "SELECT dataset_id FROM meta.datasets WHERE dataset_id IN "
            "(SELECT DISTINCT dataset_id FROM obs.price_observations) ORDER BY 1"
        ).fetchall()
    ]
    demo = _demo(con)
    stats: dict[str, Any] = {"decisions_applied": 0, "feeds": {}, "findings": 0, "quarantined_open": 0}
    latest = {(d, r): (dec, rule, at) for d, r, dec, rule, at in decisions}

    # 1. data's own build checks: the rows they left quarantined
    found: dict[tuple[str, str], dict[str, str | None]] = defaultdict(
        dict
    )  # (dataset, record) -> rule -> detail
    rules: dict[tuple[str, str], Rule] = {}
    for dataset_id, own in BUILD_RULES.items():
        if dataset_id not in datasets:
            continue
        for rule in own:
            rules[(rule.rule_id, dataset_id)] = rule
        for oid, price, day in con.execute(
            "SELECT observation_id, price, obs_date FROM obs.price_observations "
            "WHERE dataset_id = ? AND reliability_state = 'quarantined' ORDER BY observation_id",
            [dataset_id],
        ).fetchall():
            found[(dataset_id, oid)][CONFLICTING_PRICE.rule_id] = (
                f"{day}: {price:f} (kunning boshqa narxi bilan zid)"
            )

    # 2. recorded decisions on observation rows
    for (dataset_id, record_id), (decision, _, _) in sorted(latest.items()):
        if dataset_id not in datasets or dataset_id in demo:
            continue
        state = STATE[decision]
        n = con.execute(
            "UPDATE obs.price_observations SET reliability_state = ?, eligible = ? "
            "WHERE dataset_id = ? AND observation_id = ?",
            [state, state in ADMITTED, dataset_id, record_id],
        ).fetchone()
        stats["decisions_applied"] += int(n[0]) if n else 0

    # 3. the feeds, on the cleaned rows
    for feed in feeds:
        targets = [d for d in datasets if d not in demo and (feed.datasets is None or d in feed.datasets)]
        if (
            feed.datasets is not None
        ):  # a feed of its own datasets (e.g. intl comparisons) may hold no observations
            known = {r[0] for r in con.execute("SELECT dataset_id FROM meta.datasets").fetchall()}
            targets = [d for d in feed.datasets if d in known and d not in demo]
        if not targets:
            stats["feeds"][feed.id] = "no_datasets"
            continue
        try:
            fn = _feed_fn(feed)
        except (ImportError, AttributeError, ValueError) as exc:
            stats["feeds"][feed.id] = f"unavailable: {str(exc)[:160]}"
            continue
        feed_rules = feed.rules or tuple(
            getattr(importlib.import_module(feed.entry.split(":")[0]), "RULES", ())
        )
        by_id = {r.rule_id: r for r in feed_rules}
        counted = 0
        try:
            for dataset_id in targets:
                items = sorted(fn(con, dataset_id), key=lambda i: (i[0], i[1]))
                for rule in feed_rules:
                    rules[(rule.rule_id, dataset_id)] = rule
                for rule_id, record_id, detail in items:
                    if rule_id not in by_id:
                        continue  # a feed reports only the rules it registered
                    found[(dataset_id, str(record_id))][rule_id] = detail
                    counted += 1
            stats["feeds"][feed.id] = f"ok: {counted}"
        except Exception as exc:  # a guard's failure never stops the build; it is reported
            log.exception("quality feed %s failed", feed.id)
            stats["feeds"][feed.id] = f"failed: {str(exc)[:160]}"

    # 4. open findings of excluding rules quarantine undecided records; every finding is recorded
    excluding = {
        (dataset_id, record_id)
        for (dataset_id, record_id), by_rule in found.items()
        if (dataset_id, record_id) not in latest and any(rules[(r, dataset_id)].excludes for r in by_rule)
    }
    for dataset_id, record_id in sorted(excluding):
        n = con.execute(
            "UPDATE obs.price_observations SET reliability_state = 'quarantined', eligible = false "
            "WHERE dataset_id = ? AND observation_id = ? AND reliability_state <> 'quarantined'",
            [dataset_id, record_id],
        ).fetchone()
        stats["quarantined_open"] += int(n[0]) if n else 0
    states = {
        (r[0], r[1]): r[2]
        for r in con.execute(
            "SELECT dataset_id, observation_id, reliability_state FROM obs.price_observations "
            "WHERE reliability_state <> 'accepted' OR observation_id IN (SELECT unnest(?))",
            [sorted({k[1] for k in found} | {k[1] for k in latest})],
        ).fetchall()
    }
    finding_rows: list[list[Any]] = []
    for (dataset_id, record_id), by_rule in sorted(found.items()):
        decided: tuple[str | None, str | None, Any] = latest.get((dataset_id, record_id), (None, None, None))
        f_decision, f_at = decided[0], decided[2]
        f_state: str | None = states.get((dataset_id, record_id)) or (
            STATE[f_decision]
            if f_decision
            else ("quarantined" if (dataset_id, record_id) in excluding else "accepted")
        )
        for rule_id, detail in sorted(by_rule.items()):
            finding_rows.append([rule_id, dataset_id, record_id, detail, f_decision, f_at, f_state])
    for (dataset_id, record_id), (decision_made, decided_rule, decided_at) in sorted(latest.items()):
        if (dataset_id, record_id) in found or dataset_id not in datasets or dataset_id in demo:
            continue
        kept = states.get((dataset_id, record_id))
        if kept is None:
            continue  # the record is not in this snapshot
        finding_rows.append(
            [decided_rule or "analyst_decision", dataset_id, record_id, None, decision_made, decided_at, kept]
        )
    if finding_rows:
        con.executemany("INSERT INTO meta.quality_findings VALUES (?, ?, ?, ?, ?, ?, ?)", finding_rows)
    violations: dict[tuple[str, str], int] = defaultdict(int)
    for (dataset_id, _), by_rule in found.items():
        for rule_id in by_rule:
            violations[(rule_id, dataset_id)] += 1
    for (rule_id, dataset_id), rule in sorted(rules.items()):
        con.execute(
            "INSERT OR REPLACE INTO meta.quality_rules VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [rule_id, dataset_id, rule.title, rule.classification, SEVERITY[rule.classification], rule.excludes,
             violations[(rule_id, dataset_id)], rule.note],
        )  # fmt: skip
    stats["findings"] = len(finding_rows)
    return stats


def _demo(con: duckdb.DuckDBPyConnection) -> set[str]:
    exists = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'meta' AND table_name = 'dataset_demo'"
    ).fetchone()
    if not exists or not exists[0]:
        return set()
    return {r[0] for r in con.execute("SELECT dataset_id FROM meta.dataset_demo").fetchall()}
