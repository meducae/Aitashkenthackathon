"""The committed real uzex.uz sugar file (data/reference/uzex-shakar-2024.csv, observed_public), converted to price
observation CSV v1 and verified: every episode and sudden-increase card is recomputed from the exact lines it cites."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from surveillance_helpers import NO_RATES

from xray.contracts.surveillance import MatrixRequest
from xray.core.schemas import Provenance
from xray.modules.surveillance import service
from xray.modules.surveillance.rules import default_rules
from xray.modules.surveillance.upload import (
    CSV_COLUMNS,
    UPLOAD_DATASET,
    load_into_duckdb,
    parse_csv,
    verify_upload,
)

SOURCE = Path(__file__).resolve().parents[3] / "data" / "reference" / "uzex-shakar-2024.csv"
PRICE_TYPE = {"Minimum": "range_min", "Maksimum": "range_max"}


@pytest.fixture(scope="module")
def converted() -> tuple[bytes, dict[int, dict[str, str]]]:
    rows = list(csv.DictReader(SOURCE.open(encoding="utf-8")))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    lines: dict[int, dict[str, str]] = {}
    for n, r in enumerate(rows, 1):
        pt = PRICE_TYPE[r["narx_turi"]]
        w.writerow(
            [
                r["sana"],
                r["sotuvchi"],
                "",
                r["mahsulot"],
                r["nav_qadoq"],
                "t",
                pt,
                r["narx"],
                "",
                "",
                r["manba"],
            ]
        )
        lines[n] = {"date": r["sana"], "entity": r["sotuvchi"], "price_type": pt, "price": r["narx"]}
    return buf.getvalue().encode(), lines


def _line(lines: dict[int, dict[str, str]], obs_id: str) -> dict[str, str]:
    kind, n = obs_id.split(":")
    assert kind == "line"
    return lines[int(n)]


def test_real_sugar_file_is_accepted_whole(converted) -> None:  # type: ignore[no-untyped-def]
    raw, lines = converted
    out = verify_upload(raw, Provenance.observed_public, default_rules(), NO_RATES)
    assert (out.rows_read, out.rows_accepted, out.rejected, out.series) == (len(lines), 508, [], 4)
    assert {e.entity_label for e in out.episodes} <= {
        "Angren Shakar",
        "Xorazm Shakar",
    }  # public names are shown
    assert {e.price_type for e in out.episodes} == {"range_min", "range_max"}
    # two sellers are too few for a market benchmark (it excludes the entity): no deviation signal is invented
    assert not [s for s in out.signals if s.kind == "abnormal_market_deviation"]


def test_every_episode_is_recomputable_from_its_lines(converted) -> None:  # type: ignore[no-untyped-def]
    raw, lines = converted
    out = verify_upload(raw, Provenance.observed_public, default_rules(), NO_RATES)
    assert out.episodes
    for ep in out.episodes:
        cited = [_line(lines, i) for i in ep.observation_ids]
        assert {(c["entity"], c["price_type"]) for c in cited} == {(ep.entity_label, ep.price_type)}
        dates = [c["date"] for c in cited]
        assert dates == sorted(dates) and len(set(dates)) == len(dates)
        assert (dates[0], dates[-1]) == (ep.before_date.isoformat(), ep.end_date.isoformat())
        before, end = Decimal(cited[0]["price"]), Decimal(cited[-1]["price"])
        assert (ep.before_price, ep.end_price) == (before, end)
        assert ep.cumulative_pct == pytest.approx(
            float((end / before - 1) * 100), abs=5e-7
        )  # stored to 6 decimals
        prices = [Decimal(c["price"]) for c in cited]
        assert ep.increases == sum(1 for a, b in zip(prices, prices[1:], strict=False) if b > a)
        assert all(
            b >= a for a, b in zip(prices, prices[1:], strict=False)
        )  # strict mode: no decrease inside


def test_sudden_increases_are_recomputable_from_their_lines(converted) -> None:  # type: ignore[no-untyped-def]
    raw, lines = converted
    out = verify_upload(raw, Provenance.observed_public, default_rules(), NO_RATES)
    sudden = [s for s in out.signals if s.kind == "sudden_price_increase"]
    assert sudden
    for s in sudden:
        prev, cur = (_line(lines, i) for i in s.evidence_observation_ids)
        pct = float((Decimal(cur["price"]) / Decimal(prev["price"]) - 1) * 100)
        assert s.observed["change_pct"] == pytest.approx(pct, abs=1e-4) and pct >= 5.0
        assert cur["date"] == s.start_date.isoformat() and s.observed["previous_date"] == prev["date"]


def _angren_max_matrix(converted, min_move_pct: float):  # type: ignore[no-untyped-def]
    raw, _ = converted
    rows, rejected, _ = parse_csv(raw)
    assert rejected == []
    con = load_into_duckdb(rows, Provenance.observed_public)
    try:
        service.clear_cache()
        req = MatrixRequest(
            dataset_id=UPLOAD_DATASET,
            entity_id=["Angren Shakar"],
            price_type="range_max",
            date_from=date(2024, 3, 18),
            date_to=date(2024, 12, 26),
            min_move_pct=min_move_pct,
        )
        resp = service.matrix(con, "upload-reference", req, default_rules(), NO_RATES)
    finally:
        con.close()
        service.clear_cache()
    [row] = resp.rows
    return resp, [c for c in row.cells if c.status == "observed"]


def test_rounding_jitter_is_not_painted_at_the_default_floor(converted) -> None:  # type: ignore[no-untyped-def]
    """Angren range_max moves by single so‘m (e.g. 13 601 999 -> 13 602 000). At the rule's default floor those changes
    are shown with their exact value as below_min_move and start no episode; at 0 they count as increases."""
    floor = default_rules().f("price_episode", "min_move_pct")
    assert floor == 0.01
    resp, cells = _angren_max_matrix(converted, floor)

    def exact_pct(c):  # type: ignore[no-untyped-def]
        return (c.change_abs / (c.price - c.change_abs)) * 100

    jitter = [c for c in cells if c.change_abs and abs(exact_pct(c)) < floor]
    assert len([c for c in jitter if c.change_abs > 0]) == 24  # of 37 increases in the file
    assert all(
        c.change_pct != 0 for c in jitter
    )  # shown to 6 decimals: a 1-so‘m step is not displayed as 0 %
    painted = {"increase", "decrease", "consecutive_increase", "episode", "episode_start", "sudden_increase"}
    for c in jitter:
        assert "below_min_move" in c.flags and not painted & set(c.flags), (c.date, c.flags)
        assert c.change_abs is not None and c.change_abs != 0  # the exact change is still shown
    below = next(i for i in resp.legend if i.flag == "below_min_move")
    assert "0.01 %" in below.condition and "price_episode v2" in below.condition and below.tone == "neutral"

    raw_resp, raw_cells = _angren_max_matrix(converted, 0.0)
    by_date = {c.date: c for c in raw_cells}
    rising = [by_date[c.date] for c in jitter if c.change_abs > 0]
    assert all("increase" in c.flags and "below_min_move" not in c.flags for c in rising)
    red = sum("consecutive_increase" in c.flags for c in raw_cells)
    red_jitter = sum("consecutive_increase" in c.flags for c in rising)
    assert red_jitter > 0  # at 0, rounding noise is painted red as consecutive increases
    assert sum("consecutive_increase" in c.flags for c in cells) < red


def test_no_weekday_is_non_trading_and_missing_days_recompute(converted) -> None:  # type: ignore[no-untyped-def]
    """Review H2 on the real file: without an official schedule a weekday is a trading day; an episode's missing
    trading days are the weekdays (or observed days) in (before, end] on which its series has no row."""
    raw, lines = converted
    resp, _ = _angren_max_matrix(converted, 0.01)
    assert not [d for d in resp.dates if d.weekday() < 5 and resp.calendar[d.isoformat()] is False]
    assert any(c.status == "missing" for c in resp.rows[0].cells)
    file_days = {date.fromisoformat(r["date"]) for r in lines.values()}
    out = verify_upload(raw, Provenance.observed_public, default_rules(), NO_RATES)
    by_series: dict[tuple[str, str], set[date]] = {}
    for r in lines.values():
        by_series.setdefault((r["entity"], r["price_type"]), set()).add(date.fromisoformat(r["date"]))
    assert any(e.missing_trading_days > 0 for e in out.episodes)
    for e in out.episodes:
        own = by_series[(e.entity_label, e.price_type)]
        span = (e.before_date + timedelta(days=i) for i in range(1, (e.end_date - e.before_date).days + 1))
        trading = [d for d in span if d.weekday() < 5 or d in file_days]
        assert e.missing_trading_days == sum(1 for d in trading if d not in own), (
            e.start_date,
            e.entity_label,
        )
