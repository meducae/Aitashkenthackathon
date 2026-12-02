"""Schema validation of an export file into canonical receipts, with per-record errors and line numbers.

A record that fails schema validation (a missing required field, an unparseable number or time, an unknown receipt
kind, a malformed TIN) is not imported: it is listed with its line number and reason. A record that parses is imported
even when its values are wrong (a zero quantity, sums that do not add up); the integrity engine flags it and sets its
reliability state, so nothing suspicious is dropped silently.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from xray.core.money import MoneyFormatError, parse_decimal
from xray.core.timeutil import TASHKENT
from xray.modules.fiscal import mapping
from xray.modules.fiscal.canon import (
    RECEIPT_KINDS,
    SELLER_KINDS,
    TIN,
    CanonLine,
    CanonReceipt,
    merchant_pseudonym,
    seller_kind_for,
)
from xray.modules.sources import regions
from xray.modules.sources.adapters.common import RecordError
from xray.modules.sources.files import drift as header_drift

VERIFICATION_METHODS = ("authority_lookup", "fiscal_sign_check")
VERIFICATION_RESULTS = ("valid", "invalid", "not_found", "error", "not_available")
MAX_TEXT = 500
# Error messages name the field, never its value: a shifted row could put a TIN or a name into any field.
SAFE_COLUMN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


def safe_columns(names: list[str]) -> list[str]:
    """Header names that can be stored. Anything else (a data row read as a header, a name, a number) is dropped."""
    return [n for n in names if SAFE_COLUMN.match(n)]


def _safe_drift(d: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        if isinstance(v, list):
            kept = [x for x in v if isinstance(x, str) and SAFE_COLUMN.match(x)]
            out[k] = kept
            if len(kept) < len(v):
                out[f"{k}_unnamed"] = len(v) - len(kept)
        else:
            out[k] = v
    return out


class RecordInvalid(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Verification:
    identity: tuple[str, str, str]
    method: str
    result: str
    authority: str | None
    checked_at: datetime
    record_ref: str


@dataclass
class ParsedExport:
    format: str  # csv | jsonl
    receipts: list[CanonReceipt] = field(default_factory=list)
    verifications: list[Verification] = field(default_factory=list)
    errors: list[RecordError] = field(default_factory=list)
    records: int = 0
    duplicate_rows: int = 0  # identical rows of one receipt repeated inside the file
    dropped: dict[str, int] = field(
        default_factory=dict
    )  # personal / cashback fields and records, never stored
    columns: list[str] = field(default_factory=list)
    drift: dict[str, Any] | None = None
    test_fixture: bool = False

    def drop(self, what: str, n: int = 1) -> None:
        self.dropped[what] = self.dropped.get(what, 0) + n


# ------------------------------------------------------------------------------------------------------ values
def _text(row: dict[str, Any], name: str, *, required: bool = False) -> str | None:
    value = row.get(name)
    if value is None:
        text = ""
    elif isinstance(value, str):
        text = value.strip()
    elif isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise RecordInvalid("type", f"`{name}` matn bo‘lishi kerak")
    else:
        text = str(value)
    if not text:
        if required:
            raise RecordInvalid("required", f"`{name}` majburiy maydon bo‘sh")
        return None
    if len(text) > MAX_TEXT:
        raise RecordInvalid("too_long", f"`{name}` {MAX_TEXT} belgidan uzun")
    return text


def _decimal(row: dict[str, Any], name: str, *, required: bool = False) -> Decimal | None:
    value = row.get(name)
    if isinstance(value, float):
        raise RecordInvalid(
            "number_format", f"`{name}`: aniq summa matn yoki butun son bo‘lishi kerak (float emas)"
        )
    text = _text(row, name, required=required)
    if text is None:
        return None
    try:
        parsed = parse_decimal(text)
    except MoneyFormatError as exc:
        raise RecordInvalid("number_format", f"`{name}` son emas") from exc
    assert parsed is not None
    return parsed


def _datetime(row: dict[str, Any], name: str) -> datetime:
    text = _text(row, name, required=True)
    assert text is not None
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise RecordInvalid("datetime_format", f"`{name}` ISO 8601 vaqt emas") from exc
    return value if value.tzinfo is not None else value.replace(tzinfo=TASHKENT)


def _tin(row: dict[str, Any], name: str, *, required: bool) -> str | None:
    text = _text(row, name, required=required)
    if text is None:
        return None
    if not TIN.match(text):
        raise RecordInvalid("tin_format", f"`{name}` 9 yoki 14 raqamdan iborat bo‘lishi kerak")
    return text


def _enum(row: dict[str, Any], name: str, allowed: tuple[str, ...], *, required: bool) -> str | None:
    text = _text(row, name, required=required)
    if text is not None and text not in allowed:
        raise RecordInvalid("enum", f"`{name}` qiymati ruxsat etilganlardan emas")
    return text


def _region(row: dict[str, Any]) -> str | None:
    text = _text(row, "region_id")
    if text is None:
        return None
    if text in regions.BY_ID:
        return text
    resolved = regions.resolve(text)
    if resolved is None:
        raise RecordInvalid("region_unknown", "`region_id` aniqlanmadi")
    return resolved


# ------------------------------------------------------------------------------------------------------ records
def receipt_from(
    row: dict[str, Any],
    lines: list[dict[str, Any]],
    record_ref: str,
    key: bytes,
    line_refs: list[int] | None = None,
) -> CanonReceipt:
    tin = _tin(row, "merchant_tin", required=True)
    assert tin is not None
    declared = _enum(row, "seller_kind", SELLER_KINDS, required=False)
    seller_kind, problem = seller_kind_for(tin, declared)
    if problem:
        raise RecordInvalid("seller_kind", problem)
    original = None
    o_fm, o_no, o_sign = (
        _text(row, f"original_{n}") for n in ("fiscal_module_id", "receipt_number", "fiscal_sign")
    )
    if o_fm or o_no or o_sign:
        if not (o_fm and o_no and o_sign):
            raise RecordInvalid(
                "original_incomplete", "asl chek identifikatori to‘liq emas (FM, raqam, fiskal belgi)"
            )
        original = (o_fm, o_no, o_sign)
    receipt = CanonReceipt(
        record_ref=record_ref,
        fiscal_module_id=_text(row, "fiscal_module_id", required=True) or "",
        receipt_number=_text(row, "receipt_number", required=True) or "",
        fiscal_sign=_text(row, "fiscal_sign", required=True) or "",
        receipt_kind=_enum(row, "receipt_kind", RECEIPT_KINDS, required=True) or "",
        purchased_at=_datetime(row, "purchased_at"),
        merchant_pseudonym=merchant_pseudonym(key, tin),
        seller_kind=seller_kind,
        total_amount=_decimal(row, "total_amount", required=True) or Decimal(0),
        discount_amount=_decimal(row, "discount_amount") or Decimal(0),
        vat_amount=_decimal(row, "vat_amount"),
        cash_amount=_decimal(row, "cash_amount"),
        card_amount=_decimal(row, "card_amount"),
        other_amount=_decimal(row, "other_amount"),
        branch_code=_text(row, "branch_code"),
        region_id=_region(row),
        district=_text(row, "district"),
        original=original,
    )
    if not lines:
        raise RecordInvalid("no_lines", "chekda birorta satr yo‘q")
    seen: set[int] = set()
    for i, raw in enumerate(lines):
        line = line_from(raw, key)
        if line.line_no in seen:
            raise RecordInvalid("line_no_duplicate", f"satr raqami {line.line_no} takrorlangan")
        seen.add(line.line_no)
        line.source_line = line_refs[i] if line_refs else None
        receipt.lines.append(line)
    return receipt


def line_from(row: dict[str, Any], key: bytes) -> CanonLine:
    raw_no = _text(row, "line_no", required=True) or ""
    if not raw_no.isdigit() or int(raw_no) < 1:
        raise RecordInvalid("line_no", "`line_no` musbat butun son bo‘lishi kerak")
    committent = _tin(row, "committent_tin", required=False)
    return CanonLine(
        line_no=int(raw_no),
        product_name=_text(row, "product_name", required=True) or "",
        quantity=_decimal(row, "quantity", required=True) or Decimal(0),
        unit=_text(row, "unit", required=True) or "",
        line_amount=_decimal(row, "line_amount", required=True) or Decimal(0),
        discount=_decimal(row, "line_discount") or Decimal(0),
        unit_price_given=_decimal(row, "unit_price"),
        classification_code=_text(row, "mxik_code"),
        gtin=_text(row, "gtin"),
        vat_rate=_decimal(row, "vat_rate"),
        vat_amount=_decimal(row, "line_vat_amount"),
        committent_pseudonym=merchant_pseudonym(key, committent) if committent else None,
    )


def _verification(row: dict[str, Any], record_ref: str) -> Verification:
    return Verification(
        identity=(
            _text(row, "fiscal_module_id", required=True) or "",
            _text(row, "receipt_number", required=True) or "",
            _text(row, "fiscal_sign", required=True) or "",
        ),
        method=_enum(row, "method", VERIFICATION_METHODS, required=True) or "",
        result=_enum(row, "result", VERIFICATION_RESULTS, required=True) or "",
        authority=_text(row, "authority"),
        checked_at=_datetime(row, "checked_at"),
        record_ref=record_ref,
    )


def _apply_aliases(row: dict[str, Any], version: int) -> dict[str, Any]:
    aliases = mapping.ALIASES.get(version, {})
    if not aliases:
        return row
    out = dict(row)
    for canonical, source in aliases.items():
        if source in row:
            out[canonical] = row[source]
    return out


def _drop_private(out: ParsedExport, keys: list[str]) -> None:
    for k in keys:
        lowered = k.strip().lower()
        if lowered in mapping.DROPPED_PERSONAL:
            out.drop("personal_fields")
        elif lowered in mapping.DROPPED_CASHBACK:
            out.drop("cashback_fields")


# ------------------------------------------------------------------------------------------------------ files
RECEIPT_COLUMNS = tuple(f.name for f in mapping.RECEIPT_FIELDS)
LINE_COLUMNS = tuple(f.name for f in mapping.LINE_FIELDS)


def parse_csv(data: bytes, key: bytes, version: int = mapping.ACTIVE_VERSION) -> ParsedExport:
    out = ParsedExport(format="csv")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        out.errors.append(RecordError(None, "encoding", f"UTF-8 emas: {exc.reason}"))
        return out
    reader = csv.reader(io.StringIO(text, newline=""))
    header = [h.strip() for h in next(reader, [])]
    out.columns = safe_columns(header)
    canonical_header = [
        next((c for c, s in mapping.ALIASES.get(version, {}).items() if s == h), h) for h in header
    ]
    known = set(mapping.CSV_COLUMNS) | {mapping.TEST_FIXTURE_COLUMN}
    d = header_drift(
        [
            h
            for h in canonical_header
            if h in known or h.lower() not in mapping.DROPPED_PERSONAL + mapping.DROPPED_CASHBACK
        ],
        mapping.CSV_REQUIRED,
        [f"^{c}$" for c in mapping.CSV_COLUMNS if c not in mapping.CSV_REQUIRED]
        + [f"^{mapping.TEST_FIXTURE_COLUMN}$"],
    )
    out.drift = _safe_drift(d.as_dict()) if d.any else None
    if d.blocking:
        out.errors.append(
            RecordError(None, "schema_drift", "majburiy ustunlar yo‘q: " + ", ".join(d.missing))
        )
        return out
    private_cols = [
        h for h in canonical_header if h.lower() in mapping.DROPPED_PERSONAL + mapping.DROPPED_CASHBACK
    ]
    groups: dict[tuple[str, str, str], list[tuple[int, dict[str, Any]]]] = {}
    order: list[tuple[str, str, str]] = []
    for line_no, values in enumerate(reader, start=2):  # line 1 is the header
        if not any(v.strip() for v in values):
            continue
        out.records += 1
        if len(values) != len(header):
            out.errors.append(
                RecordError(line_no, "row_width", f"{len(values)} ustun, kutilgan {len(header)}")
            )
            continue
        row = {h: v for h, v in zip(canonical_header, values, strict=True) if h in known}
        if private_cols:
            _drop_private(out, private_cols)
        if (row.get(mapping.TEST_FIXTURE_COLUMN) or "").strip().lower() in ("1", "true", "yes"):
            out.test_fixture = True
        ident = tuple(
            (row.get(n) or "").strip() for n in ("fiscal_module_id", "receipt_number", "fiscal_sign")
        )
        identity = (ident[0], ident[1], ident[2])
        if identity not in groups:
            groups[identity] = []
            order.append(identity)
        groups[identity].append((line_no, row))
    for identity in order:
        rows = groups[identity]
        first_line, first = rows[0]
        head = {c: (first.get(c) or "").strip() for c in RECEIPT_COLUMNS}
        lines: list[dict[str, Any]] = []
        refs: list[int] = []
        seen: dict[str, tuple[int, tuple[str, ...]]] = {}
        bad = False
        for line_no, row in rows:
            if {c: (row.get(c) or "").strip() for c in RECEIPT_COLUMNS} != head:
                out.errors.append(
                    RecordError(
                        line_no,
                        "receipt_fields_differ",
                        "bir chekning satrlarida chek maydonlari farq qiladi",
                    )
                )
                bad = True
                continue
            content = tuple((row.get(c) or "").strip() for c in LINE_COLUMNS)
            no = (row.get("line_no") or "").strip()
            if no in seen:
                if seen[no][1] == content:
                    out.duplicate_rows += 1  # the same line delivered twice in one file: one observation
                    continue
                out.errors.append(
                    RecordError(
                        line_no, "line_conflict", "bir satr raqami bir faylda turli qiymatlar bilan kelgan"
                    )
                )
                bad = True
                continue
            seen[no] = (line_no, content)
            lines.append(row)
            refs.append(line_no)
        if bad:
            continue
        try:
            out.receipts.append(receipt_from(first, lines, str(first_line), key, refs))
        except RecordInvalid as exc:
            out.errors.append(RecordError(first_line, exc.code, exc.message))
    return out


def parse_jsonl(data: bytes, key: bytes, version: int = mapping.ACTIVE_VERSION) -> ParsedExport:
    out = ParsedExport(format="jsonl")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        out.errors.append(RecordError(None, "encoding", f"UTF-8 emas: {exc.reason}"))
        return out
    for line_no, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        out.records += 1
        try:
            obj = json.loads(raw, parse_float=Decimal)
        except json.JSONDecodeError as exc:
            out.errors.append(RecordError(line_no, "json", f"JSON emas: {exc.msg}"))
            continue
        if not isinstance(obj, dict):
            out.errors.append(RecordError(line_no, "json", "har bir qator JSON obyekt bo‘lishi kerak"))
            continue
        obj = _apply_aliases(obj, version)
        record_type = obj.get("record_type")
        _drop_private(out, list(obj))
        try:
            if record_type == "receipt":
                lines = obj.get("lines")
                if not isinstance(lines, list) or not all(isinstance(x, dict) for x in lines):
                    raise RecordInvalid("lines", "`lines` obyektlar ro‘yxati bo‘lishi kerak")
                for x in lines:
                    _drop_private(out, list(x))
                out.receipts.append(receipt_from(obj, lines, str(line_no), key))
            elif record_type == "verification":
                out.verifications.append(_verification(obj, str(line_no)))
            elif record_type in ("claim", "cashback_claim"):
                out.drop("cashback_claims")  # cashback data is never stored (user decision, 2026-12-02)
            elif record_type == "test_fixture":
                out.test_fixture = True
            else:
                raise RecordInvalid("record_type", "`record_type` noma’lum")
        except RecordInvalid as exc:
            out.errors.append(RecordError(line_no, exc.code, exc.message))
    return out


def merge_duplicates(parsed: ParsedExport) -> int:
    """Receipts with one identity delivered twice in one file: identical copies count once (returned); differing
    copies are kept, and the store records the second as a conflicting observation."""
    seen: dict[str, str] = {}
    kept: list[CanonReceipt] = []
    identical = 0
    for receipt in parsed.receipts:
        digest = receipt.payload_hash()
        if seen.get(receipt.identity_key) == digest:
            identical += 1
            continue
        seen.setdefault(receipt.identity_key, digest)
        kept.append(receipt)
    parsed.receipts = kept
    return identical
