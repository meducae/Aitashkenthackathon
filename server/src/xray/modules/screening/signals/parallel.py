"""Episodes of group-specific moves and their repetition (method repeated_parallel_movements, version 2: built on
exchange_weekly_sync v2 events, complete weeks only up to date_to).

Built on the weekly synchronization events (exchange_sync.detect_weekly_sync, same thresholds):

  Episode     consecutive weeks of group-specific events for one product and direction, where each week's group shares
              at least `min_group` units with the previous week's group. Its units are the union; its selected week is
              the one with the largest |d| (earliest on ties).
  Repetition  a later episode B repeats an earlier episode A of the same product and direction when
                * B starts at most `repeat_window_weeks` weeks after A ends,
                * A and B share at least `min_group` units, and
                * between them there is at least one observed non-signal week: a week in which at least `min_group`
                  of the shared units had a valid consecutive move and no group-specific event in that direction
                  contained any of them.
              A gap made only of missing weeks is not a quiet week: the two episodes then stay unrelated.

Repetition is a pattern for an analyst to review, not evidence of an agreement."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd

from xray.modules.screening.signals.exchange_sync import SyncEvent, valid_moves
from xray.modules.screening.signals.grouping import GROUP_SPECIFIC, Thresholds
from xray.modules.screening.signals.ownership import OwnershipView

METHOD_ID = "repeated_parallel_movements"
METHOD_VERSION = "2"  # 2: exchange_weekly_sync v2 events (complete weeks only)


@dataclass
class ParallelEpisode:
    episode_id: int
    product_key: str
    direction: str
    events: list[SyncEvent]
    units: tuple[str, ...]
    repeats: int | None = None  # episode_id of the episode this one repeats
    chain_position: int = 1  # 1 for the first episode of a chain
    shared_units: tuple[str, ...] = ()
    quiet_weeks: list[date] = field(default_factory=list)

    @property
    def start(self) -> date:
        return self.events[0].week

    @property
    def end(self) -> date:
        return self.events[-1].week

    @property
    def selected(self) -> SyncEvent:
        return max(self.events, key=lambda e: (abs(e.assessment.d_pp or 0.0), -e.week.toordinal()))

    @property
    def repeated(self) -> bool:
        return self.repeats is not None


def build_episodes(events: list[SyncEvent], thresholds: Thresholds) -> list[ParallelEpisode]:
    specific = sorted(
        (e for e in events if e.classification == GROUP_SPECIFIC),
        key=lambda e: (e.product_key, e.direction, e.week),
    )
    episodes: list[ParallelEpisode] = []
    for e in specific:
        last = episodes[-1] if episodes else None
        if (
            last is not None
            and last.product_key == e.product_key
            and last.direction == e.direction
            and e.week - last.end == timedelta(weeks=1)
            and len(set(last.events[-1].group.members) & set(e.group.members)) >= thresholds.min_group
        ):
            last.events.append(e)
            last.units = tuple(sorted(set(last.units) | set(e.group.members)))
            continue
        episodes.append(
            ParallelEpisode(len(episodes) + 1, e.product_key, e.direction, [e], tuple(e.group.members))
        )
    return episodes


def link_repetitions(
    episodes: list[ParallelEpisode],
    events: list[SyncEvent],
    frame: pd.DataFrame,
    ownership: OwnershipView,
    thresholds: Thresholds,
    repeat_window_weeks: int,
) -> None:
    """Sets `repeats`, `chain_position`, `shared_units` and `quiet_weeks` in place."""
    if not episodes:
        return
    valid = valid_moves(frame.assign(unit=frame["seller_inn"].map(ownership.unit)))
    moved: dict[tuple[str, date], set[str]] = {
        (str(p), w): set(map(str, part["unit"])) for (p, w), part in valid.groupby(["product_key", "week"])
    }
    signalled: dict[tuple[str, str, date], set[str]] = {}
    for e in events:
        if e.classification == GROUP_SPECIFIC:
            signalled.setdefault((e.product_key, e.direction, e.week), set()).update(e.group.members)
    for b in episodes:
        for a in reversed([x for x in episodes if x.episode_id < b.episode_id]):
            if (a.product_key, a.direction) != (b.product_key, b.direction) or a.end >= b.start:
                continue
            if b.start - a.end > timedelta(weeks=repeat_window_weeks):
                continue
            shared = set(a.units) & set(b.units)
            if len(shared) < thresholds.min_group:
                continue
            quiet = []
            week = a.end + timedelta(weeks=1)
            while week < b.start:
                observed = moved.get((b.product_key, week), set()) & shared
                flagged = signalled.get((b.product_key, b.direction, week), set()) & shared
                if len(observed) >= thresholds.min_group and not flagged:
                    quiet.append(week)
                week += timedelta(weeks=1)
            if not quiet:
                continue
            b.repeats = a.episode_id
            b.chain_position = a.chain_position + 1
            b.shared_units = tuple(sorted(shared))
            b.quiet_weeks = quiet
            break
