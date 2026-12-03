"""Market Replay (decision 46): stored observations frame by frame; episodes and signals as the data showed them that
day, never in hindsight."""

from __future__ import annotations

import random
from datetime import date, timedelta
from decimal import Decimal

import pytest
from surveillance_helpers import NO_RATES

from xray.contracts.surveillance import ReplayQuery
from xray.core.errors import UnprocessableData
from xray.core.schemas import Provenance
from xray.modules.sources.catalog import PRICE_CSV_V1
from xray.modules.surveillance import replay, upload
from xray.modules.surveillance.engine import (
    DayPoint,
    EpisodeParams,
    TradingCalendar,
    compute_changes,
    find_episodes,
    span_as_of,
)
from xray.modules.surveillance.rules import default_rules

RECEIVED = date(2026, 12, 3)
MON = date(2026, 1, 5)


def _weekdays(start: date, n: int) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


@pytest.mark.parametrize("max_ratio", [None, 10.0])
@pytest.mark.parametrize("mode", ["strict", "non_decreasing", "flat_interrupted"])
def test_an_episode_as_of_a_day_equals_the_engine_on_the_data_up_to_that_day(
    mode: str, max_ratio: float | None
) -> None:
    """span_as_of on the whole series' episode equals find_episodes run on the prefix, at every point; with the
    price_data_guard on, the walk also switches scale (x12 and back), so breaks end episodes in the prefixes too."""
    rnd = random.Random(716)
    params = EpisodeParams(mode=mode, min_move_pct=0.01, max_gap_trading_days=2, max_flat_run=2)  # type: ignore[arg-type]
    breaks = 0
    for _ in range(40):
        days, price, points, scale = _weekdays(MON, 80), Decimal(1000), [], 1
        for i, d in enumerate(days):
            if rnd.random() < 0.15:
                continue  # missing; several in a row make a gap
            price += rnd.choice((0, 0, 5, 10, 20, -1, -30))
            if max_ratio and rnd.random() < 0.06:
                scale = 13 - scale  # 1 <-> 12: a unit mix-up in the data
            points.append(DayPoint(d, price * scale, (f"o{i}",)))
        cal = TradingCalendar.weekday_rule({p.obs_date for p in points})
        changes = compute_changes(points, cal, params.min_move_pct, max_ratio)
        breaks += sum(c.kind == "scale_break" for c in changes)
        whole = find_episodes(points, changes, cal, params, as_of=points[-1].obs_date)
        for k in range(len(points)):
            prefix = find_episodes(points[: k + 1], changes[:k], cal, params, as_of=points[k].obs_date)
            for p in prefix:
                [full] = [w for w in whole if w.start_index == p.start_index]
                if p.closed_on is None:  # still running at day k: what replay shows that day
                    assert span_as_of(points, changes, full, k, p.status) == p
                else:  # ended by day k: the same as the whole series says
                    assert p == full
    assert (breaks > 0) == bool(max_ratio)  # the guarded variant really crosses breaks


def _csv(rows: list[tuple[date, str, str]]) -> bytes:
    lines = [",".join(PRICE_CSV_V1)]
    lines += [
        f"{d.isoformat()},{who},,sugar,,t,range_min,{price},,,r{i}" for i, (d, who, price) in enumerate(rows)
    ]
    return ("\n".join(lines) + "\n").encode()


def _load(raw: bytes):  # type: ignore[no-untyped-def]
    up = upload.parse_upload(raw, Provenance.observed_public, RECEIVED)
    return upload.load_into_duckdb(up), up.dataset.dataset_id


DAYS = _weekdays(MON, 8)  # Mon 5 Jan .. Wed 14 Jan 2026 (a weekend inside)
ALFA = ["100", "103", "106", "109", "112", "100", "100", "100"]  # four rises, then a fall on day 5
BETA = ["200", "200", None, "220", "220", "220", "220", "220"]  # a missing Wednesday, then +10 % on Thursday
RAW = _csv(
    [(d, "Alfa", p) for d, p in zip(DAYS, ALFA, strict=True)]
    + [(d, "Beta", p) for d, p in zip(DAYS, BETA, strict=True) if p is not None]
)


def _verified():  # type: ignore[no-untyped-def]
    return upload.verify_upload(
        RAW, Provenance.observed_public, default_rules(), NO_RATES, received_on=RECEIVED
    )


def _replay(**kw):  # type: ignore[no-untyped-def]
    con, ds = _load(RAW)
    product_key = _verified().episodes[0].product_key  # the series' product key, as ingest builds it
    query = ReplayQuery(dataset_id=ds, product_key=product_key, price_type="range_min", **kw)
    return replay.replay(con, None, query, default_rules())


def test_frames_hold_only_stored_observations_and_what_each_day_knew() -> None:
    verified = _verified()
    out = _replay()
    assert (out.date_from, out.date_to) == (DAYS[0], DAYS[-1])
    assert [f.date for f in out.frames] == [
        DAYS[0] + timedelta(days=i) for i in range((DAYS[-1] - DAYS[0]).days + 1)
    ]
    by_day = {f.date: f for f in out.frames}
    saturday = DAYS[4] + timedelta(days=1)
    assert by_day[saturday].trading_day is False and by_day[saturday].values == []
    keys = {s.entity_label: s.series_key for s in out.series}
    # sparse values: Beta has no stored price on Wednesday, and nothing is filled in
    assert [v.series_key for v in by_day[DAYS[2]].values] == [keys["Alfa"]]
    assert all(v.observation_ids for f in out.frames for v in f.values)
    # Alfa's episode grows day by day as the data then showed it, and closes on the day of the fall
    alfa = [(f.date, e) for f in out.frames for e in f.episodes if e.series_key == keys["Alfa"]]
    assert [(d, e.increases, e.status) for d, e in alfa if by_day[d].trading_day] == [
        (DAYS[1], 1, "ongoing"),
        (DAYS[2], 2, "ongoing"),
        (DAYS[3], 3, "ongoing"),
        (DAYS[4], 4, "ongoing"),
        (DAYS[5], 4, "closed"),
    ]
    final = next(e for e in verified.episodes if e.series_key == keys["Alfa"])
    assert {e.episode_key for _, e in alfa} == {final.episode_key}  # the stored episode's key on every frame
    # the persistent signal appears the day its third rise makes it hold, with the run's key; never before
    persistent = {f.date: s for f in out.frames for s in f.signals if s.kind == "persistent_price_increase"}
    assert min(persistent) == DAYS[3]
    stored = {s.signal_key for s in verified.signals if s.kind == "persistent_price_increase"}
    assert {s.signal_key for s in persistent.values()} == stored
    # Beta's +10 % after a missing day is a sudden rise on Thursday only (one missing day is within the rule)
    sudden = [
        (f.date, s.series_key) for f in out.frames for s in f.signals if s.kind == "sudden_price_increase"
    ]
    assert sudden == [(DAYS[3], keys["Beta"])]
    assert out.series_total == 2 and any(
        "buyurtmalar kitobining takrorlanishi emas" in x for x in out.limitations
    )


def test_the_window_and_the_series_are_capped_and_the_cap_is_said(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(UnprocessableData) as long:
        _replay(date_from=MON, date_to=MON + timedelta(days=400))
    assert long.value.code == "window_too_long"
    with pytest.raises(UnprocessableData) as backwards:
        _replay(date_from=DAYS[3], date_to=DAYS[1])
    assert backwards.value.code == "invalid_window"
    monkeypatch.setattr(replay, "REPLAY_MAX_SERIES", 1)
    out = _replay()
    assert len(out.series) == 1 and out.series_total == 2
    assert out.series[0].entity_label == "Alfa"  # the most observed in the window first
    assert any("eng ko‘p kuzatilgan 1 tasi" in x for x in out.limitations)
    assert {v.series_key for f in out.frames for v in f.values} == {out.series[0].series_key}


def test_a_scale_break_and_a_conflict_are_said_on_their_day_and_never_rise() -> None:
    """price_data_guard in replay (snp_20261202T211902_36c47d: +10,126 % in a day from two merged contracts): the
    break day keeps its stored price and gets a data-issue signal, with no sudden rise and no episode across it; a
    day with two prices has no value and gets its data-issue signal that day; both keys are the stored run's."""
    from xray.modules.surveillance import data, service
    from xray.modules.surveillance.data import SeriesFilter

    days = _weekdays(MON, 6)
    prices = ["1000", "1010", "1020", "104305.20", "104400", "104500"]  # x102.26 on day 3
    con, ds = _load(_csv([(d, "Gamma", p) for d, p in zip(days, prices, strict=True)]))
    con.execute(
        "INSERT INTO obs.price_observations SELECT * REPLACE (price * 2 AS price, observation_id || '-b' AS "
        "observation_id) FROM obs.price_observations WHERE dataset_id = ? AND obs_date = ?",
        [ds, days[1]],
    )  # day 1 now has 1010 and 2020: the source publishes one price a day, so this is a conflict
    con.execute(
        "UPDATE meta.datasets SET observation_kind = 'exchange_price_range' WHERE dataset_id = ?", [ds]
    )
    meta = data.require_dataset(con, ds)
    [s] = data.load_series(con, meta, SeriesFilter())
    query = ReplayQuery(dataset_id=ds, product_key=s.key.product_key, price_type="range_min")
    out = replay.replay(con, None, query, default_rules())
    by_day = {f.date: f for f in out.frames}
    assert by_day[days[1]].values == [] and [v.price for v in by_day[days[3]].values] == [
        Decimal("104305.2000")
    ]
    said = [(f.date, x.title.split(":")[0], x.priority_tier) for f in out.frames for x in f.signals]
    assert said == [
        (days[1], "Ma’lumot ziddiyati", "info"),
        (days[3], "Ma’lumot muammosi", "info"),
    ]  # and no sudden or persistent rise anywhere: +2 % before the break, +0.1 % steps after it
    # the episode before the break closes on it; the one after starts from the post-break price
    seen = {
        (e.start_date, e.before_price, e.status) for f in out.frames for e in f.episodes if f.date == days[3]
    }
    assert seen == {(days[2], Decimal("1000.0000"), "closed")}
    assert {e.before_price for f in out.frames for e in f.episodes if e.start_date > days[3]} == {
        Decimal("104305.2000")
    }
    assert max(e.cumulative_pct for f in out.frames for e in f.episodes) < 3
    stored = service.compute_dataset(con, meta, default_rules(), NO_RATES, market_signals=False)
    guard = {d.signal_key for d in stored.signals if d.rule_id == "price_data_guard"}
    assert {x.signal_key for f in out.frames for x in f.signals} == guard and len(guard) == 2


def test_a_weekly_series_says_week_and_a_demo_dataset_says_so() -> None:
    """Directive 11 §20: every chart states its frequency (the stored observations', as loaded) and, for a generated
    demo dataset (meta.dataset_demo, decision 53), that it is one; an ordinary dataset is never marked demo."""
    from xray.modules.surveillance import data, service
    from xray.modules.surveillance.data import SeriesFilter

    days = [MON + timedelta(weeks=i) for i in range(4)]
    con, ds = _load(_csv([(d, "Delta", p) for d, p in zip(days, ["100", "101", "102", "103"], strict=True)]))
    meta = data.require_dataset(con, ds)
    assert service.data_context(meta, None).demo is False
    [daily] = data.load_series(con, meta, SeriesFilter())
    query = ReplayQuery(dataset_id=ds, product_key=daily.key.product_key, price_type="range_min")
    assert [x.frequency for x in replay.replay(con, None, query, default_rules()).series] == ["day"]
    con.execute("UPDATE obs.price_observations SET freq = 'week' WHERE dataset_id = ?", [ds])
    con.execute("INSERT INTO meta.dataset_demo VALUES (?, 'test', '1', 'seed')", [ds])
    meta = data.require_dataset(con, ds)
    assert data.load_series(con, meta, SeriesFilter()) == []  # the daily rules never read weekly rows as days
    [weekly] = data.load_series(con, meta, SeriesFilter(freq="week"))
    assert weekly.frequency == "week" and [p.obs_date for p in weekly.points] == days
    assert service.data_context(meta, None).demo is True
