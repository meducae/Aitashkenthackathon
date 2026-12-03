"""Weekly number ids come from the source's spec text, never from a product key, and the shown spec of a product is
chosen by a stated rule: ids survive a re-keying (D1 re-hashed every key and merged spellings), the published old ids
still resolve, and the choice never depends on a key hash or the size of the move."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import duckdb
import pytest

from xray.modules.public import numbers, service

DATASET = numbers.WEEKLY_DATASET
W = date(2026, 11, 16)  # the latest week
START = W - timedelta(days=numbers.WINDOW_DAYS)


def _con(series: list[tuple[str, str, list[tuple[str, date, str]]]]) -> duckdb.DuckDBPyConnection:
    """series: (product_key, product_id, [(spec text as printed, week, quote)])."""
    con = duckdb.connect()
    con.execute("CREATE SCHEMA meta")
    con.execute("CREATE SCHEMA obs")
    con.execute("CREATE TABLE meta.datasets (dataset_id VARCHAR, source_id VARCHAR, provenance VARCHAR)")
    con.execute("INSERT INTO meta.datasets VALUES (?, 'uzex_weekly_quotes', 'observed_public')", [DATASET])
    con.execute(
        "CREATE TABLE obs.price_observations (dataset_id VARCHAR, price_type VARCHAR, eligible BOOLEAN, "
        "segment VARCHAR, data_class VARCHAR, obs_date DATE, product_key VARCHAR, product_id VARCHAR, "
        "spec_label VARCHAR, price DECIMAL(18, 4), price_unit_label VARCHAR, unit VARCHAR, observation_id VARCHAR, "
        "_file_id VARCHAR, _line INTEGER)"
    )
    line = 0
    for key, product, quotes in series:
        for spec, week, quote in quotes:
            line += 1
            con.execute(
                "INSERT INTO obs.price_observations VALUES (?, 'exchange_quote', true, 'domestic', "
                "'observed_public', ?, ?, ?, ?, ?, 'so‘m', 'unknown', ?, 'wq_file', ?)",
                [DATASET, week, key, product, spec, Decimal(quote), f"{key}:{week}", line],
            )
    return con


SUGAR = "Shakar (TS-2 toifali)"


def _sugar(key: str) -> tuple[str, str, list[tuple[str, date, str]]]:
    return (
        key,
        "sugar",
        [(SUGAR, START, "1000000"), (SUGAR, W - timedelta(days=7), "1010000"), (SUGAR, W, "1020000")],
    )


def test_the_id_scheme_is_pinned() -> None:
    # A change here renames every published number: it must never happen silently.
    assert numbers.weekly_id(SUGAR) == "uzex.wq4w.149875d374"
    assert numbers.spec_identity("Bug‘doy uni 2  nav ") == numbers.spec_identity("Bug‘doy uni2 nav")
    assert numbers.spec_identity("Un 1 nav") != numbers.spec_identity("Un 1 nаv")  # look-alike letters differ
    assert numbers.spec_identity("Un 1 nav") != numbers.spec_identity("UN 1 NAV")


def test_ids_do_not_depend_on_the_product_key() -> None:
    before = numbers.weekly_changes(_con([_sugar("sugar~3d8a3875")]))
    after = numbers.weekly_changes(_con([_sugar("sugar~ee79ebe7")]))  # D1 re-hashed every key
    assert [n.number_id for n in before] == [n.number_id for n in after] == [numbers.weekly_id(SUGAR)]
    assert before[0].value == after[0].value == Decimal(2)
    assert "sugar" not in before[0].number_id and "~" not in before[0].number_id


def test_spellings_merged_into_one_series_share_its_number() -> None:
    latin, cyrillic = "Un 1 nav", "Un 1 nаv"
    con = _con([("flour~merged", "flour", [(latin, START, "100"), ("Un  1 nav", W - timedelta(days=7), "101"),
                                           (cyrillic, W, "110")])])  # fmt: skip
    [n] = numbers.weekly_changes(con)
    first, other = sorted([numbers.spec_identity(latin), numbers.spec_identity(cyrillic)])
    assert (n.number_id, n.aliases, n.spec) == (numbers.weekly_id(first), (numbers.weekly_id(other),), first)
    assert n.history == 3
    for any_id in (numbers.weekly_id(latin), numbers.weekly_id("Un  1 nav"), numbers.weekly_id(cyrillic)):
        found = numbers.find(con, any_id)
        assert found is not None and found.number_id == n.number_id


def test_two_series_with_one_spec_text_are_left_out(caplog: pytest.LogCaptureFixture) -> None:
    con = _con(
        [_sugar("sugar~a"), _sugar("sugar~b"), ("flour~c", "flour", [("Un", START, "100"), ("Un", W, "99")])]
    )
    assert [n.label for n in numbers.weekly_changes(con)] == ["Un"]
    assert "share the spec id" in caplog.text


@pytest.mark.parametrize("legacy", sorted(numbers.LEGACY_WEEKLY_IDS))
def test_published_old_ids_resolve_to_their_spec(legacy: str) -> None:
    text = numbers.LEGACY_WEEKLY_IDS[legacy]
    con = _con([("x~new", legacy.split(".")[-1].split("~")[0], [(text, START, "100"), (text, W, "105")])])
    assert numbers.known(legacy)
    found = numbers.find(con, legacy)
    assert found is not None and found.number_id == numbers.weekly_id(text) and found.label == text


def test_the_cyrillic_letter_of_the_published_flour_spec_is_kept() -> None:
    assert "nаv" in numbers.LEGACY_WEEKLY_IDS["uzex.wq4w.flour~15238d2e"]  # as uzex.uz printed it
    assert numbers.weekly_id(numbers.LEGACY_WEEKLY_IDS["uzex.wq4w.flour~15238d2e"]) == "uzex.wq4w.7a5505dead"


def _flour(
    key: str, spec: str, quotes: list[tuple[date, str]]
) -> tuple[str, str, list[tuple[str, date, str]]]:
    return (key, "flour", [(spec, week, quote) for week, quote in quotes])


def _shown(series: list[tuple[str, str, list[tuple[str, date, str]]]]) -> tuple[str, list[str]]:
    [(chosen, peers)] = service._quotes_by_product(numbers.weekly_changes(_con(series)), {"flour": (1, "Un")})
    return chosen.label, sorted(p.label for p in peers)


def test_the_shown_spec_has_the_most_quotes_in_the_window() -> None:
    mid = W - timedelta(days=7)
    label, peers = _shown([
        _flour("flour~ff", "Un (oliy nav)", [(START, "100"), (W, "180")]),  # the biggest move does not decide
        _flour("flour~00", "Un (1 nav)", [(START, "100"), (mid, "100"), (W, "101")]),
    ])  # fmt: skip
    assert label == "Un (1 nav)" and peers == ["Un (1 nav)", "Un (oliy nav)"]


def test_ties_go_to_the_longer_history_then_to_the_spec_text_never_to_the_key() -> None:
    older = START - timedelta(days=14)
    longer = [
        _flour("flour~00", "Un (2 nav)", [(START, "100"), (W, "101")]),
        _flour("flour~ff", "Un (oliy nav)", [(older, "90"), (START, "100"), (W, "102")]),
    ]
    assert _shown(longer)[0] == "Un (oliy nav)"
    for keys in (("flour~00", "flour~ff"), ("flour~ff", "flour~00")):  # a re-keying swaps the key order
        same = [
            _flour(keys[0], "Un (oliy nav)", [(START, "100"), (W, "101")]),
            _flour(keys[1], "Un (2 nav)", [(START, "100"), (W, "102")]),
        ]
        assert _shown(same)[0] == "Un (2 nav)"  # "Un(2nav)" < "Un(oliynav)" in code-point order


def test_peer_facts_give_one_of_n_with_the_range_and_median() -> None:
    def n(value: str) -> numbers.Number:
        return numbers.Number(
            number_id=f"uzex.wq4w.{value}", kind="change", title_uz="t", method_id="m", formula="f",
            dataset_id=DATASET, source_id="uzex_weekly_quotes", data_class=numbers.Provenance.observed_public,
            value=Decimal(value), precision=2, unit="%", as_of=W, window_start=START, window_end=W, rows=[],
        )  # fmt: skip

    assert service._peer_facts([n("-1")]) == []
    facts = {f.name: f.value for f in service._peer_facts([n("5"), n("-1.005"), n("2"), n("3")])}
    assert facts["spec_count"] == 4
    assert (facts["spec_change_min"], facts["spec_change_median"], facts["spec_change_max"]) == (
        "-1.01",
        "2.50",
        "5.00",
    )
    assert (facts["spec_change_min_shown"], facts["spec_change_median_shown"], facts["spec_change_max_shown"]) == (
        "−1,01%", "+2,50%", "+5,00%",
    )  # fmt: skip
    assert "O‘zgarish kattaligi tanlovga ta’sir qilmaydi" in facts["spec_rule"]
    odd = {f.name: f.value for f in service._peer_facts([n("5"), n("-1"), n("2")])}
    assert odd["spec_change_median"] == "2.00"
