"""`xray verify <number_id>`: recompute a shown number from the stored raw files, not from the snapshot.

The snapshot only says which rows a number used (its lineage: file and line). Every value is then read again from the
raw bytes in the object store (sha256-checked) through the same source adapter, compared with the snapshot's value,
and the formula is recomputed from the raw values and compared with the shown string at its precision. For weekly
quotes the source's own published change is checked against ours wherever it states a change, so a parse error in the
price cannot hide.

Raw access goes through `RawReader`. `DataReparse` (the default) uses the data session's re-parse service
(xray.modules.sources.verify): it re-reads each stored document, checks its sha256 against ingestion and the snapshot,
re-parses it with the build's adapter and compares the record field by field. The CBU base rate is not a source file
(the regulatory module loads its workbook), so it is read from the stored workbook here. `StoredFiles` reads the
documents directly with the same adapters.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID

import duckdb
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

    def notes(self, row: Row) -> dict[str, str]:
        """What the page printed next to a price (the source's own change), from the stored document."""
        parsed, _ = self._file(row.file_id)
        p = next((p for p in parsed.prices if p.line == row.line), None)
        return {k: str(v) for k, v in (p.notes or {}).items()} if p else {}


class DataReparse:
    """Raw values through the data session's re-parse service; one call per number, so each document is read once."""

    def __init__(
        self,
        conn: Connection,
        con: duckdb.DuckDBPyConnection,
        store: LocalObjectStore,
        settings: Settings | None = None,
    ) -> None:
        self.conn, self.con, self.store = conn, con, store
        self.settings = settings or get_settings()
        self.files = StoredFiles(conn, store, self.settings)  # the base-rate workbook, published notes
        self._found: dict[tuple[str, str], Any] = {}

    @property
    def objects_dir(self) -> Path:
        """Where the stored raw files are read from (named when one is missing: a worktree has its own var)."""
        return self.store.root

    def prepare(self, number: Number) -> None:
        from xray.modules.sources.verify import reparse_factors, reparse_observations

        rows = [r for r in number.rows if not r.file_id.startswith(REG_PREFIX)]
        if number.method_id == "public.fx_rate":
            found = reparse_factors(
                self.conn, self.con, [(number.dataset_id, "usd_uzs", r.obs_date) for r in rows],
                store=self.store, settings=self.settings,
            )  # fmt: skip
        else:
            found = reparse_observations(
                self.conn, self.con, [(number.dataset_id, r.observation_id) for r in rows],
                store=self.store, settings=self.settings,
            )  # fmt: skip
        for r in found:
            self._found[(r.dataset_id, r.observation_id)] = r

    def read(self, row: Row, number: Number) -> RawValue:
        if row.file_id.startswith(REG_PREFIX):
            return self.files._base_rate(row, number)
        r = self._found.get((number.dataset_id, row.observation_id))
        if r is None:
            self.prepare(number)
            r = self._found.get((number.dataset_id, row.observation_id))
        if r is None or r.error or r.parsed is None or r.document is None:
            code = r.error if r is not None and r.error else "reparse_failed"
            raise UnprocessableData(f"qayta o‘qish: {code}", code=code)
        if not r.matches:
            raise UnprocessableData(
                "faylda snapshotdagidan boshqa qiymat: " + ", ".join(r.differences), code="lineage_mismatch"
            )
        line = r.line or row.line
        if r.kind == "factor":
            return RawValue(Decimal(str(r.parsed["exact_value"])), line, r.document.sha256)
        printed: Decimal | None
        try:
            printed = parse_decimal(str(r.parsed.get("raw_value") or ""))
        except (InvalidOperation, ValueError):
            printed = None
        notes = r.parsed.get("notes") or self.files.notes(row)
        return RawValue(Decimal(str(r.parsed["price"])), line, r.document.sha256, dict(notes), printed)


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


def _unreadable(exc: Exception, reader: RawReader) -> str:
    """The reason a raw file could not be read; a missing stored file names the objects directory it was looked for in
    (run from a worktree, `var/objects` is that worktree's own and may hold none of the files)."""
    text = str(exc)
    objects_dir = getattr(reader, "objects_dir", None)
    if isinstance(exc, UnprocessableData) and exc.code == "object_missing" and objects_dir is not None:
        text += f"; obyektlar katalogi: {objects_dir}"
    return text


def verify(number: Number, reader: RawReader) -> Report:
    checks: list[Check] = []
    raw: dict[Row, RawValue] = {}
    prepare = getattr(reader, "prepare", None)
    if prepare is not None:
        try:
            prepare(number)
        except (UnprocessableData, OSError, ValueError) as exc:
            checks.append(Check(False, f"xom hujjatlarni qayta o‘qib bo‘lmadi ({_unreadable(exc, reader)})"))
    for row in number.rows:
        try:
            r = reader.read(row, number)
        except (UnprocessableData, OSError, ValueError) as exc:
            checks.append(
                Check(
                    False,
                    f"{row.role} {row.obs_date:%d.%m.%Y}: xom faylni o‘qib bo‘lmadi ({_unreadable(exc, reader)})",
                )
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
            # The source computes its change from unrounded prices and prints both rounded, so the printed change
            # may differ from the difference of the printed prices by one unit of its last decimal place. uzex.uz
            # prints the percentage without a sign (the amount carries it): then only its size is compared.
            exponent = change.as_tuple().exponent
            step = Decimal(1).scaleb(exponent if isinstance(exponent, int) else 0)
            pct_text = str(notes.get("change_pct", "")).strip()
            signed_pct = pct_text.startswith(("-", "−", "+"))
            pct_ok = pct is None or (
                abs(pct - ours_pct) <= Decimal("0.01")
                if signed_pct
                else abs(abs(pct) - abs(ours_pct)) <= Decimal("0.01")
            )
            checks.append(
                Check(
                    abs(change - ours) <= step and pct_ok,
                    f"manba o‘zgarishi {cur.obs_date:%d.%m.%Y}: {published} ({pct_text}), "
                    f"bizniki {ours} ({ours_pct}%); yaxlitlash farqi ≤ {step}",
                )
            )
    return Report(number.number_id, number.shown, recomputed, checks)
