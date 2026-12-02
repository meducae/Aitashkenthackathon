"""Recomputation on a hand-made synthetic file (fixtures/synthetic_sugar_v1.csv: a test fixture, not data). The
expected episodes and signals below were worked out by hand from the fixture's design; every episode and sudden-increase
card is also recomputed from the exact lines it cites."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from decimal import Decimal

import pytest
from surveillance_helpers import NO_RATES, synthetic_fixture_bytes

from xray.contracts.surveillance import MatrixRequest, UploadVerification
from xray.core.schemas import Provenance
from xray.modules.surveillance import service
from xray.modules.surveillance.rules import default_rules
from xray.modules.surveillance.upload import load_into_duckdb, parse_upload, verify_upload

RECEIVED = date(2026, 12, 2)  # the day the file is received (rows may not be dated after it)
HOLIDAY = date(2025, 3, 21)  # a Friday with no rows from anyone
SATURDAY = date(2025, 3, 15)  # rows from SINOV-A only

# (entity, price_type, before, start, end, before_price, end_price, increases, missing trading days), by hand:
EXPECTED_EPISODES = {
    # 13 600 000 -> 13 800 000 -> 14 000 000; the next step is +1 so'm (below 0.01 %), which ends a strict episode
    ("SINOV-A", "range_max", "03-07", "03-10", "03-11", 13600000, 14000000, 2, 0),
    ("SINOV-A", "range_max", "03-12", "03-13", "03-13", 14000001, 14200000, 1, 0),
    ("SINOV-A", "range_max", "03-14", "03-15", "03-15", 14200000, 15000000, 1, 0),  # +5.63 %, on the Saturday
    # no rows on 03-18 and 03-19 (2 missing, within the 2-day gap) and the holiday 03-21 (1 missing)
    ("SINOV-A", "range_max", "03-17", "03-20", "03-24", 15000000, 15200000, 2, 3),
    ("SINOV-A", "range_min", "03-04", "03-05", "03-05", 13000000, 13100000, 1, 0),
    ("SINOV-A", "range_min", "03-12", "03-13", "03-13", 13100000, 13300000, 1, 0),
    ("SINOV-B", "range_max", "03-03", "03-04", "03-06", 12800000, 13100000, 3, 0),  # +2.34 %: persistent
    ("SINOV-B", "range_max", "03-20", "03-24", "03-24", 13000000, 13100000, 1, 1),  # across the holiday
    # 03-25 .. 03-27 missing (3 > 2): the gap closes the episode above and the increase after it starts a new one
    ("SINOV-B", "range_max", "03-24", "03-28", "03-28", 13100000, 13200000, 1, 3),
    ("SINOV-B", "range_min", "03-05", "03-06", "03-06", 12500000, 12600000, 1, 0),
}


@pytest.fixture(scope="module")
def converted() -> tuple[bytes, dict[int, dict[str, str]]]:
    raw = synthetic_fixture_bytes()
    lines = {
        n: {"date": r["date"], "entity": r["entity"], "price_type": r["price_type"], "price": r["price"]}
        for n, r in enumerate(
            csv.DictReader(io.StringIO(raw.decode())), 2
        )  # file lines: the header is line 1
    }
    return raw, lines


def _line(lines: dict[int, dict[str, str]], obs_id: str) -> dict[str, str]:
    kind, n = obs_id.split(":")
    assert kind == "line"
    return lines[int(n)]


def _verify(raw: bytes) -> UploadVerification:
    return verify_upload(raw, Provenance.observed_public, default_rules(), NO_RATES, received_on=RECEIVED)


def _md(d: date) -> str:
    return d.isoformat()[5:]


def test_fixture_is_accepted_whole_with_the_hand_computed_episodes(converted) -> None:  # type: ignore[no-untyped-def]
    raw, lines = converted
    out = _verify(raw)
    assert (out.rows_read, out.rows_accepted, out.rejected, out.series) == (68, 68, [], 4)
    got = {
        (
            e.entity_label,
            e.price_type,
            _md(e.before_date),
            _md(e.start_date),
            _md(e.end_date),
            int(e.before_price),
            int(e.end_price),
            e.increases,
            e.missing_trading_days,
        )
        for e in out.episodes
    }
    assert got == EXPECTED_EPISODES
    assert out.episodes_total == len(EXPECTED_EPISODES)
    # only the last one is still open: it ends on the file's last day
    assert [(e.entity_label, _md(e.start_date)) for e in out.episodes if e.status == "ongoing"] == [
        ("SINOV-B", "03-28")
    ]
    # two sellers are too few for a market benchmark (it excludes the entity): no deviation signal is invented
    assert not [s for s in out.signals if s.kind == "abnormal_market_deviation"]


def test_hand_computed_signals(converted) -> None:  # type: ignore[no-untyped-def]
    raw, _ = converted
    out = _verify(raw)
    sudden = [
        (s.entity_label, s.price_type, s.start_date) for s in out.signals if s.kind == "sudden_price_increase"
    ]
    assert sudden == [("SINOV-A", "range_max", SATURDAY)]  # the only step of 5 % or more: 14.2 -> 15.0 mln
    persistent = [
        (s.entity_label, s.price_type, s.start_date, s.end_date)
        for s in out.signals
        if s.kind == "persistent_price_increase"
    ]
    assert persistent == [
        ("SINOV-B", "range_max", date(2025, 3, 4), date(2025, 3, 6))
    ]  # 3 increases, +2.34 %


def test_every_episode_is_recomputable_from_its_lines(converted) -> None:  # type: ignore[no-untyped-def]
    raw, lines = converted
    out = _verify(raw)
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
    out = _verify(raw)
    sudden = [s for s in out.signals if s.kind == "sudden_price_increase"]
    assert sudden
    for s in sudden:
        prev, cur = (_line(lines, i) for i in s.evidence_observation_ids)
        pct = float((Decimal(cur["price"]) / Decimal(prev["price"]) - 1) * 100)
        assert s.observed["change_pct"] == pytest.approx(pct, abs=1e-4) and pct >= 5.0
        assert cur["date"] == s.start_date.isoformat() and s.observed["previous_date"] == prev["date"]


def _seller_a_max_matrix(converted, min_move_pct: float):  # type: ignore[no-untyped-def]
    raw, _ = converted
    up = parse_upload(raw, Provenance.observed_public, RECEIVED)
    assert up.rejected == []
    con = load_into_duckdb(up)
    try:
        service.clear_cache()
        req = MatrixRequest(
            dataset_id=up.dataset.dataset_id,
            entity_id=["SINOV-A"],
            price_type="range_max",
            date_from=date(2025, 3, 3),
            date_to=date(2025, 3, 28),
            min_move_pct=min_move_pct,
        )
        resp = service.matrix(con, "upload-fixture", req, default_rules(), NO_RATES)
    finally:
        con.close()
        service.clear_cache()
    [row] = resp.rows
    return resp, [c for c in row.cells if c.status == "observed"]


def test_rounding_jitter_is_not_painted_at_the_default_floor(converted) -> None:  # type: ignore[no-untyped-def]
    """SINOV-A range_max moves by single so'm (e.g. 13 600 000 -> 13 600 001). At the rule's default floor those
    changes are shown with their exact value as below_min_move and start no episode; at 0 they count as increases."""
    floor = default_rules().f("price_episode", "min_move_pct")
    assert floor == 0.01
    resp, cells = _seller_a_max_matrix(converted, floor)

    def exact_pct(c):  # type: ignore[no-untyped-def]
        return (c.change_abs / (c.price - c.change_abs)) * 100

    jitter = [c for c in cells if c.change_abs and abs(exact_pct(c)) < floor]
    assert sorted(_md(c.date) for c in jitter if c.change_abs > 0) == ["03-04", "03-05", "03-12", "03-25"]
    assert sorted(_md(c.date) for c in jitter if c.change_abs < 0) == ["03-06", "03-07", "03-26"]
    assert all(
        c.change_pct != 0 for c in jitter
    )  # shown to 6 decimals: a 1-so'm step is not displayed as 0 %
    painted = {"increase", "decrease", "consecutive_increase", "episode", "episode_start", "sudden_increase"}
    for c in jitter:
        assert "below_min_move" in c.flags and not painted & set(c.flags), (c.date, c.flags)
        assert c.change_abs is not None and c.change_abs != 0  # the exact change is still shown
    below = next(i for i in resp.legend if i.flag == "below_min_move")
    assert "0.01 %" in below.condition and "price_episode v2" in below.condition and below.tone == "neutral"

    raw_resp, raw_cells = _seller_a_max_matrix(converted, 0.0)
    by_date = {c.date: c for c in raw_cells}
    rising = [by_date[c.date] for c in jitter if c.change_abs > 0]
    assert all("increase" in c.flags and "below_min_move" not in c.flags for c in rising)
    red = sum("consecutive_increase" in c.flags for c in raw_cells)
    red_jitter = sum("consecutive_increase" in c.flags for c in rising)
    assert red_jitter > 0  # at 0, rounding noise is painted red as consecutive increases
    assert sum("consecutive_increase" in c.flags for c in cells) < red


def test_no_weekday_is_non_trading_and_missing_days_recompute(converted) -> None:  # type: ignore[no-untyped-def]
    """Review H2: without an official schedule a weekday is a trading day (so the holiday is a missing day) and an
    observed weekend day is one too; an episode's missing trading days are the trading days in (before, end] on which
    its series has no row."""
    raw, lines = converted
    resp, _ = _seller_a_max_matrix(converted, 0.01)
    assert not [d for d in resp.dates if d.weekday() < 5 and resp.calendar[d.isoformat()] is False]
    assert resp.calendar[HOLIDAY.isoformat()] is True and resp.calendar[SATURDAY.isoformat()] is True
    missing = sorted(_md(c.date) for c in resp.rows[0].cells if c.status == "missing")
    assert missing == ["03-18", "03-19", "03-21"]
    file_days = {date.fromisoformat(r["date"]) for r in lines.values()}
    out = _verify(raw)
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
