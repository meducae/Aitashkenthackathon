"""Decision 42 selection rules on plain values: when a stored set's inputs were all known, and which set is served."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

from xray.core.errors import UnprocessableData
from xray.modules.market_dna.service import select_set, set_known_from

UNKNOWN = (None, None)


@pytest.mark.parametrize(
    ("window_end", "freq", "lags", "known"),
    [
        # A week starting Monday 3 March: its last day is Sunday 9 March.
        (date(2025, 3, 3), "week", {"prices": UNKNOWN}, date(2025, 3, 10)),  # no stated lag: the week's end
        (
            date(2025, 3, 3),
            "week",
            {"prices": (3, "stated")},
            date(2025, 3, 12),
        ),  # from the last day, not the start
        # FX published 20 days after its date: the set waits for it, whatever the prices' own lag.
        (date(2025, 3, 3), "week", {"prices": UNKNOWN, "fx": (20, "stated")}, date(2025, 3, 29)),
        (date(2025, 3, 1), "month", {"prices": UNKNOWN}, date(2025, 4, 1)),
        (date(2025, 3, 1), "month", {"prices": (10, "lower_bound")}, date(2025, 4, 10)),
        (date(2025, 3, 5), "day", {"prices": (0, "observed")}, date(2025, 3, 5)),  # released the same day
    ],
)
def test_a_set_is_known_when_its_slowest_input_is(
    window_end: date, freq: str, lags: dict[str, tuple[int | None, str | None]], known: date
) -> None:
    assert set_known_from(window_end, freq, lags) == known


def _row(price_type: str, window_end: date) -> SimpleNamespace:
    return SimpleNamespace(price_type=price_type, window_end=window_end)


def test_the_price_type_is_decided_on_every_stored_set() -> None:
    rows = [
        _row("retail_shelf", date(2025, 6, 2)),
        _row("listed", date(2025, 6, 2)),
        _row("retail_shelf", date(2025, 1, 6)),
    ]
    only_old = lambda r: r.window_end < date(2025, 3, 1)  # noqa: E731 - a known() predicate
    with pytest.raises(UnprocessableData) as err:  # a date that hides one type never picks the other
        select_set(rows, None, only_old)
    assert err.value.code == "price_type_required" and err.value.extra == {"known": "listed, retail_shelf"}
    # A named type: the query has already kept only its sets (newest first).
    shelf = [r for r in rows if r.price_type == "retail_shelf"]
    assert select_set(shelf, "retail_shelf", None) is shelf[0]
    assert select_set(shelf, "retail_shelf", only_old) is shelf[1]  # the newest one known
    assert select_set([r for r in rows if r.price_type == "listed"], "listed", only_old) is None
