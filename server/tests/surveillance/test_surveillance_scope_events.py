"""Directive 12 §5 (F2): the scope of counts and the event grouping of one contract's min and max. Pure functions and
a tiny in-memory snapshot; the routes are tested in test_surveillance_api.py."""

from __future__ import annotations

from datetime import date
from typing import Any

import duckdb

from xray.modules.surveillance import data, events, scope


def day(n: int) -> date:
    return date(2026, 11, n)


def _snapshot() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute("CREATE SCHEMA obs")
    con.execute(
        "CREATE TABLE obs.price_observations (dataset_id VARCHAR, product_key VARCHAR, product_id VARCHAR,"
        " spec_label VARCHAR, freq VARCHAR, eligible BOOLEAN)"
    )
    con.execute("CREATE TABLE obs.monitored_products (registry_id VARCHAR, product_id VARCHAR)")
    con.executemany(
        "INSERT INTO obs.price_observations VALUES ('ds', ?, ?, ?, 'day', true)",
        [
            ("sugar~a1", "sugar", "Shakar TS-2"),
            ("sugar~b2", "sugar", "Shakar oq"),
            ("cement~c3", "cement", "Sement M400"),
        ],
    )
    con.executemany(
        "INSERT INTO obs.monitored_products VALUES (?, ?)",
        [("essential_goods", "sugar"), ("exchange_listed", "cement"), ("exchange_listed", "sugar")],
    )
    return con


def test_the_social_basket_is_registry_b_and_a_product_id_names_its_family() -> None:
    con = _snapshot()
    everything = scope.resolve(con, "ds", "all")
    assert everything.product_keys is None and everything.product_count() == 3
    assert everything.label == "Barcha birja shartnomalari" and everything.basis
    basket = scope.resolve(con, "ds", "social_basket")
    assert basket.product_keys == ("sugar~a1", "sugar~b2") and basket.label == "Ijtimoiy savat"
    assert "VMQ-716" in basket.basis
    assert scope.resolve(con, "ds", "all", product_id="cement").product_keys == ("cement~c3",)
    assert (
        scope.resolve(con, "ds", "social_basket", product_id="cement").product_keys == ()
    )  # not in registry B
    assert scope.resolve(con, "ds", "all", product_keys=["sugar~b2"]).product_keys == ("sugar~b2",)
    assert not scope.in_family("sugarcane~x", "sugar") and scope.in_family("sugar", "sugar")


def test_a_product_is_named_by_its_uzbek_title_and_the_source_text_is_the_fallback() -> None:
    """F2f (data found it): the queue and the enterprise page showed the source's Russian text as the product name.
    The label is the catalogue's title, norm.product_keys.label_uz; the source text only where no title is stated,
    and a snapshot without the catalogue table keeps the source text."""
    con = _snapshot()
    con.execute(
        "UPDATE obs.price_observations SET spec_label = 'Сахар белый ТС-2' WHERE product_key = 'sugar~a1'"
    )
    assert {k: label for k, label, _ in data.load_products(con, "ds")}["sugar~a1"] == "Сахар белый ТС-2"
    con.execute("CREATE SCHEMA norm")
    con.execute("CREATE TABLE norm.product_keys (product_key VARCHAR PRIMARY KEY, label_uz VARCHAR NOT NULL)")
    con.executemany(
        "INSERT INTO norm.product_keys VALUES (?, ?)", [("sugar~a1", "Oq shakar, TS-2"), ("sugar~b2", "")]
    )
    labels = {k: label for k, label, _ in data.load_products(con, "ds")}
    assert labels == {"sugar~a1": "Oq shakar, TS-2", "sugar~b2": "Shakar oq", "cement~c3": "Sement M400"}
    assert scope.resolve(con, "ds", "all").product_labels == labels  # the queue's and the movers' names


def _key(price_type: str, entity: str = "E1") -> str:
    return f"ds|{entity}|sugar~a1|{price_type}|t|exchange|spot"


def _episode(price_type: str, start: date, end: date, entity: str = "E1") -> dict[str, Any]:
    return {"series_key": _key(price_type, entity), "start_date": start, "end_date": end}


def _signal(kind: str, price_type: str | None, start: date, end: date, key: str = "") -> dict[str, Any]:
    series_key = _key(price_type) if price_type else None
    return {
        "kind": kind,
        "series_key": series_key,
        "period_start": start,
        "period_end": end,
        "signal_key": key or kind,
    }


def test_min_and_max_of_one_contract_over_one_window_are_one_event() -> None:
    grouped = events._group(
        [
            _episode("range_max", day(17), day(17)),
            _episode("range_min", day(16), day(18)),
            _episode("range_max", day(24), day(25)),  # later, no overlap: an event of its own
            _episode("range_max", day(17), day(17), entity="E2"),  # another seller: never joined
        ],
        [
            _signal("sudden_price_increase", "range_max", day(17), day(17)),
            _signal(
                "insufficient_data", "range_min", day(18), day(18), key="limit-in"
            ),  # kept, inside the window
            _signal("insufficient_data", "range_min", day(2), day(3), key="limit-out"),  # outside: no event
            _signal("unusual_auction_premium", None, day(20), day(20)),  # no series: an event of its own
        ],
    )

    def who(group: str) -> str:  # the seller of a series group, or the signal of a signal-only event
        return group.split("|")[1] if "|" in group else group

    windows = sorted((who(e.group), e.start, e.end, len(e.episodes), len(e.signals)) for e in grouped)
    assert windows == [
        ("E1", day(16), day(18), 2, 2),
        ("E1", day(24), day(25), 1, 0),
        ("E2", day(17), day(17), 1, 0),
        ("signal:unusual_auction_premium", day(20), day(20), 0, 1),
    ]
    first = next(e for e in grouped if e.start == day(16))
    assert {s["signal_key"] for s in first.signals} == {"sudden_price_increase", "limit-in"}
    assert events.group_key(_key("range_min")) == events.group_key(_key("range_max"))
