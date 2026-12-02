"""One cartel-screening run over a dataset of the snapshot: every screen, one ranked list of signal rows.

Screens and their ana.signals kinds:
  group_sync                  exchange_weekly_sync: group-specific events (grouping.GROUP_SPECIFIC only)
  repeated_parallel_movement  repeated_parallel_movements: episodes that repeat an earlier one
  price_similarity            residual_correlation: flagged pairs
  single_jump, dispersion_drop, concentration, auction_competition   screens.py

Priority is an ordered tier (high, medium, low, info) and then the kind's own magnitude: a rank for an analyst's
queue, not a probability. The tier rules are written into each row's priority_components."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import pandas as pd

from xray.contracts.results import MAX_OBSERVATION_IDS
from xray.core.errors import UnprocessableData
from xray.modules.screening.signals import parallel, residual, screens
from xray.modules.screening.signals.common import DatasetInfo, require_dataset
from xray.modules.screening.signals.exchange_sync import METHOD_ID as SYNC_METHOD_ID
from xray.modules.screening.signals.exchange_sync import METHOD_VERSION as SYNC_METHOD_VERSION
from xray.modules.screening.signals.exchange_sync import detect_weekly_sync
from xray.modules.screening.signals.grouping import GROUP_SPECIFIC, Thresholds
from xray.modules.screening.signals.ownership import NOT_VERIFIED, OwnershipView, build_view, fetch_links
from xray.modules.screening.signals.screens import Hit
from xray.modules.screening.signals.series import RegistryWeeklySource

METHOD_ID = "cartel_screens"
METHOD_VERSION = "1"
SCREENS = (
    "group_sync",
    "repeated_parallel_movement",
    "price_similarity",
    "single_jump",
    "dispersion_drop",
    "concentration",
    "auction_competition",
)
SCREEN_VERSIONS = {
    "group_sync": f"{SYNC_METHOD_ID}.v{SYNC_METHOD_VERSION}",
    "repeated_parallel_movement": f"{parallel.METHOD_ID}.v{parallel.METHOD_VERSION}",
    "price_similarity": f"{residual.METHOD_ID}.v{residual.METHOD_VERSION}",
    **{
        k: f"{k}.v{screens.VERSION}"
        for k in ("single_jump", "dispersion_drop", "concentration", "auction_competition")
    },
}
TIERS = ("high", "medium", "low", "info")
KIND_LABELS_UZ = {
    "group_sync": "Guruhga xos sinxron siljish",
    "repeated_parallel_movement": "Takroriy parallel siljish",
    "price_similarity": "Qoldiq harakatlar o‘xshashligi",
    "single_jump": "Bitta sotuvchining keskin sakrashi",
    "dispersion_drop": "Sotuvchilar narxi tarqoqligining keskin pasayishi",
    "concentration": "Konsentratsiyaning oshishi",
    "auction_competition": "Auksionda raqobat sustligi",
}
TIER_RULES_UZ = {
    "group_sync": "high: |d| ≥ 6 f.p.; aks holda medium",
    "repeated_parallel_movement": "high: takrorlanish kuzatilgan signalsiz hafta bilan tasdiqlangan",
    "price_similarity": "medium: ta’sirli 2 haftasiz ρ ≥ ρ/2; aks holda low (bir necha umumiy siljish)",
    "single_jump": "low; keyingi haftada qaytish bo‘lsa info",
    "dispersion_drop": "medium",
    "concentration": "medium",
    "auction_competition": "low",
}
RESIDUAL_MIN_OVERLAP, RESIDUAL_PERMUTATIONS, RESIDUAL_FDR = 26, 499, 0.05
REPEAT_WINDOW_WEEKS = 8


@dataclass
class Signal:
    hit: Hit
    tier: str
    title: str
    reliability: dict[str, Any]
    evidence_ids: list[str]
    evidence_count: int
    signal_key: str = ""


def signal_key(dataset_id: str, hit: Hit) -> str:
    entities = ",".join(sorted(str(e["entity_id"]) for e in hit.entities))
    raw = f"{hit.kind}|{dataset_id}|{hit.product_key}|{hit.direction}|{entities}|{hit.period_start}|{hit.period_end}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _fmt(value: float | None, unit: str = "%") -> str:
    return "—" if value is None else f"{value:+.1f}{unit}".replace(".", ",")


def _sync_hits(
    frame: pd.DataFrame, ownership: OwnershipView, thresholds: Thresholds
) -> tuple[list[Hit], list[Any]]:
    events = detect_weekly_sync(frame, thresholds, ownership)
    hits = []
    for e in events:
        if e.classification != GROUP_SPECIFIC:
            continue
        members = [
            {"entity_id": s, "unit": u, "role": "group"}
            for u in e.group.members
            for s in ownership.members(u)
        ]
        control = [
            {"entity_id": s, "unit": u, "role": "control"} for u in e.control for s in ownership.members(u)
        ]
        hits.append(
            Hit(
                kind="group_sync",
                product_key=e.product_key,
                period_start=e.week,
                period_end=e.week + timedelta(days=6),
                selected_date=e.week,
                direction=e.direction,
                entities=members + control,
                metrics={
                    "group_size": len(e.group.members),
                    "group_median_pct": e.assessment.group_median,
                    "group_spread_pp": e.group.spread,
                    "control_size": len(e.control),
                    "control_median_pct": e.assessment.control_median,
                    "d_pp": e.assessment.d_pp,
                    "coverage": e.coverage,
                    "control_coverage": e.control_coverage,
                },
                magnitude=abs(e.assessment.d_pp or 0.0),
                alternatives=[
                    {
                        "explanation": "common_shock",
                        "status": "tested",
                        "note_uz": f"Nazorat medianasi {_fmt(e.assessment.control_median)}",
                    },
                    {
                        "explanation": "common_owner",
                        "status": "unresolved" if ownership.status == NOT_VERIFIED else "tested",
                        "note_uz": "Egalik aloqalari tasdiqlanmagan"
                        if ownership.status == NOT_VERIFIED
                        else "Tasdiqlangan aloqalar birlashtirildi",
                    },
                ],
                evidence_weeks=[e.week - timedelta(weeks=1), e.week],
            )
        )
    return hits, events


def _parallel_hits(
    events: list[Any], frame: pd.DataFrame, ownership: OwnershipView, thresholds: Thresholds
) -> list[Hit]:
    episodes = parallel.build_episodes(events, thresholds)
    parallel.link_repetitions(episodes, events, frame, ownership, thresholds, REPEAT_WINDOW_WEEKS)
    by_id = {e.episode_id: e for e in episodes}
    hits = []
    for e in episodes:
        if not e.repeated or e.repeats is None:
            continue
        first = by_id[e.repeats]
        entities = [
            {"entity_id": s, "unit": u, "role": "group"} for u in e.shared_units for s in ownership.members(u)
        ]
        hits.append(
            Hit(
                kind="repeated_parallel_movement",
                product_key=e.product_key,
                period_start=first.start,
                period_end=e.end + timedelta(days=6),
                selected_date=e.start,
                direction=e.direction,
                entities=entities,
                metrics={
                    "episode_weeks": [x.week.isoformat() for x in e.events],
                    "repeats_weeks": [x.week.isoformat() for x in first.events],
                    "chain_position": e.chain_position,
                    "quiet_weeks": [w.isoformat() for w in e.quiet_weeks],
                    "d_pp": e.selected.assessment.d_pp,
                },
                magnitude=float(e.chain_position) + abs(e.selected.assessment.d_pp or 0.0) / 100,
                alternatives=[
                    {
                        "explanation": "common_owner",
                        "status": "unresolved" if ownership.status == NOT_VERIFIED else "tested",
                        "note_uz": "Egalik aloqalari tasdiqlanmagan"
                        if ownership.status == NOT_VERIFIED
                        else "Tasdiqlangan aloqalar birlashtirildi",
                    }
                ],
                evidence_weeks=[
                    w for x in (*first.events, *e.events) for w in (x.week - timedelta(weeks=1), x.week)
                ],
            )
        )
    return hits


def _similarity_hits(frame: pd.DataFrame, ownership: OwnershipView) -> list[Hit]:
    out = residual.residual_pairs(
        frame,
        ownership,
        min_overlap=RESIDUAL_MIN_OVERLAP,
        permutations=RESIDUAL_PERMUTATIONS,
        fdr=RESIDUAL_FDR,
    )
    hits = []
    for p in out.pairs:
        if not p.flagged:
            continue
        persistent = p.rho_without_influential is not None and p.rho_without_influential >= p.rho / 2
        entities = [
            {"entity_id": s, "unit": u, "role": "pair"}
            for u in (p.unit_a, p.unit_b)
            for s in ownership.members(u)
        ]
        first, last = p.first_week, p.last_week
        assert isinstance(first, date) and isinstance(last, date)
        hits.append(
            Hit(
                kind="price_similarity",
                product_key=p.product_key,
                period_start=first,
                period_end=last + timedelta(days=6),
                selected_date=first,
                direction=None,
                entities=entities,
                metrics={
                    "rho": p.rho,
                    "p_exact": p.p_exact,
                    "p_value": p.p_value,
                    "q_value": p.q_value,
                    "overlap_weeks": p.overlap,
                    "rho_without_influential": p.rho_without_influential,
                    "influential_weeks": [str(w) for w in p.influential_weeks],
                    "persistent": persistent,
                },
                magnitude=p.rho,
                alternatives=[
                    {
                        "explanation": "few_shared_moves",
                        "status": "tested" if persistent else "supported",
                        "note_uz": "Ta’sirli 2 haftasiz ham o‘xshashlik saqlanadi"
                        if persistent
                        else "O‘xshashlik asosan 2 ta umumiy siljishdan",
                    },
                    {
                        "explanation": "common_cost_driver",
                        "status": "unresolved",
                        "note_uz": "Tekshirilmagan",
                    },
                ],
                evidence_weeks=[w for w in p.influential_weeks if isinstance(w, date)],
            )
        )
    return hits


def _tier(hit: Hit) -> str:
    m = hit.metrics
    if hit.kind == "group_sync":
        return "high" if abs(m.get("d_pp") or 0.0) >= 6.0 else "medium"
    if hit.kind == "repeated_parallel_movement":
        return "high"
    if hit.kind == "price_similarity":
        return "medium" if m.get("persistent") else "low"
    if hit.kind == "single_jump":
        return "info" if m.get("reversal") else "low"
    if hit.kind in ("dispersion_drop", "concentration"):
        return "medium"
    return "low"


def _title(hit: Hit, label: str) -> str:
    m = hit.metrics
    if hit.kind == "group_sync":
        return (
            f"{label}: {m['group_size']} birlik bir haftada {_fmt(m['group_median_pct'])}, "
            f"nazoratdan farq {_fmt(m['d_pp'], ' f.p.')}"
        )
    if hit.kind == "repeated_parallel_movement":
        return f"{label}: guruhga xos siljish takrorlandi ({m['chain_position']}-marta)"
    if hit.kind == "price_similarity":
        return f"{label}: juftlik qoldiqlari o‘xshash, ρ = {m['rho']:.2f}".replace(".", ",")
    if hit.kind == "single_jump":
        tail = ", keyingi haftada qaytdi" if m.get("reversal") else ""
        return f"{label}: bitta sotuvchi {_fmt(m['r_pct'])}{tail}"
    if hit.kind == "dispersion_drop":
        low = m["lowest"]
        return f"{label}: narx tarqoqligi odatdagining {100 * low['ratio']:.0f}% iga tushdi"
    if hit.kind == "concentration":
        return f"{label}: HHI {m['peak']['hhi']:.0f} (oldin {m['peak']['reference_hhi']:.0f})"
    return f"{label}: {m['selected_window']['closed_at_start_share']:.0%} bitim boshlang‘ich narxda yopildi"


def _evidence(con: Any, dataset_id: str, hit: Hit) -> tuple[list[str], int]:
    if not hit.evidence_weeks:
        return [], 0
    weeks = sorted(set(hit.evidence_weeks))
    sellers = sorted({str(e["entity_id"]) for e in hit.entities if e.get("role") != "control"})
    query = (
        f"SELECT deal_ids FROM ana.seller_week WHERE dataset_id = ? AND product_key = ? "
        f"AND week IN ({', '.join('?' * len(weeks))})"
    )
    params: list[Any] = [dataset_id, hit.product_key, *weeks]
    if sellers:
        query += f" AND seller_inn IN ({', '.join('?' * len(sellers))})"
        params += sellers
    ids = sorted({str(d) for (deal_ids,) in con.execute(query, params).fetchall() for d in deal_ids})
    return ids[:MAX_OBSERVATION_IDS], len(ids)


def _labels(con: Any, dataset_id: str) -> dict[str, str]:
    rows = con.execute(
        "SELECT product_key, label_uz FROM norm.product_keys WHERE dataset_id = ?", [dataset_id]
    )
    return {str(k): str(v) for k, v in rows.fetchall()}


def compute(
    ctx: Any,
    dataset_id: str,
    selected: Sequence[str] = SCREENS,
    progress: Callable[[str], None] | None = None,
) -> tuple[DatasetInfo, list[Signal], dict[str, Any]]:
    con = ctx.duck()
    info = require_dataset(con, dataset_id)
    if info.observation_kind != "executed_transactions":
        raise UnprocessableData(
            "Kartel skriningi birja bitimlari reyestriga mo‘ljallangan.", code="unsupported_dataset"
        )
    frame = RegistryWeeklySource(con, info.dataset_id, "start_price").weekly_moves([], None, None)
    sellers = sorted(frame["seller_inn"].unique()) if not frame.empty else []
    links, warning = fetch_links(ctx, None, None)
    ownership = build_view(sellers, links, warning)
    thresholds = Thresholds()

    def step(name: str) -> bool:
        if progress is not None:
            progress(name)
        return name in selected

    hits: list[Hit] = []
    events: list[Any] = []
    if step("group_sync") or "repeated_parallel_movement" in selected:
        sync, events = _sync_hits(frame, ownership, thresholds)
        if "group_sync" in selected:
            hits += sync
    if step("repeated_parallel_movement"):
        hits += _parallel_hits(events, frame, ownership, thresholds)
    if step("price_similarity"):
        hits += _similarity_hits(frame, ownership)
    if step("single_jump"):
        hits += screens.single_jumps(frame)
    seller_week = pd.DataFrame()
    if step("dispersion_drop"):
        market_week = con.execute(
            "SELECT product_key, CAST(week AS DATE) AS week, seller_cv, sellers FROM ana.market_week "
            "WHERE dataset_id = ?",
            [info.dataset_id],
        ).df()
        market_week["week"] = pd.to_datetime(market_week["week"]).dt.date
        hits += screens.dispersion_drops(market_week)
    if step("concentration") or "auction_competition" in selected:
        seller_week = con.execute(
            "SELECT product_key, seller_inn, CAST(week AS DATE) AS week, deals, CAST(value_uzs AS DOUBLE) AS value_uzs, "
            "buyers, closed_at_start_share FROM ana.seller_week WHERE dataset_id = ?",
            [info.dataset_id],
        ).df()
        seller_week["week"] = pd.to_datetime(seller_week["week"]).dt.date
        if "concentration" in selected:
            hits += screens.concentration(seller_week)
    if step("auction_competition"):
        hits += screens.auction_competition(seller_week)

    labels = _labels(con, info.dataset_id)
    signals = []
    for hit in hits:
        ids, count = _evidence(con, info.dataset_id, hit)
        signals.append(
            Signal(
                hit=hit,
                tier=_tier(hit),
                title=_title(hit, labels.get(hit.product_key, hit.product_key)),
                reliability={
                    "independence": ownership.status,
                    "ownership_warning": ownership.warning,
                    "data_class": info.provenance.value,
                    "coverage": hit.metrics.get("coverage"),
                },
                evidence_ids=ids,
                evidence_count=count,
                signal_key=signal_key(info.dataset_id, hit),
            )
        )
    order = {k: i for i, k in enumerate(SCREENS)}
    signals.sort(
        key=lambda s: (
            TIERS.index(s.tier),
            order[s.hit.kind],
            -s.hit.magnitude,
            s.hit.product_key,
            s.hit.period_start,
            s.signal_key,
        )
    )
    counts = {k: sum(1 for s in signals if s.hit.kind == k) for k in selected}
    stats = {
        "signals": len(signals),
        "by_kind": counts,
        "by_tier": {t: sum(1 for s in signals if s.tier == t) for t in TIERS},
        "independence": ownership.status,
        "sellers": len(sellers),
        "weekly_rows": len(frame),
    }
    return info, signals, stats
