"""Price observation upload (CSV v1 or its xlsx form): the shared parser's validation with file lines (the header is
line 1), the build's keys and codes, and the same engine on the uploaded rows with line lineage, so a reviewer can
recompute an episode from the file itself."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from surveillance_helpers import NO_RATES, rates

from xray.contracts.surveillance import UploadVerification
from xray.core.errors import UnprocessableData
from xray.core.schemas import Provenance
from xray.modules.sources import regions
from xray.modules.sources.adapters.price_csv import PRICE_CSV_EVENTS
from xray.modules.sources.catalog import PRICE_CSV_V1
from xray.modules.surveillance import template, upload
from xray.modules.surveillance.engine import RateTable
from xray.modules.surveillance.rules import RuleSet, default_rules
from xray.modules.surveillance.upload import parse_upload

HEADER = ",".join(PRICE_CSV_V1)
MON = date(2024, 3, 4)
RECEIVED = date(2026, 12, 2)
# Registry B membership as regulatory.monitored_products returns it (test data: sugar only)
SUGAR_IN_B = [
    ("essential_goods", "entry-1", "1", "Shakar", "sugar", "verified_from_source", "docv-1", None, None)
]


def verify(
    raw: bytes,
    data_class: Provenance,
    rule_set: RuleSet | None = None,
    rate_table: RateTable = NO_RATES,
    monitored: list[tuple[Any, ...]] | None = None,
) -> UploadVerification:
    return upload.verify_upload(
        raw,
        data_class,
        rule_set or default_rules(),
        rate_table,
        received_on=RECEIVED,
        monitored=monitored or [],
    )


def weekdays(n: int) -> list[date]:
    out, d = [], MON
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


ALFA = ["100", "100", "100", "101", "102", "103", "103", "103", "103", "103", "103", "103"]


def sample_csv() -> tuple[bytes, dict[int, list[str]]]:
    """Three sugar sellers, 12 trading days, range_min; rows keyed by file line (header = 1). Alfa rises 100 -> 103
    over days 4-6 (lines 11, 14, 17)."""
    lines = [HEADER]
    rows: dict[int, list[str]] = {}
    for i, d in enumerate(weekdays(12)):
        for entity, price in (("Alfa Shakar", ALFA[i]), ("Beta Shakar", "100"), ("Gamma Shakar", "100")):
            row = [d.isoformat(), entity, "", "sugar", "TS-2 50 kg", "t", "range_min", price, "", "", ""]
            lines.append(",".join(row))
            rows[len(lines)] = row
    return ("\n".join(lines) + "\n").encode(), rows


def test_episode_recomputed_from_the_uploaded_lines() -> None:
    raw, rows = sample_csv()
    out = verify(raw, Provenance.observed_public, rate_table=rates(13.5))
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
    assert ep.observation_ids == ["line:8", "line:11", "line:14", "line:17"]
    # the card, recomputed by hand from the file lines it names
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
    out = verify(raw, Provenance.synthetic_evaluation, rate_table=rates(13.5))
    label = out.episodes[0].entity_label
    assert label.startswith("E-") and len(label) == 10  # the shared parser's code (entity_code)
    assert all("Shakar" not in (s.entity_label or "") for s in out.signals)
    assert {s.data_class for s in out.signals} == {"synthetic_evaluation"}


def _swing_csv(product: str) -> bytes:
    """40 calendar days of one seller, +20 % from day 31: a sharp swing wherever the 716 rule applies."""
    return "\n".join(
        [HEADER]
        + [
            f"{(MON + timedelta(days=i)).isoformat()},Alfa,,{product},,t,range_max,{100 + (i >= 31) * 20},,,"
            for i in range(40)
        ]
    ).encode()


def _swing(out: UploadVerification) -> list[Any]:
    return [s for s in out.signals if "sharp_price_swing" in (s.rule_version or "")]


def test_the_716_rule_applies_to_the_registry_b_basket_only() -> None:
    """Registry B membership comes from the confirmed registry (regulatory.monitored_products). A product outside the
    basket is a limitation ("716 savati tashqarisida"), never a rejection, and the rule is not evaluated for it; for
    synthetic data the real CBU rate is never applied."""
    cement = verify(
        _swing_csv("cement"), Provenance.observed_public, rate_table=rates(13.5), monitored=SUGAR_IN_B
    )
    assert cement.rows_accepted == 40 and not _swing(cement)
    [outside] = [x for x in cement.limitations if x.startswith("716 savati tashqarisida")]
    assert "Portlandsement" in outside and not [x for x in cement.limitations if "(716) faqat" in x]
    sugar = verify(
        _swing_csv("sugar"), Provenance.observed_public, rate_table=rates(13.5), monitored=SUGAR_IN_B
    )
    assert _swing(sugar) and not [x for x in sugar.limitations if "savati tashqarisida" in x]
    no_rate = verify(_swing_csv("sugar"), Provenance.observed_public, monitored=SUGAR_IN_B)
    assert [s.kind for s in no_rate.signals if "716" in s.title] == [
        "insufficient_data"
    ]  # never a guessed rate
    synthetic = verify(
        _swing_csv("sugar"), Provenance.synthetic_evaluation, rate_table=rates(13.5), monitored=SUGAR_IN_B
    )
    assert not _swing(synthetic) and not [x for x in synthetic.limitations if "savati tashqarisida" in x]
    assert [x for x in synthetic.limitations if "kuzatilgan emas" in x]


def test_rows_are_rejected_with_file_line_and_column() -> None:
    body = [
        HEADER,  # 1
        "2024-03-04,A,,sugar,,t,range_min,100,,,",  # 2 ok
        "04.03.2024,A,,sugar,,t,range_min,100,,,",  # 3 date format
        "2024-02-30,A,,sugar,,t,range_min,100,,,",  # 4 no such date
        "2024-03-05,,,sugar,,t,range_min,100,,,",  # 5 empty entity
        "2024-03-05,A,,sugar,,t,average,100,,,",  # 6 unknown price type
        "2024-03-05,A,,sugar,,t,range_min,-5,,,",  # 7 negative price
        "2024-03-05,A,,sugar,,t,range_min,abc,,,",  # 8 not a number
        "2024-03-05,A,,sugar,,t,range_min,1.23456,,,",  # 9 too many decimals
        "2024-03-05,A,,sugar,,t,range_min,100,-1,,",  # 10 negative quantity
        "2024-03-05,A,,sugar,,t,range_min,100,,",  # 11 wrong column count
        "",  # 12 blank: skipped, still a line
        "2024-03-04,A,,sugar,,t,range_min,100,,,",  # 13 duplicate of line 2
        "2024-03-05,A,,sugar,,t,range_min,101.5,,,",  # 14 ok
        "2024-03-06,A,,Shakar,,t,range_min,100,,,",  # 15 not a catalogue product
        "2099-01-01,A,,sugar,,t,range_min,100,,,",  # 16 after the day the file was received
    ]
    up = parse_upload("\n".join(body).encode(), Provenance.observed_public, RECEIVED)
    assert up.rows_read == 14 and [r.line for r, _ in up.records] == [2, 14]
    got = [(r.line, r.column) for r in up.rejected]
    assert got == [
        (3, "date"),
        (4, "date"),
        (5, "entity"),
        (6, "price_type"),
        (7, "price"),
        (8, "price"),
        (9, "price"),
        (10, "quantity"),
        (11, None),
        (13, None),
        (15, "product"),
        (16, "date"),
    ]
    assert "2-qatorda" in up.rejected[9].reason and all(r.reason for r in up.rejected)


def test_the_header_is_exactly_csv_v1() -> None:
    row = ["2024-03-04", "A", "", "sugar", "", "t", "range_min", "100", "", "", ""]
    up = parse_upload(
        ("﻿" + HEADER + "\n" + ",".join(row) + "\n").encode(), Provenance.observed_public, RECEIVED
    )
    assert len(up.records) == 1 and up.rejected == []  # a UTF-8 BOM is accepted
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(list(reversed(PRICE_CSV_V1)))
    w.writerow(list(reversed(row)))
    for bad in (buf.getvalue(), HEADER.replace("price_type", "type") + "\n", HEADER + ",extra\n"):
        with pytest.raises(UnprocessableData) as err:
            parse_upload(bad.encode(), Provenance.observed_public, RECEIVED)
        assert err.value.code == "csv_header" and "omil_turi" in err.value.detail  # names v1 and v1.1


def test_conflicting_prices_are_counted_and_point_at_the_price() -> None:
    """ "Zid narx": one key with different prices rejects every such row, the first included, and counts them."""
    raw = _csv(
        [
            ["2024-03-04", "A", "", "sugar", "", "t", "range_min", "100", "", "", ""],  # 2
            [
                "2024-03-04",
                "A",
                "",
                "sugar",
                "",
                "t",
                "range_min",
                "105",
                "",
                "",
                "",
            ],  # 3: same key, other price
            ["2024-03-05", "A", "", "sugar", "", "t", "range_min", "100", "", "", ""],  # 4: kept
        ]
    )
    out = verify(raw, Provenance.observed_public)
    assert out.conflicts_total == 2 and out.rows_accepted == 1 and out.rejected_total == 2
    assert [(r.line, r.column) for r in out.rejected] == [(2, "price"), (3, "price")]
    assert all(r.reason.startswith("Zid narx") for r in out.rejected)
    same = _csv([["2024-03-04", "A", "", "sugar", "", "t", "range_min", "100", "", "", ""]] * 2)
    duplicate = verify(
        same, Provenance.observed_public
    )  # the same price again is a duplicate, not a conflict
    assert duplicate.conflicts_total == 0 and duplicate.rejected_total == 1


def test_a_v11_event_without_its_source_is_dropped_and_said() -> None:
    header = ",".join(PRICE_CSV_V1 + PRICE_CSV_EVENTS)
    rows = [
        "2024-03-04,A,,sugar,,t,range_min,100,,,,aksiya,,",  # a type alone: the event is dropped, the price kept
        "2024-03-05,A,,sugar,,t,range_min,100,,,,aksiya,Chegirma 10 foiz,buyruq-7",  # a stated event: kept
    ]
    out = verify((header + "\n" + "\n".join(rows) + "\n").encode(), Provenance.observed_public)
    assert out.rows_accepted == 2 and out.rejected == []
    assert [x for x in out.limitations if "omil olib tashlandi" in x] == [
        "1 ta qatordagi omil olib tashlandi: omil izohi va manbasi birga berilmagan. Bu qatorlarning narxlari saqlandi."
    ]
    plain = verify(
        _csv([["2024-03-04", "A", "", "sugar", "", "t", "range_min", "100", "", "", ""]]),
        Provenance.observed_public,
    )
    assert not any("omil olib tashlandi" in x for x in plain.limitations)


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        (b"", "csv_empty"),
        (b"\xff\xfe\x00d", "csv_not_text"),
        ("sana,narx".encode("cp1251") + b"\xe9", "csv_encoding"),
        (b"just one column\n", "upload_type"),
        (b"PK\x03\x04 not really a workbook", "upload_type"),
    ],
)
def test_file_level_errors(raw: bytes, code: str) -> None:
    with pytest.raises(UnprocessableData) as err:
        parse_upload(raw, Provenance.observed_public, RECEIVED)
    assert err.value.code == code


def test_an_xlsx_upload_is_its_first_worksheet() -> None:
    import openpyxl

    raw, _ = sample_csv()
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    for record in csv.reader(io.StringIO(raw.decode())):
        ws.append(record)
    buf = io.BytesIO()
    wb.save(buf)
    from_csv = verify(raw, Provenance.observed_public)
    from_xlsx = verify(buf.getvalue(), Provenance.observed_public)
    assert from_xlsx.file_sha256 != from_csv.file_sha256  # the dataset is keyed by the uploaded file's bytes
    assert (from_xlsx.rows_accepted, from_xlsx.series, from_xlsx.rejected) == (36, 3, [])
    assert [(e.start_date, e.end_date, e.observation_ids) for e in from_xlsx.episodes] == [
        (e.start_date, e.end_date, e.observation_ids) for e in from_csv.episodes
    ]


def test_empty_upload_returns_rejections_only() -> None:
    out = verify((HEADER + "\nbad,,,,,,,,,,\n").encode(), Provenance.observed_public)
    assert (out.rows_read, out.rows_accepted, out.series, out.episodes, out.signals) == (1, 0, 0, [], [])
    assert out.rejected[0].line == 2


def test_a_gap_in_an_upload_is_missing_not_consecutive() -> None:
    """Review H2: one seller, five daily rows, then one row seven weeks later. Without an official schedule the
    weekdays in between are missing trading days, so the +5.77 % jump is not a change between consecutive days."""
    days = weekdays(5)
    late = days[-1] + timedelta(weeks=7)
    prices = ["100", "101", "102", "103", "104", "110"]
    body = [HEADER] + [
        f"{d.isoformat()},Alfa,,sugar,,t,range_min,{p},,," for d, p in zip([*days, late], prices, strict=True)
    ]
    out = verify("\n".join(body).encode(), Provenance.observed_public)
    assert not [s for s in out.signals if s.kind == "sudden_price_increase"]
    first = next(e for e in out.episodes if e.start_date == days[1])
    assert (first.start_date, first.end_date, first.increases, first.missing_trading_days) == (
        days[1],
        days[4],
        4,
        0,
    )
    assert first.status == "closed"  # the 34 missing weekdays end it
    # review B-1: the jump across 34 missing weekdays is in no episode, so no R spans them
    assert not [e for e in out.episodes if e.end_date == late]


def test_signals_on_a_series_with_too_little_data_rank_at_most_low() -> None:
    """Review B-1: insufficient_data v2 caps the tier of every signal on a failing series and says why; the same
    rises on a series with enough days keep their tier."""

    def rows(n: int) -> bytes:
        days = weekdays(n)
        prices = [100 + 3 * i for i in range(n)]
        lines = [
            f"{d.isoformat()},Alfa,,sugar,,t,range_min,{p},,,r{i}"
            for i, (d, p) in enumerate(zip(days, prices, strict=True))
        ]
        return ("\n".join([HEADER, *lines]) + "\n").encode()

    short = [
        s
        for s in verify(rows(6), Provenance.observed_public).signals
        if s.kind == "persistent_price_increase"
    ]
    assert short and all(s.priority_tier == "low" for s in short)
    assert all(s.data_quality["series_status"] == "insufficient_data" for s in short)
    assert all(s.data_quality["tier_before_cap"] == "medium" for s in short)
    assert all(s.data_quality["series_observed_days"] == 6 for s in short)
    enough = [
        s
        for s in verify(rows(12), Provenance.observed_public).signals
        if s.kind == "persistent_price_increase"
    ]
    assert enough and all(
        s.priority_tier == "medium" and "series_status" not in s.data_quality for s in enough
    )
    # the persistent signal says the largest single gap, so a reviewer can check it never exceeds the rule's maximum
    assert all(s.data_quality["largest_gap_in_episode"] == 0 for s in enough)


@pytest.mark.parametrize(
    ("steps", "red"), [(["100.5", "101", "101.5"], False), (["101", "102", "103"], True)]
)
def test_red_cells_only_where_the_persistent_signal_holds(steps: list[str], red: bool) -> None:
    """Review M2: three increases make an episode; the red consecutive_increase mark (and the persistent signal) also
    need R >= 2 %. +1.5 % stays a neutral episode, +3 % is red and signalled."""
    from xray.contracts.surveillance import MatrixRequest
    from xray.modules.surveillance import service

    days = weekdays(6)
    prices = ["100", "100", *steps, steps[-1]]
    body = [HEADER] + [
        f"{d.isoformat()},Alfa,,sugar,,t,range_min,{p},,," for d, p in zip(days, prices, strict=True)
    ]
    raw = "\n".join(body).encode()
    out = verify(raw, Provenance.observed_public)
    assert [e.increases for e in out.episodes] == [3]
    persistent = [s for s in out.signals if s.kind == "persistent_price_increase"]
    assert bool(persistent) is red
    if red:  # R = 100 × (103 / 100 − 1) in Uzbek number style; the mode by its Uzbek name
        assert persistent[0].title.startswith("Barqaror narx o‘sishi: 3 marta, jami 3,00% — ")
        assert "(rejim qat’iy)" in persistent[0].method
    up = parse_upload(raw, Provenance.observed_public, RECEIVED)
    con = upload.load_into_duckdb(up)
    try:
        service.clear_cache()
        req = MatrixRequest(
            dataset_id=up.dataset.dataset_id, date_from=days[0], date_to=days[-1], min_move_pct=0.01
        )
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
        for region, price in (("Toshkent shahri", 10000 + 100 * i), ("Samarqand", 14000)):
            rows.append(
                [d.isoformat(), "Sut Savdo", "", "milk_packaged", "2.5 %", "l", "retail_shelf", str(price), "",
                 region, ""]
            )  # fmt: skip
    result = verify(_csv(rows), Provenance.observed_public)
    assert result.rows_accepted == 12 and result.series == 2
    [episode] = result.episodes  # only Toshkent rises
    assert f"|{regions.resolve('Toshkent shahri')}|" in episode.series_key
    assert episode.before_price == Decimal("10000.0000")


def test_synthetic_upload_never_echoes_a_seller_name() -> None:
    """Review L1: ids, series keys and evidence of a synthetic or simulated upload carry codes only."""
    raw, _ = sample_csv()
    for data_class in (Provenance.synthetic_evaluation, Provenance.simulation_output):
        body = raw.replace(b"range_min", b"simulated") if data_class == Provenance.simulation_output else raw
        result = verify(body, data_class)
        assert result.episodes and result.signals, data_class
        dumped = result.model_dump_json()
        assert not any(name in dumped for name in ("Alfa", "Beta", "Gamma"))  # the sellers' names
        assert all(e.entity_id.startswith("E-") for e in result.episodes)
        assert "e’lon qilgan" in result.data_class_label
    observed = verify(raw, Provenance.observed_public)
    assert {e.entity_id for e in observed.episodes} == {"Alfa Shakar"}  # a published name stays as published


def test_upload_lists_are_capped_with_totals(monkeypatch: pytest.MonkeyPatch) -> None:
    """Review M6: the response carries at most the shown number of items and states every total."""
    raw, _ = sample_csv()
    full = verify(raw, Provenance.observed_public)
    assert full.episodes_total == len(full.episodes) == 1 and full.signals_total == len(full.signals) >= 2
    assert not any("jami" in x for x in full.limitations)
    monkeypatch.setattr(upload, "MAX_EPISODES_SHOWN", 0)
    monkeypatch.setattr(upload, "MAX_SIGNALS_SHOWN", 1)
    capped = verify(raw, Provenance.observed_public)
    assert capped.episodes == [] and capped.episodes_total == 1
    assert len(capped.signals) == 1 and capped.signals_total == full.signals_total
    assert capped.signals[0].signal_key == full.signals[0].signal_key  # the ranked head is kept
    assert sum("jami" in x for x in capped.limitations) == 2
    assert any("e’lon qilgan" in x for x in capped.limitations)  # the declared class is a caveat


def test_upload_series_are_capped_before_computing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Review M6 residual: the work grows with the series, so a file with more than MAX_SERIES is refused."""
    raw, _ = sample_csv()  # three sellers, one series each
    monkeypatch.setattr(upload, "MAX_SERIES", 3)
    assert verify(raw, Provenance.observed_public).series == 3
    monkeypatch.setattr(upload, "MAX_SERIES", 2)
    with pytest.raises(UnprocessableData) as exc:
        verify(raw, Provenance.observed_public)
    assert exc.value.code == "upload_too_many_series" and exc.value.extra == {"max_series": 2, "series": 3}


def test_the_template_is_the_v1_table_with_one_test_row() -> None:
    """Both templates go through the real upload path: the v1 header and one SINOV row, nothing else."""
    for raw in (template.template_csv(), template.template_xlsx()):
        up = parse_upload(raw, Provenance.synthetic_evaluation, RECEIVED)
        assert up.rejected == [] and len(up.records) == 1
        [(record, _)] = up.records
        assert record.line == 2 and record.product_id == "sugar"  # the row after the header
    assert template.template_csv().decode("utf-8-sig").splitlines()[0] == HEADER
    assert set(template.RULES_UZ) == set(PRICE_CSV_V1 + PRICE_CSV_EVENTS)  # every column has its rule


def test_the_templates_test_row_sent_back_is_counted_and_said() -> None:
    """Verification stays equal to ingest, so the SINOV row is not rejected; the result says it is still there."""
    out = verify(template.template_csv(), Provenance.observed_public, monitored=SUGAR_IN_B)
    assert out.rows_accepted == 1
    assert sum("SINOV qatori" in limit for limit in out.limitations) == 1
    row = ["2026-01-05", "Savdo", "", "sugar", "", "t", "executed", "1000.00", "", "", "r-1"]
    clean = verify(_csv([row]), Provenance.observed_public, monitored=SUGAR_IN_B)
    assert clean.rows_accepted == 1
    assert not any("SINOV qatori" in limit for limit in clean.limitations)


def _guard(out: UploadVerification) -> list[Any]:
    return [s for s in out.signals if str(s.threshold.get("rule", "")).startswith("price_data_guard")]


def test_a_tenfold_jump_is_a_data_issue_never_a_rise() -> None:
    """price_data_guard (snp_20261202T211902_36c47d: "+10,126 % in one day" from two contracts merged into one
    series): the jump is in no episode and no sudden rise; it is shown as a data issue, and the rises on either side
    are measured from their own side of the break."""
    days = weekdays(6)
    prices = ["1000", "1010", "1020", "104305.20", "104400", "104500"]  # x102.26 on day 4
    rows = [
        f"{d.isoformat()},Alfa,,sugar,,t,range_min,{p},,,r{i}"
        for i, (d, p) in enumerate(zip(days, prices, strict=True))
    ]
    out = verify(("\n".join([HEADER, *rows]) + "\n").encode(), Provenance.observed_public)
    assert [(e.before_price, e.end_price, e.increases) for e in out.episodes] == [
        (Decimal("1000.0000"), Decimal("1020.0000"), 2),
        (Decimal("104305.2000"), Decimal("104500.0000"), 2),
    ]
    assert max(e.cumulative_pct for e in out.episodes) < 10
    assert not [s for s in out.signals if s.kind == "sudden_price_increase"]
    [issue] = _guard(out)
    assert issue.kind == "insufficient_data" and issue.priority_tier == "info"
    assert issue.observed["ratio"] == pytest.approx(102.26) and (issue.start_date, issue.end_date) == (
        days[2],
        days[3],
    )


def test_a_fall_to_a_tenth_is_a_break_and_a_smaller_fall_a_decrease() -> None:
    """The guard is symmetric: a tenth of the previous price or less (−90 %) is a break, −89 % is a price move."""
    days = weekdays(4)

    def run(prices: list[str]) -> UploadVerification:
        rows = [
            f"{d.isoformat()},Alfa,,sugar,,t,range_min,{p},,,r{i}"
            for i, (d, p) in enumerate(zip(days, prices, strict=True))
        ]
        return verify(("\n".join([HEADER, *rows]) + "\n").encode(), Provenance.observed_public)

    assert len(_guard(run(["1000", "1000", "100", "101"]))) == 1
    assert _guard(run(["1000", "1000", "110", "111"])) == []


def test_two_prices_on_one_day_are_a_conflict_where_the_source_publishes_one() -> None:
    """price_data_guard: a series of a one-price-a-day source with two prices on a day has no price that day (no
    median, no minimum) and a data-issue signal naming both rows; exchange deals of one day are still aggregated."""
    from xray.modules.surveillance import data, rules, service
    from xray.modules.surveillance.data import SeriesFilter

    days = weekdays(6)
    rows = [f"{d.isoformat()},Alfa,,sugar,,t,range_min,{100 + i},,,r{i}" for i, d in enumerate(days)]
    up = parse_upload(("\n".join([HEADER, *rows]) + "\n").encode(), Provenance.observed_public, RECEIVED)
    con = upload.load_into_duckdb(up)
    ds = up.dataset.dataset_id
    con.execute(
        "INSERT INTO obs.price_observations SELECT * REPLACE (price * 2 AS price, observation_id || '-b' AS "
        "observation_id) FROM obs.price_observations WHERE dataset_id = ? AND obs_date = ?",
        [ds, days[2]],
    )
    ids = sorted(
        r[0]
        for r in con.execute(
            "SELECT observation_id FROM obs.price_observations WHERE obs_date = ?", [days[2]]
        ).fetchall()
    )
    con.execute(
        "UPDATE meta.datasets SET observation_kind = 'exchange_price_range' WHERE dataset_id = ?", [ds]
    )
    meta = data.require_dataset(con, ds)
    [s] = data.load_series(con, meta, SeriesFilter())
    assert days[2] not in [p.obs_date for p in s.points]
    assert [(d, list(i)) for d, _, i in s.conflict_days] == [(days[2], ids)]
    comp = service.compute_dataset(con, meta, default_rules(), NO_RATES, market_signals=False)
    [issue] = [d for d in comp.signals if (d.subject_key or "").endswith("|data_conflict")]
    assert issue.priority_tier == "info" and sorted(issue.evidence_ids) == ids
    # the matrix shows the day as a conflict, with both rows, and no price
    calendar = data.load_calendar(con, meta)
    r = service.analyse(s, calendar, service.episode_params(default_rules()), default_rules(), NO_RATES, None)
    cell = service.series_cells(r, calendar, days, default_rules())[2]
    assert (cell.status, cell.price, cell.flags, sorted(cell.observation_ids)) == (
        "missing",
        None,
        ["data_conflict"],
        ids,
    )
    flags = {i.flag for i in rules.legend(default_rules(), "strict", 0.01, True)}
    assert {"scale_break", "data_conflict"} <= flags
    # deals: many prices a day are normal, and the day's value is aggregated as before
    con.execute(
        "UPDATE meta.datasets SET observation_kind = 'executed_transactions' WHERE dataset_id = ?", [ds]
    )
    [deals] = data.load_series(con, data.require_dataset(con, ds), SeriesFilter())
    assert days[2] in [p.obs_date for p in deals.points] and deals.conflict_days == ()


def test_the_guard_feeds_the_quality_queue_and_a_reviewed_extreme_counts_as_a_move() -> None:
    """Decision 69 (agreed with xray-data): guard.quality_items gives data's build one finding per observation of a
    scale break's later point and per row of a conflicting day; once a reviewer accepts the break as a valid extreme
    (meta.quality_findings, decision accept), the next snapshot counts the step as a price move."""
    from xray.modules.surveillance import data, guard, service

    days = weekdays(6)
    prices = ["1000", "1010", "1020", "104305.20", "104400", "104500"]  # x102.26 on day 3
    rows = [
        f"{d.isoformat()},Alfa,,sugar,,t,range_min,{p},,,r{i}"
        for i, (d, p) in enumerate(zip(days, prices, strict=True))
    ]
    up = parse_upload(("\n".join([HEADER, *rows]) + "\n").encode(), Provenance.observed_public, RECEIVED)
    con = upload.load_into_duckdb(up)
    ds = up.dataset.dataset_id
    con.execute(
        "INSERT INTO obs.price_observations SELECT * REPLACE (price * 2 AS price, observation_id || '-b' AS "
        "observation_id) FROM obs.price_observations WHERE dataset_id = ? AND obs_date = ?",
        [ds, days[1]],
    )
    con.execute(
        "UPDATE meta.datasets SET observation_kind = 'exchange_price_range' WHERE dataset_id = ?", [ds]
    )

    def ids_on(day: date) -> list[str]:
        q = "SELECT observation_id FROM obs.price_observations WHERE dataset_id = ? AND obs_date = ? ORDER BY 1"
        return [r[0] for r in con.execute(q, [ds, day]).fetchall()]

    items = guard.quality_items(con, ds)
    assert sorted((rule, record) for rule, record, _ in items) == sorted(
        [("price_data_guard.scale_break", ids_on(days[3])[0])]
        + [("price_data_guard.data_conflict", i) for i in ids_on(days[1])]
    )
    detail = {rule: d for rule, _, d in items}
    assert detail["price_data_guard.scale_break"].startswith("×102.3: 1020 → 104305.2 ")
    assert detail["price_data_guard.data_conflict"].startswith("2 narx bir kunda: 1010; 2020 ")
    assert set(guard.TITLES) == {rule for rule, _, _ in items}

    def guard_breaks() -> list[Any]:
        comp = service.compute_dataset(
            con, data.require_dataset(con, ds), default_rules(), NO_RATES, market_signals=False
        )
        return [s for s in comp.signals if (s.subject_key or "").endswith("|scale_break")], comp.episodes()

    breaks, episodes = guard_breaks()
    spans = sorted((e.before_price, e.end_price) for e in episodes)
    assert len(breaks) == 1 and spans == [
        (Decimal("1000"), Decimal("1020")),
        (Decimal("104305.2"), Decimal("104500")),
    ]
    con.execute(
        "INSERT INTO meta.quality_findings VALUES ('price_data_guard.scale_break', ?, ?, 'test', 'accept', now(), "
        "'accepted')",
        [ds, ids_on(days[3])[0]],
    )
    breaks, episodes = guard_breaks()
    assert breaks == [] and [(e.before_price, e.end_price, e.increases) for e in episodes] == [
        (Decimal("1000"), Decimal("104500"), 4)
    ]  # one episode across the reviewed step


def test_movers_leave_a_unit_artefact_out_and_rank_only_on_the_last_two_days() -> None:
    """Directive 12 §5.2 and §7 of directive 14 (the live «Bug‘doy −99,00%», 365005 → 3650): a step of ×max_ratio or
    more is a price data guard break, counted as guarded and never ranked; a series without a price on one of the two
    last days is left out, never compared over a longer gap."""
    from xray.modules.surveillance import data, movers, scope

    days = weekdays(4)
    rows = [
        *(
            f"{d.isoformat()},Alfa,,sugar,,t,range_min,{p},,,"
            for d, p in zip(days, ["100", "100", "100", "104"], strict=True)
        ),
        *(
            f"{d.isoformat()},Beta,,sugar,,t,range_min,{p},,,"
            for d, p in zip(days, ["100", "101", "365005", "3650"], strict=True)
        ),
        *(
            f"{d.isoformat()},Gamma,,sugar,,t,range_min,{p},,,"
            for d, p in zip(days[:3], ["100", "99", "98"], strict=True)
        ),
    ]
    up = parse_upload(("\n".join([HEADER, *rows]) + "\n").encode(), Provenance.observed_public, RECEIVED)
    con = upload.load_into_duckdb(up)
    ds = up.dataset.dataset_id
    out = movers.movers(con, data.require_dataset(con, ds), default_rules(), scope.resolve(con, ds, "all"), 5)
    assert (out.window.from_date, out.window.to_date, out.as_of) == (days[2], days[3], days[3])
    assert (out.ranked, out.left_out, out.guarded) == (
        1,
        1,
        1,
    )  # Alfa ranks; Gamma has no last day; Beta is ×0.01
    [alfa] = out.rises
    assert (alfa.entity_label, alfa.pct, alfa.unit_label, out.falls) == ("Alfa", 4.0, "so‘m/t", [])
    assert (alfa.from_date, alfa.to_date, alfa.from_price, alfa.to_price) == (days[2], days[3], 100, 104)
    one_day = movers.movers(
        con,
        data.require_dataset(con, ds),
        default_rules(),
        scope.resolve(con, ds, "all", product_id="none"),
        5,
    )
    assert (one_day.window.from_date, one_day.ranked, one_day.rises) == (
        None,
        0,
        [],
    )  # stated, never computed
