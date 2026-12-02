"""Price observation CSV v1: validation with line numbers, and the same engine on the uploaded rows with line lineage,
so a reviewer can recompute an episode from the file itself."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from decimal import Decimal

import pytest
from surveillance_helpers import NO_RATES, rates

from xray.core.errors import UnprocessableData
from xray.core.schemas import Provenance
from xray.modules.surveillance import upload
from xray.modules.surveillance.rules import default_rules
from xray.modules.surveillance.upload import CSV_COLUMNS, parse_csv, verify_upload

HEADER = ",".join(CSV_COLUMNS)
MON = date(2024, 3, 4)


def weekdays(n: int) -> list[date]:
    out, d = [], MON
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


ALFA = ["100", "100", "100", "101", "102", "103", "103", "103", "103", "103", "103", "103"]


def sample_csv() -> tuple[bytes, dict[int, list[str]]]:
    """Three sugar sellers, 12 trading days, range_min. Alfa rises 100 -> 103 over days 4-6 (lines 10, 13, 16)."""
    lines = [HEADER]
    rows: dict[int, list[str]] = {}
    n = 0
    for i, d in enumerate(weekdays(12)):
        for entity, price in (("Alfa Shakar", ALFA[i]), ("Beta Shakar", "100"), ("Gamma Shakar", "100")):
            n += 1
            row = [
                d.isoformat(),
                entity,
                "",
                "Shakar",
                "TS-2 50 kg",
                "t",
                "range_min",
                price,
                "",
                "",
                f"src-{n}",
            ]
            rows[n] = row
            lines.append(",".join(row))
    return ("\n".join(lines) + "\n").encode(), rows


def test_episode_recomputed_from_the_uploaded_lines() -> None:
    raw, rows = sample_csv()
    out = verify_upload(raw, Provenance.observed_public, default_rules(), rates(13.5))
    assert (out.rows_read, out.rows_accepted, out.rejected, out.series) == (36, 36, [], 3)
    assert len(out.file_sha256) == 64 and out.data_class == "observed_public"
    [ep] = out.episodes
    assert ep.entity_label == "Alfa Shakar"  # observed sources show the published name
    assert (ep.start_date, ep.end_date, ep.increases, ep.status) == (
        weekdays(12)[3],
        weekdays(12)[5],
        3,
        "closed",
    )
    assert ep.observation_ids == ["line:7", "line:10", "line:13", "line:16"]
    # the card, recomputed by hand from the CSV lines it names
    first, last = (rows[int(i.split(":")[1])] for i in (ep.observation_ids[0], ep.observation_ids[-1]))
    by_hand = float((Decimal(last[7]) / Decimal(first[7]) - 1) * 100)
    assert ep.cumulative_pct == pytest.approx(by_hand) == pytest.approx(3.0)
    assert ep.before_price == Decimal(first[7]) and ep.end_price == Decimal(last[7])
    kinds = sorted(s.kind for s in out.signals)
    assert kinds == ["abnormal_market_deviation", "persistent_price_increase"]
    persistent = next(s for s in out.signals if s.kind == "persistent_price_increase")
    assert persistent.evidence_observation_ids == ep.observation_ids
    deviation = next(s for s in out.signals if s.kind == "abnormal_market_deviation")
    assert deviation.baseline["benchmark_series"] == 2 and deviation.observed[
        "deviation_pp"
    ] == pytest.approx(3.0)
    assert {r.rule_id for r in out.rules} >= {"sharp_price_swing", "persistent_price_increase"}


def test_synthetic_upload_shows_codes_not_names() -> None:
    raw, _ = sample_csv()
    out = verify_upload(raw, Provenance.synthetic_evaluation, default_rules(), rates(13.5))
    assert out.episodes[0].entity_label.startswith("S-") and len(out.episodes[0].entity_label) == 8
    assert all("Shakar" not in (s.entity_label or "") for s in out.signals)
    assert {s.data_class for s in out.signals} == {"synthetic_evaluation"}


def test_upload_never_evaluates_the_716_rule() -> None:
    """Review H1: an upload cannot establish Registry B membership (716-son qaror, 1-ilova), so the sharp-swing rule
    is not evaluated, with a rate (no Nizom citation for, say, cement) or without one (no INSUFFICIENT_DATA)."""
    long = [HEADER] + [
        f"{(MON + timedelta(days=i)).isoformat()},Alfa,,Sement M400,,t,range_max,{100 + (i >= 31) * 20},,,"
        for i in range(40)
    ]
    for rate_table in (rates(13.5), NO_RATES):
        out = verify_upload(
            ("\n".join(long)).encode(), Provenance.observed_public, default_rules(), rate_table
        )
        assert not [s for s in out.signals if s.rule_version == "sharp_price_swing v1"]


def test_rows_are_rejected_with_line_and_column() -> None:
    body = [
        HEADER,
        "2024-03-04,A,,Shakar,,t,range_min,100,,,",  # 1 ok
        "04.03.2024,A,,Shakar,,t,range_min,100,,,",  # 2 date format
        "2024-02-30,A,,Shakar,,t,range_min,100,,,",  # 3 no such date
        "2024-03-05,,,Shakar,,t,range_min,100,,,",  # 4 empty entity
        "2024-03-05,A,,Shakar,,t,average,100,,,",  # 5 unknown price type
        "2024-03-05,A,,Shakar,,t,range_min,-5,,,",  # 6 negative price
        "2024-03-05,A,,Shakar,,t,range_min,abc,,,",  # 7 not a number
        "2024-03-05,A,,Shakar,,t,range_min,1.23456,,,",  # 8 too many decimals
        "2024-03-05,A,,Shakar,,t,range_min,100,-1,,",  # 9 negative quantity
        "2024-03-05,A,,Shakar,,t,range_min,100,,",  # 10 wrong column count
        "",  # blank: skipped but counted as a line
        "2024-03-04,A,,Shakar,,t,range_min,100,,,",  # 12 duplicate of line 1
        "2024-03-05,A,,Shakar,,t,range_min,101.5,,,",  # 13 ok
    ]
    rows, rejected, read = parse_csv("\n".join(body).encode())
    assert read == 12 and [r.line for r in rows] == [1, 13]
    got = [(r.line, r.column) for r in rejected]
    assert got == [
        (2, "date"),
        (3, "date"),
        (4, "entity"),
        (5, "price_type"),
        (6, "price"),
        (7, "price"),
        (8, "price"),
        (9, "quantity"),
        (10, None),
        (12, None),
    ]
    assert "1-qator" in rejected[-1].reason and all(r.reason for r in rejected)


def test_header_order_is_free_but_columns_are_exact() -> None:
    reordered = list(reversed(CSV_COLUMNS))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(reordered)
    values = dict(
        zip(
            CSV_COLUMNS,
            ["2024-03-04", "A", "", "Shakar", "", "t", "range_min", "100", "", "", ""],
            strict=True,
        )
    )
    w.writerow([values[c] for c in reordered])
    rows, rejected, _ = parse_csv(("﻿" + buf.getvalue()).encode())  # with a UTF-8 BOM
    assert len(rows) == 1 and rejected == []
    for bad in (HEADER.replace("price_type", "type"), HEADER + ",extra", HEADER + ",price"):
        with pytest.raises(UnprocessableData) as err:
            parse_csv((bad + "\n").encode())
        assert err.value.code == "csv_header"


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        (b"", "csv_empty"),
        (b"\xff\xfe\x00d", "csv_not_text"),
        ("sana".encode("cp1251") + b"\xe9", "csv_encoding"),
    ],
)
def test_file_level_errors(raw: bytes, code: str) -> None:
    with pytest.raises(UnprocessableData) as err:
        parse_csv(raw)
    assert err.value.code == code


def test_empty_upload_returns_rejections_only() -> None:
    out = verify_upload(
        (HEADER + "\nbad,,,,,,,,,,\n").encode(), Provenance.observed_public, default_rules(), NO_RATES
    )
    assert (out.rows_read, out.rows_accepted, out.series, out.episodes, out.signals) == (1, 0, 0, [], [])
    assert out.rejected[0].line == 1


def test_a_gap_in_an_upload_is_missing_not_consecutive() -> None:
    """Review H2: one seller, five daily rows, then one row seven weeks later. Without an official schedule the
    weekdays in between are missing trading days, so the +5.77 % jump is not a change between consecutive days."""
    days = weekdays(5)
    late = days[-1] + timedelta(weeks=7)
    prices = ["100", "101", "102", "103", "104", "110"]
    body = [HEADER] + [
        f"{d.isoformat()},Alfa,,Shakar,,t,range_min,{p},,,"
        for d, p in zip([*days, late], prices, strict=True)
    ]
    out = verify_upload("\n".join(body).encode(), Provenance.observed_public, default_rules(), NO_RATES)
    assert not [s for s in out.signals if s.kind == "sudden_price_increase"]
    first = next(e for e in out.episodes if e.start_date == days[1])
    assert (first.start_date, first.end_date, first.increases, first.missing_trading_days) == (
        days[1],
        days[4],
        4,
        0,
    )
    assert first.status == "closed"  # the 34 missing weekdays end it
    across = [e for e in out.episodes if e.end_date == late]
    assert [e.missing_trading_days for e in across] == [34]  # disclosed, never 0


@pytest.mark.parametrize(
    ("steps", "red"), [(["100.5", "101", "101.5"], False), (["101", "102", "103"], True)]
)
def test_red_cells_only_where_the_persistent_signal_holds(steps: list[str], red: bool) -> None:
    """Review M2: three increases make an episode; the red consecutive_increase mark (and the persistent signal) also
    need R >= 2 %. +1.5 % stays a neutral episode, +3 % is red and signalled."""
    from xray.contracts.surveillance import MatrixRequest
    from xray.modules.surveillance import service
    from xray.modules.surveillance.upload import UPLOAD_DATASET, load_into_duckdb

    days = weekdays(6)
    prices = ["100", "100", *steps, steps[-1]]
    body = [HEADER] + [
        f"{d.isoformat()},Alfa,,Shakar,,t,range_min,{p},,," for d, p in zip(days, prices, strict=True)
    ]
    raw = "\n".join(body).encode()
    out = verify_upload(raw, Provenance.observed_public, default_rules(), NO_RATES)
    assert [e.increases for e in out.episodes] == [3]
    assert bool([s for s in out.signals if s.kind == "persistent_price_increase"]) is red
    rows, _, _ = parse_csv(raw)
    con = load_into_duckdb(rows, Provenance.observed_public)
    try:
        service.clear_cache()
        req = MatrixRequest(dataset_id=UPLOAD_DATASET, date_from=days[0], date_to=days[-1], min_move_pct=0.01)
        resp = service.matrix(con, f"upload-m2-{red}", req, default_rules(), NO_RATES)
    finally:
        con.close()
        service.clear_cache()
    cells = resp.rows[0].cells
    assert [("episode" in c.flags) for c in cells] == [False, False, True, True, True, False]
    assert any("consecutive_increase" in c.flags for c in cells) is red


def _csv(rows: list[list[str]]) -> bytes:
    return ("\n".join([HEADER, *(",".join(r) for r in rows)]) + "\n").encode()


def test_regions_are_separate_series_never_a_median() -> None:
    """Review M3: one chain's milk in two regions gives two series at the prices charged, not a median of both."""
    rows = []
    for i, d in enumerate(weekdays(6)):
        for region, price in (("Toshkent", 10000 + 100 * i), ("Samarqand", 14000)):
            rows.append(
                [
                    d.isoformat(),
                    "Sut Savdo",
                    "",
                    "Sut",
                    "2.5 %",
                    "l",
                    "retail_shelf",
                    str(price),
                    "",
                    region,
                    "",
                ]
            )
    result = verify_upload(_csv(rows), Provenance.observed_public, default_rules(), NO_RATES)
    assert result.rows_accepted == 12 and result.series == 2
    [episode] = result.episodes  # only Toshkent rises
    assert episode.series_key.endswith("|Toshkent|-") and episode.before_price == Decimal("10000.0000")


def test_synthetic_upload_never_echoes_a_seller_name() -> None:
    """Review L1: ids, series keys and evidence of a synthetic or simulated upload carry codes only."""
    raw, _ = sample_csv()
    for data_class in (Provenance.synthetic_evaluation, Provenance.simulation_output):
        result = verify_upload(raw, data_class, default_rules(), NO_RATES)
        assert result.episodes and result.signals
        dumped = result.model_dump_json()
        assert not any(name in dumped for name in ("Alfa", "Beta", "Gamma"))  # the sellers' names
        assert all(e.entity_id.startswith(("S-", "V-")) for e in result.episodes)
        assert "e’lon qilgan" in result.data_class_label
    observed = verify_upload(raw, Provenance.observed_public, default_rules(), NO_RATES)
    assert {e.entity_id for e in observed.episodes} == {"Alfa Shakar"}  # a published name stays as published


def test_upload_lists_are_capped_with_totals(monkeypatch: pytest.MonkeyPatch) -> None:
    """Review M6: the response carries at most the shown number of items and states every total."""
    raw, _ = sample_csv()
    full = verify_upload(raw, Provenance.observed_public, default_rules(), NO_RATES)
    assert full.episodes_total == len(full.episodes) == 1 and full.signals_total == len(full.signals) >= 2
    assert not any("jami" in x for x in full.limitations)
    monkeypatch.setattr(upload, "MAX_EPISODES_SHOWN", 0)
    monkeypatch.setattr(upload, "MAX_SIGNALS_SHOWN", 1)
    capped = verify_upload(raw, Provenance.observed_public, default_rules(), NO_RATES)
    assert capped.episodes == [] and capped.episodes_total == 1
    assert len(capped.signals) == 1 and capped.signals_total == full.signals_total
    assert capped.signals[0].signal_key == full.signals[0].signal_key  # the ranked head is kept
    assert sum("jami" in x for x in capped.limitations) == 2
    assert any("e’lon qilgan" in x for x in capped.limitations)  # the declared class is a caveat


def test_upload_series_are_capped_before_computing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Review M6 residual: the work grows with the series, so a file with more than MAX_SERIES is refused."""
    raw, _ = sample_csv()  # three sellers, one series each
    monkeypatch.setattr(upload, "MAX_SERIES", 3)
    assert verify_upload(raw, Provenance.observed_public, default_rules(), NO_RATES).series == 3
    monkeypatch.setattr(upload, "MAX_SERIES", 2)
    with pytest.raises(UnprocessableData) as exc:
        verify_upload(raw, Provenance.observed_public, default_rules(), NO_RATES)
    assert exc.value.code == "upload_too_many_series" and exc.value.extra == {"max_series": 2, "series": 3}
