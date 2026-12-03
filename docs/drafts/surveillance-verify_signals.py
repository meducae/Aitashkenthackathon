"""Directive 14 §6/§7: an independent recomputation of uzex_monitoring surveillance results.

Written from the documented rules (surveillance/engine.py module docstring, rules.py DEFAULTS), not with the engine's
code: series, daily points, changes, strict episodes, R, increases, status, sudden and persistent signals and their
tiers are recomputed from the snapshot's stored rows and stored trading calendar, then compared with the stored run
(ana.price_episodes, ana.signals). The stored rows of a sample are checked against the raw source files
(var/objects/<sha[:2]>/<sha>). Read-only: DuckDB opened read_only, Postgres only SELECTs.

Usage: uv run python verify_signals.py [run_id]
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

import duckdb
from sqlalchemy import text

from xray.core.db import get_engine

ROOT = Path("/Users/mac/Desktop/COMPETITION-XRAYAI")
DS = "uzex_monitoring"


class Table(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):  # noqa: ANN001
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):  # noqa: ANN001
        if tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):  # noqa: ANN001
        if self._cell is not None:
            self._cell.append(data)


def _number(cell: str) -> str:
    """«3813999.99 сум» -> «3813999.99»: the page prints the currency after the number."""
    return "".join(ch for ch in cell if ch.isdigit() or ch in ".,").replace(",", ".")


def raw_prices(path: Path) -> dict[date, tuple[Decimal, Decimal]]:
    """date -> (min, max) as printed on the uzex.uz monitoring page."""
    t = Table()
    t.feed(path.read_text(encoding="utf-8", errors="replace"))
    out: dict[date, tuple[Decimal, Decimal]] = {}
    for row in t.rows:
        if len(row) != 3:
            continue
        try:
            y, m, d = (int(x) for x in row[0].split("."))
            lo, hi = (Decimal(_number(cell)) for cell in row[1:3])
        except (ValueError, ArithmeticError):
            continue
        out[date(y, m, d)] = (lo, hi)
    return out


def main() -> None:
    eng = get_engine()
    with eng.connect() as c:
        if len(sys.argv) > 1:
            run = c.execute(
                text(
                    "SELECT r.id, r.snapshot_id, r.params, s.path FROM ana.screening_runs r "
                    "JOIN ana.snapshots s ON s.id = r.snapshot_id WHERE r.id = :r"
                ),
                {"r": sys.argv[1]},
            ).one()
        else:
            run = c.execute(
                text(
                    "SELECT r.id, r.snapshot_id, r.params, s.path FROM ana.screening_runs r "
                    "JOIN ana.snapshots s ON s.id = r.snapshot_id WHERE r.method_id = 'uzex_daily_surveillance' "
                    "AND r.dataset_id = :d AND r.status = 'succeeded' ORDER BY r.finished_at DESC LIMIT 1"
                ),
                {"d": DS},
            ).one()
        versions = (run.params or {}).get("rule_versions", {})
        rule_params = {}
        for rid, ver in versions.items():
            row = c.execute(
                text("SELECT params FROM ana.monitoring_rules WHERE rule_id = :r AND version = :v"),
                {"r": rid, "v": ver},
            ).first()
            rule_params[rid] = dict(row.params) if row else {}
        stored_eps = c.execute(
            text(
                "SELECT series_key, before_date, start_date, end_date, before_price, end_price, cumulative_pct, "
                "increases, missing_trading_days, status, mode FROM ana.price_episodes WHERE run_id = :r"
            ),
            {"r": run.id},
        ).all()
        stored_sigs = c.execute(
            text(
                "SELECT kind, period_start, period_end, priority_tier, metrics FROM ana.signals WHERE run_id = :r"
            ),
            {"r": run.id},
        ).all()
    ep = rule_params["price_episode"]
    MIN_MOVE, MAX_GAP = float(ep["min_move_pct"]), int(ep["max_gap_trading_days"])
    MAX_RATIO = Decimal(str(rule_params["price_data_guard"]["max_ratio"]))
    SUDDEN, SUDDEN_GAP = (
        float(rule_params["sudden_price_increase"]["min_change_pct"]),
        int(rule_params["sudden_price_increase"]["max_gap_trading_days"]),
    )
    P_INC = int(rule_params["persistent_price_increase"]["min_increases"])
    P_CUM = float(rule_params["persistent_price_increase"]["min_cumulative_pct"])
    INS = rule_params["insufficient_data"]
    print(f"run {run.id} snapshot {run.snapshot_id}; rules {versions}")
    print(
        f"params: min_move {MIN_MOVE}, max_gap {MAX_GAP}, max_ratio {MAX_RATIO}, sudden {SUDDEN}/{SUDDEN_GAP}, "
        f"persistent {P_INC}/{P_CUM}, insufficient {INS}"
    )

    con = duckdb.connect(run.path, read_only=True)
    cal_id, kind, coverage_end = con.execute(
        "SELECT calendar_id, observation_kind, coverage_end FROM meta.datasets WHERE dataset_id = ?", [DS]
    ).fetchone()
    cal = {
        r[0]: bool(r[1])
        for r in con.execute(
            "SELECT cal_date, is_trading_day FROM obs.trading_calendar WHERE calendar_id = ?", [cal_id]
        ).fetchall()
    }
    trading = sorted(d for d, t in cal.items() if t)
    max_obs = con.execute(
        "SELECT max(obs_date) FROM obs.price_observations WHERE dataset_id = ? AND freq = 'day' AND eligible",
        [DS],
    ).fetchone()[0]
    eval_date = coverage_end or max_obs
    print(
        f"calendar {cal_id} ({len(trading)} trading days, {min(cal)}..{max(cal)}); kind {kind}; "
        f"coverage_end {coverage_end}; max observed {max_obs}"
    )

    def between(a: date, b: date) -> int:
        return sum(1 for d in trading if a < d < b)

    def after(a: date, until: date) -> int:
        return sum(1 for d in trading if a < d <= until)

    rows = con.execute(
        "SELECT entity_id, product_key, price_type, unit, market_type, contract_type, region_id, district, obs_date, "
        "price, observation_id, _file_id FROM obs.price_observations WHERE dataset_id = ? AND freq = 'day' AND "
        "eligible AND price > 0 ORDER BY obs_date, observation_id",
        [DS],
    ).fetchall()
    series: dict[str, dict[date, list[tuple[Decimal, str, str]]]] = defaultdict(lambda: defaultdict(list))
    for e, p, pt, u, m, ct, rg, dist, d, price, oid, fid in rows:
        parts = [DS, e, p, pt, u, m, ct or "-"]
        if rg is not None or dist is not None:
            parts += [rg or "-", dist or "-"]
        series["|".join(parts)][d].append((Decimal(price), oid, fid))

    mine_eps, mine_sigs, conflicts = {}, {}, 0
    for key, days in series.items():
        pts = []
        for d in sorted(days):
            prices = {x[0] for x in days[d]}
            if len(prices) > 1:
                conflicts += 1
                continue  # several prices on a day where the source publishes one: no point
            pts.append((d, next(iter(prices))))
        changes = []
        for (d0, p0), (d1, p1) in zip(pts, pts[1:], strict=False):
            if p1 == p0:
                k, pct = "unchanged", 0.0
            else:
                pct = float((p1 / p0 - 1) * 100)
                if p1 >= p0 * MAX_RATIO or p1 * MAX_RATIO <= p0:
                    k = "scale_break"
                else:
                    k = "below_min" if abs(pct) < MIN_MOVE else ("up" if pct > 0 else "down")
            changes.append((d0, p0, d1, p1, pct, k, between(d0, d1)))
        eps, cur = [], None
        for d0, p0, d1, p1, _pct, k, gap in changes:
            if gap > MAX_GAP or k != "up":
                if cur:
                    cur["closed"] = True
                    eps.append(cur)
                    cur = None
                continue
            if cur is None:
                cur = {
                    "before": d0,
                    "before_price": p0,
                    "start": d1,
                    "end": d1,
                    "end_price": p1,
                    "inc": 1,
                    "missing": gap,
                }
            else:
                cur.update(end=d1, end_price=p1, inc=cur["inc"] + 1, missing=cur["missing"] + gap)
        if cur:
            cur["closed"] = after(pts[-1][0], eval_date) > MAX_GAP
            eps.append(cur)
        first, last = (pts[0][0], pts[-1][0]) if pts else (None, None)
        weak = False
        if pts:
            span = [d for d in trading if first <= d <= last]
            observed_trading = sum(1 for d, _ in pts if cal.get(d))
            share = (len(span) - observed_trading) / len(span) if span else 0.0
            weak = len(pts) < int(INS["min_observations"]) or share > float(INS["max_missing_share"])
        tier = "low" if weak else "medium"
        for e in eps:
            r = float((e["end_price"] / e["before_price"] - 1) * 100)
            status = "closed" if e["closed"] else "ongoing"
            mine_eps[(key, e["start"])] = (
                e["before"],
                e["end"],
                e["before_price"],
                e["end_price"],
                round(r, 4),
                e["inc"],
                e["missing"],
                status,
            )
            if e["inc"] >= P_INC and r >= P_CUM:
                mine_sigs[("persistent_price_increase", key, e["start"], e["end"])] = (tier, round(r, 4))
        for _d0, _p0, d1, _p1, pct, k, gap in changes:
            if k != "scale_break" and pct > 0 and pct >= SUDDEN and gap <= SUDDEN_GAP:
                mine_sigs[("sudden_price_increase", key, d1)] = (tier, round(pct, 4))

    # ---- compare episodes
    theirs_eps = {}
    for s in stored_eps:
        if s.mode != "strict":
            continue
        theirs_eps[(s.series_key, s.start_date)] = (
            s.before_date,
            s.end_date,
            Decimal(s.before_price),
            Decimal(s.end_price),
            round(s.cumulative_pct, 4),
            s.increases,
            s.missing_trading_days,
            s.status,
        )
    ep_only_mine = sorted(set(mine_eps) - set(theirs_eps))
    ep_only_theirs = sorted(set(theirs_eps) - set(mine_eps))
    ep_diff = []
    for k in sorted(set(mine_eps) & set(theirs_eps)):
        a, b = mine_eps[k], theirs_eps[k]
        same = (a[0], a[1], a[2], a[3], a[5], a[6], a[7]) == (
            b[0],
            b[1],
            b[2],
            b[3],
            b[5],
            b[6],
            b[7],
        ) and abs(a[4] - b[4]) < 1e-3
        if not same:
            ep_diff.append((k, a, b))
    print(
        f"\nEPISODES: mine {len(mine_eps)}, stored {len(theirs_eps)}, matched "
        f"{len(set(mine_eps) & set(theirs_eps)) - len(ep_diff)}, differing {len(ep_diff)}, only mine "
        f"{len(ep_only_mine)}, only stored {len(ep_only_theirs)}"
    )
    for k, a, b in ep_diff[:10]:
        print("  DIFF", k, "\n     mine  ", a, "\n     stored", b)
    for k in ep_only_mine[:5]:
        print("  ONLY MINE", k, mine_eps[k])
    for k in ep_only_theirs[:5]:
        print("  ONLY STORED", k, theirs_eps[k])

    # ---- compare signals (sudden, persistent)
    theirs_sigs = {}
    other = defaultdict(int)
    for s in stored_sigs:
        m = s.metrics or {}
        sk = m.get("series_key")
        if s.kind == "sudden_price_increase":
            theirs_sigs[(s.kind, sk, s.period_end)] = (
                s.priority_tier,
                round(float(m["observed"]["change_pct"]), 4),
            )
        elif s.kind == "persistent_price_increase":
            theirs_sigs[(s.kind, sk, s.period_start, s.period_end)] = (
                s.priority_tier,
                round(float(m["observed"]["cumulative_pct"]), 4),
            )
        else:
            other[s.kind] += 1
    sig_only_mine = sorted(set(mine_sigs) - set(theirs_sigs), key=str)
    sig_only_theirs = sorted(set(theirs_sigs) - set(mine_sigs), key=str)
    sig_diff = [
        (k, mine_sigs[k], theirs_sigs[k])
        for k in set(mine_sigs) & set(theirs_sigs)
        if mine_sigs[k][0] != theirs_sigs[k][0] or abs(mine_sigs[k][1] - theirs_sigs[k][1]) > 1e-3
    ]
    print(
        f"\nSIGNALS (sudden + persistent): mine {len(mine_sigs)}, stored {len(theirs_sigs)}, differing "
        f"{len(sig_diff)}, only mine {len(sig_only_mine)}, only stored {len(sig_only_theirs)}; other stored kinds "
        f"{dict(other)}"
    )
    for k, a, b in sig_diff[:10]:
        print("  DIFF", k, "mine", a, "stored", b)
    for k in sig_only_mine[:10]:
        print("  ONLY MINE", k, mine_sigs[k])
    for k in sig_only_theirs[:10]:
        print("  ONLY STORED", k, theirs_sigs[k])
    print(f"conflict days (several prices, no point): {conflicts}")

    # ---- 424896 in detail, and raw-file check of a sample
    focus = [
        k for k in series if any(oid.startswith("424896:") for v in series[k].values() for _, oid, _ in v)
    ]
    rng = random.Random(14)  # noqa: S311 - a reproducible sample, not a secret
    signal_series = {k[1] for k in theirs_sigs}
    sample = sorted(set(focus) | signal_series | set(rng.sample(sorted(series), min(30, len(series)))))
    files = dict(
        con.execute("SELECT file_id, sha256 FROM meta.source_files WHERE dataset_id = ?", [DS]).fetchall()
    )
    checked = mismatched = no_file = 0
    ratio_by_series: dict[str, set[Decimal]] = defaultdict(set)
    raw_cache: dict[str, dict[date, tuple[Decimal, Decimal]]] = {}
    for key in sample:
        pt = key.split("|")[3]
        for d, obs in series[key].items():
            for price, oid, fid in obs:
                sha = files.get(fid)
                path = ROOT / "var/objects" / sha[:2] / sha if sha else None
                if not path or not path.exists() or not str(oid).split(":")[0].isdigit():
                    no_file += 1
                    continue
                if sha not in raw_cache:
                    raw_cache[sha] = raw_prices(path)
                raw = raw_cache[sha].get(d)
                if raw is None:
                    mismatched += 1
                    print("  RAW MISSING", key, d, oid)
                    continue
                value = raw[0] if pt == "range_min" else raw[1]
                checked += 1
                ratio_by_series[key].add((price / value).quantize(Decimal("0.000001")))
    inconsistent = {k: v for k, v in ratio_by_series.items() if len(v) > 1}
    scaled = {k: v for k, v in ratio_by_series.items() if len(v) == 1 and v != {Decimal("1.000000")}}
    print(
        f"\nRAW FILE CHECK: {len(sample)} series, {checked} rows compared, {mismatched} missing in raw, "
        f"{no_file} without a raw page file; series whose stored/raw ratio varies: {len(inconsistent)}; "
        f"series stored at a constant non-1 ratio (lot normalisation): {len(scaled)}"
    )
    for k, v in scaled.items():
        print("  SCALED", k, sorted(v))
    for k, v in list(inconsistent.items())[:5]:
        print("  INCONSISTENT", k, sorted(v))
    for k in focus:
        print(f"\n424896 series {k}")
        for d in sorted(series[k]):
            print("   ", d, [str(x[0]) for x in series[k][d]])
        for (sk, start), v in sorted(mine_eps.items()):
            if sk == k:
                print("   episode", start, v, "stored:", theirs_eps.get((sk, start)))
        for sk, v in sorted(mine_sigs.items(), key=str):
            if sk[1] == k:
                print("   signal", sk[0], sk[2:], v, "stored:", theirs_sigs.get(sk))
    print(
        json.dumps(
            {
                "episodes_diff": len(ep_diff),
                "episodes_only_mine": len(ep_only_mine),
                "episodes_only_stored": len(ep_only_theirs),
                "signals_diff": len(sig_diff),
                "signals_only_mine": len(sig_only_mine),
                "signals_only_stored": len(sig_only_theirs),
                "raw_mismatch": mismatched,
                "raw_ratio_inconsistent": len(inconsistent),
            }
        )
    )


if __name__ == "__main__":
    main()
