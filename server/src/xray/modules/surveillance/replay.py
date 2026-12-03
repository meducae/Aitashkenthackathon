"""GET /surveillance/replay: Market Replay of stored price observations (decision 46, directive 09).

One frame per calendar day of the window. A frame holds the stored observation of each series on that day (a series
without one is absent: nothing is filled in), the upward episodes open that day as the data then showed them, and
the signals whose condition held on that day's data. find_episodes looks only back, so an episode on day D is
engine.span_as_of of the episode the whole window yields (its key is the stored episode's); the rules evaluated are the
ones a series decides from its own points (sudden_price_increase, persistent_price_increase) with the run's
thresholds and the insufficient_data tier cap on the points up to D. Rules that need peers or a full history
(abnormal_market_deviation, structural_price_change, sharp_price_swing) are not replayed, and the response says so.

Limits (decision 46): at most REPLAY_MAX_TRADING_DAYS trading days, at most REPLAY_MAX_SERIES series (the most
observed in the window first; the total is returned, never a silent cap). This is not an order-book replay: the data
are observed prices, not orders."""

from __future__ import annotations

import bisect
from dataclasses import replace
from datetime import date, timedelta
from typing import Any

from xray.contracts.surveillance import (
    REPLAY_MAX_SERIES,
    REPLAY_MAX_TRADING_DAYS,
    ReplayEpisode,
    ReplayFrame,
    ReplayOut,
    ReplayQuery,
    ReplaySeries,
    ReplaySignal,
    ReplayValue,
)
from xray.core.errors import UnprocessableData
from xray.core.schemas import OBSERVED_FAMILY
from xray.modules.surveillance import data, service
from xray.modules.surveillance.context import LIMIT_LEAD, LIMIT_NOT_OBSERVED
from xray.modules.surveillance.data import SeriesFilter
from xray.modules.surveillance.detectors import (
    SignalDraft,
    cap_tier,
    guard_signals,
    persistent_signals,
    series_insufficiency,
    sudden_signals,
)
from xray.modules.surveillance.engine import (
    Change,
    EpisodeSpan,
    Series,
    TradingCalendar,
    compute_changes,
    find_episodes,
    span_as_of,
)
from xray.modules.surveillance.rules import RuleSet

DEFAULT_TRADING_DAYS = 60
LIMIT_REPLAY = (
    "Bu birja buyurtmalar kitobining takrorlanishi emas: saqlangan narx kuzatuvlari kunma-kun ko‘rsatiladi. "
    "Kuzatilmagan kun bo‘sh qoladi, hech narsa to‘ldirilmaydi."
)
LIMIT_REPLAY_RULES = (
    "Kadrlarda faqat qatorning o‘z kuzatuvlaridan o‘sha kungacha hisoblanadigan qoidalar bor: keskin o‘sish, "
    "barqaror o‘sish va ma’lumot muammolari (narx miqyosi uzilishi o‘sha kuni signal bilan ko‘rsatiladi va o‘sish "
    "hisoblanmaydi; bir kunda bir nechta narx bo‘lsa, o‘sha kun qiymatsiz qoladi). Bozorga nisbatan og‘ish, tarkibiy o‘zgarish va 716-son qaror mezoni boshqa qatorlar yoki to‘liq "
    "tarixni talab qiladi, bu yerda ko‘rsatilmaydi."
)
LIMIT_REPLAY_DATES = (
    "Qiymat kuzatuv sanasida turadi: keyinroq yuborilgan fayldagi qator ham o‘z kuzatuv sanasida ko‘rinadi."
)


def _cap_limitation(total: int) -> str:
    return (
        f"Oynada {total} ta qator bor; eng ko‘p kuzatilgan {REPLAY_MAX_SERIES} tasi ko‘rsatildi. Boshqalarini "
        "series_key bilan tanlang."
    )


def _window(q: ReplayQuery, calendar: TradingCalendar, series: list[Series]) -> tuple[date, date]:
    last = max(s.points[-1].obs_date for s in series)
    first = min(s.points[0].obs_date for s in series)
    date_to = q.date_to or last
    if q.date_from is not None:
        date_from = q.date_from
    else:
        trading = calendar.trading_in(first, date_to)
        date_from = trading[-DEFAULT_TRADING_DAYS] if len(trading) >= DEFAULT_TRADING_DAYS else first
    if date_from > date_to:
        raise UnprocessableData("date_from date_to dan keyin bo‘lmasin.", code="invalid_window")
    # a day outside the dataset's calendar is unknown, so it counts as a possible trading day (never fewer frames
    # than the limit promises to bound)
    span = (date_to - date_from).days + 1
    trading_days = sum(
        1 for i in range(span) if calendar.is_trading(date_from + timedelta(days=i)) is not False
    )
    if trading_days > REPLAY_MAX_TRADING_DAYS:
        raise UnprocessableData(
            f"Takrorlash oynasi ko‘pi bilan {REPLAY_MAX_TRADING_DAYS} savdo kuni (tanlangan: {trading_days}); "
            "oraliqni qisqartiring.",
            code="window_too_long",
            extra={"max_trading_days": REPLAY_MAX_TRADING_DAYS},
        )
    return date_from, date_to


class _SeriesReplay:
    """One series' frames: its values, its episodes as known on each day, the signals that held that day."""

    def __init__(self, s: Series, calendar: TradingCalendar, rules: RuleSet, date_to: date) -> None:
        self.s = s
        self.calendar = calendar
        self.rules = rules
        self.params = service.episode_params(rules)
        self.dates = [p.obs_date for p in s.points]
        self.changes: list[Change] = compute_changes(
            s.points, calendar, self.params.min_move_pct, rules.f("price_data_guard", "max_ratio")
        )
        self.spans: list[EpisodeSpan] = find_episodes(
            s.points, self.changes, calendar, self.params, as_of=date_to
        )
        self._as_of: dict[tuple[int, int], EpisodeSpan] = {}

    def last_index(self, day: date) -> int:
        return bisect.bisect_right(self.dates, day) - 1

    def value(self, day: date) -> ReplayValue | None:
        i = self.last_index(day)
        if i < 0 or self.dates[i] != day:
            return None
        p = self.s.points[i]
        return ReplayValue(series_key=self.s.key.key, price=p.price, observation_ids=list(p.observation_ids))

    def episodes(self, day: date) -> list[EpisodeSpan]:
        """The episodes open on this day as the data up to it showed them, and those a change that day ended."""
        last = self.last_index(day)
        out: list[EpisodeSpan] = []
        for n, span in enumerate(self.spans):
            if span.start_date > day or (span.closed_on is not None and span.closed_on < day):
                continue
            if span.closed_on == day:
                out.append(span)
                continue
            trailing = self.calendar.trading_after(self.dates[last], day)
            if trailing > self.params.max_gap_trading_days:
                continue  # unobserved for longer than the rule allows: as find_episodes would say, not open
            key = (n, last)
            if key not in self._as_of:
                self._as_of[key] = span_as_of(self.s.points, self.changes, span, last, "ongoing")
            out.append(self._as_of[key])
        return out

    def signals(self, day: date, episodes: list[EpisodeSpan]) -> list[SignalDraft]:
        last = self.last_index(day)
        # price_data_guard as of this day: a conflict is said on its own day, with the conflicts known by then (the
        # stored signal's first day, so the same key); a scale break on the day of its change
        known = tuple(c for c in self.s.conflict_days if c[0] <= day)
        prefix = replace(
            self.s,
            points=self.s.points[: last + 1],
            conflict_days=known if known and known[-1][0] == day else (),
        )
        changes = self.changes[: max(last, 0)]
        at = [n for n, c in enumerate(changes) if c.obs_date == day]
        drafts = guard_signals(
            prefix, [changes[n] for n in at if changes[n].kind == "scale_break"], self.calendar, self.rules
        )
        if at:
            # each of today's changes with the 20 before it, the baseline the stored run measures it against
            window = changes[max(0, at[0] - 20) : at[-1] + 1]
            drafts += [
                d
                for d in sudden_signals(prefix, window, self.calendar, self.rules, None)
                if d.end_date == day
            ]
        if last >= 0:
            drafts += persistent_signals(
                prefix, episodes, [None] * len(episodes), self.calendar, self.rules, self.params.mode
            )
        weak = series_insufficiency(prefix, self.calendar, self.rules) if drafts and prefix.points else None
        return drafts if weak is None else [cap_tier(d, weak) for d in drafts]


def _episode(r: _SeriesReplay, e: EpisodeSpan) -> ReplayEpisode:
    return ReplayEpisode(
        episode_key=service.episode_key(r.s.key.key, e.start_date, r.params, r.rules),
        series_key=r.s.key.key,
        start_date=e.start_date,
        before_price=e.before_price,
        last_price=e.end_price,
        increases=e.increases,
        cumulative_pct=e.cumulative_pct,
        status="ongoing" if e.closed_on is None else "closed",
    )


def _signal(d: SignalDraft) -> ReplaySignal:
    return ReplaySignal(
        signal_key=d.signal_key,
        kind=d.kind,
        title=d.title,
        series_key=d.series_key or "",
        priority_tier=d.priority_tier,  # type: ignore[arg-type]
    )


def replay(con: Any, snapshot_id: str | None, q: ReplayQuery, rules: RuleSet) -> ReplayOut:
    meta = data.require_dataset(con, q.dataset_id)
    calendar = data.load_calendar(con, meta)
    loaded = [
        s
        for s in data.load_series(
            con,
            meta,
            SeriesFilter(price_types=(q.price_type,), product_keys=(q.product_key,), date_to=q.date_to),
        )
        if s.points and (not q.series_key or s.key.key in q.series_key)
    ]
    if not loaded:
        raise UnprocessableData("Bu mahsulot va narx turi bo‘yicha kuzatuv topilmadi.", code="unknown_series")
    date_from, date_to = _window(q, calendar, loaded)
    observed = {s.key.key: sum(1 for p in s.points if date_from <= p.obs_date <= date_to) for s in loaded}
    in_window = sorted(
        (s for s in loaded if observed[s.key.key]), key=lambda s: (-observed[s.key.key], s.key.key)
    )
    chosen = in_window[:REPLAY_MAX_SERIES]
    replays = [_SeriesReplay(s, calendar, rules, date_to) for s in chosen]
    frames: list[ReplayFrame] = []
    day = date_from
    while day <= date_to:
        values: list[ReplayValue] = []
        episodes: list[ReplayEpisode] = []
        signals: list[ReplaySignal] = []
        for r in replays:
            v = r.value(day)
            if v is not None:
                values.append(v)
            spans = r.episodes(day)
            episodes.extend(_episode(r, e) for e in spans)
            signals.extend(_signal(d) for d in r.signals(day, spans))
        frames.append(
            ReplayFrame(
                date=day,
                trading_day=bool(calendar.is_trading(day)),
                values=values,
                episodes=episodes,
                signals=signals,
            )
        )
        day += timedelta(days=1)
    limitations = [LIMIT_REPLAY, LIMIT_REPLAY_RULES, LIMIT_REPLAY_DATES, LIMIT_LEAD]
    if len(in_window) > len(chosen):
        limitations.append(_cap_limitation(len(in_window)))
    if meta.provenance.value not in OBSERVED_FAMILY:
        limitations.append(LIMIT_NOT_OBSERVED)
    return ReplayOut(
        context=service.data_context(meta, snapshot_id),
        data_class=meta.provenance,
        product_key=q.product_key,
        price_type=q.price_type,
        date_from=date_from,
        date_to=date_to,
        series=[
            ReplaySeries(
                series_key=s.key.key,
                entity_id=s.key.entity_id,
                entity_label=s.entity_label,
                spec_label=s.spec_label,
                region_id=s.key.region_id,
                price_unit_label=s.price_unit_label,
                frequency=s.frequency,
            )
            for s in chosen
        ],
        series_total=len(in_window),
        frames=frames,
        limitations=limitations,
    )
