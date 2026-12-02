"""`xray verify <number_id>`: recompute a shown number from the stored raw files, not from the snapshot.

The snapshot only says which rows a number used (its lineage: file and line). Every value is then read again from the
raw bytes in the object store (sha256-checked) through the same source adapter, compared with the snapshot's value,
and the formula is recomputed from the raw values and compared with the shown string at its precision. For weekly
quotes the source's own published change is checked against ours wherever it states a change, so a parse error in the
price cannot hide.

Raw access goes through `RawReader`; the default reads files with `sources.ingest.parse_stored`. A re-parse service of
the data session can replace it without touching the checks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Protocol
from uuid import UUID

from sqlalchemy import Connection

from xray.core.errors import UnprocessableData
from xray.core.objectstore import LocalObjectStore
from xray.modules.public.evidence import REG_PREFIX, base_rate_reference, reference_workbook
from xray.modules.public.numbers import Number, Row, quantize, shown
from xray.modules.sources import ingest
from xray.modules.sources.adapters.common import Parsed, parse_decimal
from xray.settings import Settings, get_settings


@dataclass
class RawValue:
    value: Decimal
    line: int
    sha256: str
    notes: dict[str, str] = field(default_factory=dict)  # what the source published next to the value
    published: Decimal | None = None  # the value cell as printed (before any unit normalisation)


class RawReader(Protocol):
    def read(self, row: Row, number: Number) -> RawValue: ...


class StoredFiles:
    """Raw values from the stored files: object store bytes (sha256-verified), re-parsed by the source adapter."""

    def __init__(self, conn: Connection, store: LocalObjectStore, settings: Settings | None = None) -> None:
        self.conn, self.store, self.settings = conn, store, settings or get_settings()
        self._parsed: dict[str, tuple[Parsed, str]] = {}

    def _file(self, file_id: str) -> tuple[Parsed, str]:
        if file_id not in self._parsed:
            f = ingest.get_file(self.conn, UUID(file_id))
            data = ingest.read_bytes(
                f, self.store, self.settings
            )  # raises when missing or the sha256 differs
            self._parsed[file_id] = (ingest.parse_stored(f, data), f.sha256)
        return self._parsed[file_id]

    def _base_rate(self, row: Row, number: Number) -> RawValue:
        from xray.modules.regulatory.reference import parse_rate_workbook

        ref = base_rate_reference(self.conn, row.file_id)
        if ref is None or not ref.get("sha256"):
            raise UnprocessableData("Asosiy stavka jadvali yozuvi topilmadi.", code="object_missing")
        sha = str(ref["sha256"])
        if self.store.exists(sha):
            with self.store.open(sha) as fh:
                data = fh.read()
        else:
            path = reference_workbook(self.settings)
            data = path.read_bytes() if path.exists() else b""
        import hashlib

        if hashlib.sha256(data).hexdigest() != sha:
            raise UnprocessableData(
                "Asosiy stavka jadvali saqlangan nusxasi topilmadi.", code="object_missing"
            )
        periods = [p for p in parse_rate_workbook(data) if p.rate_id == "cbu_base_rate"]
        day = number.as_of
        period = next(
            (
                p
                for p in periods
                if p.effective_from <= day and (p.effective_to is None or day <= p.effective_to)
            ),
            None,
        )
        if period is None:
            raise UnprocessableData(
                f"{day:%d.%m.%Y} da amal qilgan stavka jadvalda yo‘q.", code="not_in_file"
            )
        return RawValue(
            Decimal(str(period.value)),
            period.source_row,
            sha,
            {"effective_from": period.effective_from.isoformat()},
        )

    def read(self, row: Row, number: Number) -> RawValue:
        if row.file_id.startswith(REG_PREFIX):
            return self._base_rate(row, number)
        parsed, sha = self._file(row.file_id)
        for p in parsed.prices:
            if p.line == row.line:
                oid = ":".join([*p.key, p.price_type]) if p.key else None
                if p.obs_date != row.obs_date or (oid is not None and oid != row.observation_id):
                    raise UnprocessableData(
                        f"{row.line}-qatorda boshqa kuzatuv: {oid or p.obs_date}", code="lineage_mismatch"
                    )
                try:
                    printed: Decimal | None = parse_decimal(p.raw_value) if p.raw_value else None
                except (InvalidOperation, ValueError):
                    printed = None
                notes = {k: str(v) for k, v in (p.notes or {}).items()}
                return RawValue(p.price, p.line, sha, notes, printed)
        for fr in parsed.factors:
            if fr.line == row.line and fr.obs_date == row.obs_date:
                return RawValue(fr.value, fr.line, sha)
        raise UnprocessableData(f"Faylda {row.line}-qator topilmadi.", code="not_in_file")


@dataclass
class Check:
    ok: bool
    text: str


@dataclass
class Report:
    number_id: str
    shown: str
    recomputed: str | None
    checks: list[Check]

    @property
    def ok(self) -> bool:
        return bool(self.checks) and all(c.ok for c in self.checks)

    def lines(self) -> list[str]:
        out = [
            f"{self.number_id}: ko‘rsatilgan {self.shown}; xom fayllardan qayta hisob {self.recomputed or '—'}"
        ]
        out += [f"  [{'MOS' if c.ok else 'XATO'}] {c.text}" for c in self.checks]
        out.append(f"  NATIJA: {'TASDIQLANDI' if self.ok else 'TASDIQLANMADI'}")
        return out


def _published_pct(text: str) -> Decimal | None:
    try:
        return parse_decimal(text.replace("%", "").strip())
    except (InvalidOperation, ValueError):
        return None


def verify(number: Number, reader: RawReader) -> Report:
    checks: list[Check] = []
    raw: dict[Row, RawValue] = {}
    for row in number.rows:
        try:
            r = reader.read(row, number)
        except (UnprocessableData, OSError, ValueError) as exc:
            checks.append(
                Check(False, f"{row.role} {row.obs_date:%d.%m.%Y}: xom faylni o‘qib bo‘lmadi ({exc})")
            )
            continue
        raw[row] = r
        same = r.value == row.value
        checks.append(
            Check(same, f"{row.role} {row.obs_date:%d.%m.%Y}: faylda {r.value}, snapshotda {row.value} "
                        f"(sha256 {r.sha256[:12]}…, {r.line}-qator)")
        )  # fmt: skip
    by_role = {row.role: v.value for row, v in raw.items() if row.role != "context"}
    needed = {"start", "end"} if number.kind == "change" else {"value"}
    recomputed: str | None = None
    if needed <= by_role.keys():
        value = number.recompute(by_role)
        recomputed = shown(value, number.precision, number.unit, signed=number.signed)
        checks.append(
            Check(
                quantize(value, number.precision) == quantize(number.value, number.precision)
                and recomputed == number.shown,
                f"formula xom qiymatlardan: {recomputed}, sahifada {number.shown} ({number.precision} kasr xonasi)",
            )
        )
    if number.kind == "change":  # the source's own change next to each quote, where it states one
        ordered = [row for row in number.rows if row in raw]
        for prev, cur in zip(ordered, ordered[1:], strict=False):
            notes = raw[cur].notes
            published = notes.get("change")
            pct = _published_pct(notes.get("change_pct", ""))
            try:
                change = parse_decimal(published) if published else None
            except (InvalidOperation, ValueError):
                change = None
            before, after = raw[prev].published, raw[cur].published
            if change is None or change == 0 or before is None or after is None or before == 0:
                continue
            ours = after - before  # in the unit the page prints, like the source's own change
            ours_pct = quantize(Decimal(100) * (after / before - 1), 2)
            checks.append(
                Check(
                    change == ours and (pct is None or pct == ours_pct),
                    f"manba o‘zgarishi {cur.obs_date:%d.%m.%Y}: {published} ({notes.get('change_pct')}), "
                    f"bizniki {ours} ({ours_pct}%)",
                )
            )
    return Report(number.number_id, number.shown, recomputed, checks)
