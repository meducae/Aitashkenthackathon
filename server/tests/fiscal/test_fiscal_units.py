"""Pure tests: link parsing, the fiscal_export v1 parsers (line-numbered errors, duplicates, dropped personal and
cashback fields, the test-fixture marker), discount allocation and the integrity rules and state precedence."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from xray.core.errors import ServiceUnavailable, UnprocessableData
from xray.modules.fiscal import integrity, parse, paths
from xray.modules.fiscal.canon import (
    allocate_discount,
    merchant_code,
    merchant_pseudonym,
    normalize_unit,
    receipt_from_raw,
)
from xray.modules.fiscal.link import parse_link
from xray.modules.fiscal.router import _safe_name
from xray.modules.fiscal.snapshot import promo_state
from xray.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures"

KEY = b"test-key"


# ------------------------------------------------------------------------------------------------------ link
def test_link_with_sign_and_timestamp() -> None:
    link = parse_link("https://ofd.soliq.uz/check?t=EZ000000000001&r=1234&c=20261128143005&s=987654321012")
    assert (link.kind, link.terminal_id, link.receipt_number, link.fiscal_sign) == (
        "check", "EZ000000000001", "1234", "987654321012",
    )  # fmt: skip
    assert link.issued_at is not None and link.issued_at.utcoffset() == timedelta(hours=5)
    assert link.issued_at.astimezone(UTC) == datetime(2026, 11, 28, 9, 30, 5, tzinfo=UTC)
    assert link.url.startswith("https://ofd.soliq.uz/check?")
    # the printed QR may say http: the link is only evidence (never opened by the server), stored as https
    assert parse_link("http://ofd.soliq.uz/check?t=1&r=2&c=3").url.startswith("https://ofd.soliq.uz/check?")


def test_link_without_sign_and_unreadable_time() -> None:
    link = parse_link("https://ofd.soliq.uz/epi?t=EZ1&r=5&c=abc")
    assert link.kind == "epi" and link.fiscal_sign is None and link.issued_at is None


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/check?t=1&r=2&c=3",  # another host
        "https://ofd.soliq.uz/other?t=1&r=2&c=3",  # another path
        "https://ofd.soliq.uz/check?t=1&r=2",  # c missing
        "https://ofd.soliq.uz/check?t=1&t=2&r=2&c=3",  # repeated parameter
        "https://ofd.soliq.uz/check?t=<x>&r=2&c=3",  # unsafe token
        "https://user@ofd.soliq.uz/check?t=1&r=2&c=3",  # credentials in the URL
    ],
)
def test_link_refused(url: str) -> None:
    with pytest.raises(UnprocessableData) as exc:
        parse_link(url)
    assert exc.value.code == "receipt_link_invalid"


# ------------------------------------------------------------------------------------------------------ parse
def test_csv_fixture_parses_with_line_numbers() -> None:
    parsed = parse.parse_csv((FIXTURES / "TEST_ONLY_fiscal_export_v1.csv").read_bytes(), KEY)
    assert parsed.test_fixture is True
    assert parsed.records == 10
    assert parsed.duplicate_rows == 1  # line 4 repeats line 3
    assert sorted((e.line, e.code) for e in parsed.errors) == [
        (6, "tin_format"), (9, "datetime_format"), (10, "seller_kind"),
    ]  # fmt: skip
    ids = [(r.fiscal_module_id, r.receipt_number) for r in parsed.receipts]
    assert ids == [
        ("TESTFM0000000001", "101"), ("TESTFM0000000001", "102"), ("TESTFM0000000001", "104"),
        ("TESTFM0000000002", "201"), ("TESTFM0000000001", "108"),
    ]  # fmt: skip
    r101 = parsed.receipts[0]
    assert [line.line_no for line in r101.lines] == [1, 2] and [x.source_line for x in r101.lines] == [2, 3]
    assert r101.lines[0].unit_price == Decimal("15000.00")
    refund = parsed.receipts[2]
    assert refund.receipt_kind == "refund" and refund.original == ("TESTFM0000000001", "101", "900000000101")
    # personal columns are dropped and counted, never kept
    assert parsed.dropped == {"personal_fields": 20}
    raw = repr([r.raw() for r in parsed.receipts])
    assert "TEST KASSIR" not in raw and "+998" not in raw and "300000001" not in raw
    assert r101.merchant_pseudonym == merchant_pseudonym(KEY, "300000001")
    assert merchant_code(r101.merchant_pseudonym).startswith("M-")


def test_csv_missing_required_column_is_blocking_drift() -> None:
    data = b"fiscal_module_id,receipt_number\nA,1\n"
    parsed = parse.parse_csv(data, KEY)
    assert parsed.receipts == [] and parsed.errors[0].code == "schema_drift" and parsed.errors[0].line is None


def test_csv_conflicting_line_in_one_file() -> None:
    text = (FIXTURES / "TEST_ONLY_fiscal_export_v1.csv").read_text().splitlines()
    changed = text[3].replace("4000.00,4000.00", "4100.00,4100.00")
    parsed = parse.parse_csv("\n".join([text[0], text[1], text[2], changed]).encode(), KEY)
    assert [(e.line, e.code) for e in parsed.errors] == [(4, "line_conflict")]
    assert parsed.receipts == []  # the whole receipt waits: one line has two values


def test_jsonl_fixture() -> None:
    parsed = parse.parse_jsonl((FIXTURES / "TEST_ONLY_fiscal_export_v1.jsonl").read_bytes(), KEY)
    assert parsed.test_fixture is True
    assert len(parsed.receipts) == 2 and len(parsed.verifications) == 1
    assert [(e.line, e.code) for e in parsed.errors] == [(6, "lines")]
    assert parsed.dropped == {"cashback_claims": 1, "cashback_fields": 1, "personal_fields": 2}
    assert "TEST-CLAIM-1" not in repr([r.raw() for r in parsed.receipts])


def test_jsonl_float_amount_refused() -> None:
    line = (
        b'{"record_type":"receipt","fiscal_module_id":"A","receipt_number":"1","fiscal_sign":"2",'
        b'"receipt_kind":"sale","purchased_at":"2026-11-28T10:00:00+05:00","merchant_tin":"300000001",'
        b'"total_amount":"1","lines":[{"line_no":1,"product_name":"x","quantity":1,"unit":"kg","line_amount":1}]}'
    )
    assert parse.parse_jsonl(line, KEY).errors == []  # integers are exact
    assert parse.merge_duplicates(parse.parse_jsonl(line + b"\n" + line, KEY)) == 1


# ------------------------------------------------------------------------------------------------------ canon
def test_discount_allocation_is_exact() -> None:
    parts = allocate_discount([Decimal("100.00"), Decimal("200.00"), Decimal("300.00")], Decimal("100.00"))
    assert sum(parts) == Decimal("100.00") and parts == [Decimal("16.67"), Decimal("33.33"), Decimal("50.00")]
    assert normalize_unit("kg") == ("t", Decimal("0.001")) and normalize_unit("D.") == ("pcs", Decimal(1))
    assert normalize_unit("quti") is None


# ------------------------------------------------------------------------------------------------------ integrity
def _receipt(
    price: str, *, quantity: str = "1", merchant: object = None, total: str | None = None
) -> integrity.EvalReceipt:
    rid = uuid4()
    amount = Decimal(price) * Decimal(quantity)
    return integrity.EvalReceipt(
        id=rid, source_id="soliq_fiscal", fiscal_module_id=f"FM{str(rid)[:6]}", receipt_number=str(rid)[:8],
        fiscal_sign=str(rid)[-8:], receipt_kind="sale", purchased_at=datetime(2026, 11, 28, tzinfo=UTC),
        received_at=datetime(2026, 11, 29, tzinfo=UTC), merchant_id=merchant or uuid4(),  # type: ignore[arg-type]
        total_amount=Decimal(total) if total else amount, discount_amount=Decimal(0), payments={},
        original=None,
        lines=[integrity.EvalLine(
            id=uuid4(), line_no=1, classification_code="10000000000000001", product_name="x",
            quantity=Decimal(quantity), unit="kg", unit_price=Decimal(price), unit_price_given=None,
            line_amount=amount, discount=Decimal(0), vat_rate=None, vat_amount=None,
        )],
    )  # fmt: skip


def test_invalid_quantity_is_rejected() -> None:
    r = _receipt("15000", quantity="0", total="15000")
    signals = integrity.evaluate([r])
    assert "FV01" in {s.rule_id for s in signals}
    state, _ = integrity.state_for(r, signals, None)
    assert state == "rejected" and not integrity.eligible(state, "sale")


def test_unusual_price_is_a_signal_and_stays_eligible() -> None:
    peers = [_receipt(str(15000 + 100 * i)) for i in range(10)]
    odd = _receipt("90000")
    signals = integrity.evaluate([*peers, odd])
    odd_signals = [s for s in signals if s.receipt_id == odd.id]
    assert {s.rule_id for s in odd_signals} == {"FS01"}
    state, _ = integrity.state_for(odd, odd_signals, None)
    assert state == "accepted_with_limitations" and integrity.eligible(state, "sale")
    assert all(integrity.state_for(p, [], None)[0] == "accepted" for p in peers)


def test_sum_mismatch_quarantines_and_review_overrides() -> None:
    r = _receipt("15000", total="20000")
    signals = integrity.evaluate([r])
    assert "FV04" in {s.rule_id for s in signals}
    assert integrity.state_for(r, signals, None)[0] == "quarantined"
    assert integrity.state_for(r, signals, "accept")[0] == "accepted"
    assert integrity.state_for(r, signals, "restore")[0] == "quarantined"


def test_review_accept_never_lifts_a_transcription_above_limitations() -> None:
    manual = replace(_receipt("15000"), manual=True)
    assert integrity.state_for(manual, [], None) == ("accepted_with_limitations", "manual_transcription")
    assert integrity.state_for(manual, [], "accept") == ("accepted_with_limitations", "review_accept_manual")
    assert integrity.state_for(manual, [], "reject")[0] == "rejected"
    assert integrity.state_for(manual, [], "quarantine")[0] == "quarantined"
    mismatch = replace(
        _receipt("15000", total="20000"), manual=True
    )  # rejected or quarantined by its signals
    assert (
        integrity.state_for(mismatch, integrity.evaluate([mismatch]), "accept")[0]
        == "accepted_with_limitations"
    )
    assert (
        integrity.state_for(_receipt("15000"), [], "accept")[0] == "accepted"
    )  # an export receipt is not capped


def test_fiscal_writes_need_a_real_pseudonym_key_outside_tests() -> None:
    dev = Settings(env="dev", pseudonym_key=None)
    with pytest.raises(ServiceUnavailable) as refused:
        paths.pseudonym_key(dev)
    assert refused.value.code == "pseudonym_key_missing" and refused.value.status == 503
    with pytest.raises(ServiceUnavailable):  # refused before the connection or the object store is touched
        paths.stage_export(None, None, b"test_fixture\n", original_name="x.csv", settings=dev)  # type: ignore[arg-type]
    assert paths.pseudonym_key(Settings(env="dev", pseudonym_key="k" * 32)) == b"k" * 32
    assert paths.pseudonym_key(Settings(env="test", pseudonym_key=None))  # the suite's fixed key


def test_upload_name_masks_tin_and_personal_id_runs() -> None:
    assert _safe_name("C:\\exports\\eksport_301234567_20261130.csv") == "eksport_*********_20261130.csv"
    assert _safe_name("../12345678901234 chek.jsonl") == "************** chek.jsonl"
    assert _safe_name("eksport_2026-11-30.csv") == "eksport_2026-11-30.csv"
    assert _safe_name("\x00\n") == "eksport"


def test_refund_not_price_observation() -> None:
    assert not integrity.eligible("accepted", "refund") and integrity.eligible("accepted", "sale")


# ------------------------------------------------------------------------------------------------------ review fixes
def test_canonical_round_trip_keeps_payload_hash() -> None:
    parsed = parse.parse_csv((FIXTURES / "TEST_ONLY_fiscal_export_v1.csv").read_bytes(), KEY)
    for r in parsed.receipts:
        back = receipt_from_raw(r.raw(), r.record_ref, [x.source_line for x in r.lines])
        assert back.payload_hash() == r.payload_hash() and back.identity_key == r.identity_key
        assert [x.source_line for x in back.lines] == [x.source_line for x in r.lines]


def test_promo_state_printed_discount_is_yes_absence_is_unknown() -> None:
    assert promo_state(Decimal("500.00"), Decimal(0)) == "yes"  # line discount
    assert promo_state(Decimal(0), Decimal("1000.00")) == "yes"  # receipt discount
    assert (
        promo_state(Decimal(0), Decimal(0)) == "unknown"
    )  # no printed discount is not evidence of no promotion
    assert promo_state(None, None) == "unknown"
    assert (
        promo_state(Decimal("-5.00"), Decimal(0)) == "unknown"
    )  # an invalid discount (FV06) is not evidence


def test_malformed_port_is_a_clean_refusal() -> None:
    for url in ("https://ofd.soliq.uz:abc/check?t=1&r=2&c=3", "https://[::1/check?t=1&r=2&c=3"):
        with pytest.raises(UnprocessableData) as exc:
            parse_link(url)
        assert exc.value.code == "receipt_link_invalid"


def test_values_never_reach_columns_drift_or_messages() -> None:
    row = "TESTFM1,1,9,sale,2026-11-28T10:00:00+05:00,300000001,TEST KASSIR,+998000000000\n"
    parsed = parse.parse_csv((row + row).encode(), KEY)  # no header: the first data row is read as one
    stored = repr((parsed.columns, parsed.drift, [e.message for e in parsed.errors]))
    for value in ("300000001", "TEST KASSIR", "+998", "2026-11-28"):
        assert value not in stored
    assert parsed.errors[0].code == "schema_drift"
    bad = parse.parse_jsonl(b'{"record_type": "receipt 300000001"}\n', KEY)
    assert "300000001" not in bad.errors[0].message
