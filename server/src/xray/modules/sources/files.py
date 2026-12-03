"""What a stored file is: format sniffing, guards for uploaded archives, and header drift against the mapping."""

from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from typing import BinaryIO

from xray.core.errors import UnprocessableData
from xray.modules.sources.catalog import FileKind

ZIP_MAGIC = b"PK\x03\x04"
MAX_ZIP_ENTRIES = 2000
MAX_ZIP_RATIO = 100  # uncompressed / compressed
MAX_ZIP_UNCOMPRESSED = 100 * 1024 * 1024
MAX_ZIP_ENTRY = 64 * 1024 * 1024  # openpyxl reads sharedStrings.xml whole
SNIFF_BYTES = 65536


def sniff(data: bytes) -> str:
    """csv | xlsx | html | json | unknown, from the content (never from the file name)."""
    head = data[:4096]
    if head.startswith(ZIP_MAGIC):
        return "xlsx" if _is_xlsx(data) else "zip"
    text = head.decode("utf-8-sig", errors="ignore").lstrip().lower()
    if text.startswith(("<!doctype html", "<html")) or "<table" in text[:2000]:
        return "html"
    if text.startswith(("[", "{")):
        return "json"
    sample_bytes = data[:65536]
    if len(data) > len(sample_bytes) and b"\n" in sample_bytes:
        sample_bytes = sample_bytes[: sample_bytes.rfind(b"\n")]  # never cut a multi-byte character
    try:
        sample = sample_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return "unknown"
    first = sample.splitlines()[0] if sample.splitlines() else ""
    return "csv" if "," in first or ";" in first else "unknown"


def sniff_file(fh: BinaryIO) -> str:
    """sniff() for a seekable file without reading it whole (an archive's directory is read from its end)."""
    fh.seek(0)
    head = fh.read(SNIFF_BYTES + 1)
    fh.seek(0)
    if head.startswith(ZIP_MAGIC):
        return "xlsx" if _is_xlsx(fh) else "zip"
    return sniff(head)


def _is_xlsx(data: bytes | BinaryIO) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data) if isinstance(data, bytes) else data) as zf:
            names = set(zf.namelist())
    except zipfile.BadZipFile:
        return False
    finally:
        if not isinstance(data, bytes):
            data.seek(0)
    return "[Content_Types].xml" in names and "xl/workbook.xml" in names


def guard_archive(data: bytes | BinaryIO) -> None:
    """Refuse archives that expand far beyond their size (zip bombs), have too many or too large entries, or nest
    archives. Sizes come from the central directory; reading an entry never goes past its declared size."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data) if isinstance(data, bytes) else data)
    except zipfile.BadZipFile as exc:
        raise UnprocessableData("Arxiv fayli buzilgan.", code="bad_archive") from exc
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise UnprocessableData("Arxivda juda ko‘p fayl bor.", code="archive_too_many_entries")
        total = sum(i.file_size for i in infos)
        compressed = max(1, sum(i.compress_size for i in infos))
        largest = max((i.file_size for i in infos), default=0)
        if total > MAX_ZIP_UNCOMPRESSED or largest > MAX_ZIP_ENTRY or total / compressed > MAX_ZIP_RATIO:
            raise UnprocessableData(
                "Arxiv ochilganda haddan tashqari kattalashadi (zip-bomba himoyasi).", code="archive_bomb"
            )
        for info in infos:
            if info.filename.lower().endswith((".zip", ".xlsx", ".gz", ".7z", ".rar")):
                raise UnprocessableData("Ichma-ich arxivlar qabul qilinmaydi.", code="archive_nested")


def xlsx_to_csv(data: bytes) -> bytes:
    """First worksheet of a (guarded) workbook as UTF-8 CSV text, cell values as displayed strings."""
    import openpyxl

    guard_archive(data)
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises many types for a malformed workbook
        raise UnprocessableData("Excel fayli o‘qilmadi.", code="bad_workbook") from exc
    try:
        if not wb.worksheets:
            raise UnprocessableData("Excel faylida varaq yo‘q.", code="bad_workbook")
        ws = wb.worksheets[0]
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        for row in ws.iter_rows(values_only=True):
            writer.writerow(
                [
                    "" if v is None else (v.isoformat()[:10] if hasattr(v, "isoformat") else str(v))
                    for v in row
                ]
            )
    except UnprocessableData:
        raise
    except Exception as exc:  # a malformed sheet fails while rows are read
        raise UnprocessableData("Excel varag‘i o‘qilmadi.", code="bad_workbook") from exc
    finally:
        wb.close()
    return buf.getvalue().encode("utf-8")


@dataclass
class Drift:
    missing: list[str] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)
    reordered: bool = False
    admitted_by_pattern: int = 0

    @property
    def blocking(self) -> bool:
        return bool(self.missing)

    @property
    def any(self) -> bool:
        return bool(self.missing or self.unexpected or self.reordered)

    def as_dict(self) -> dict[str, object]:
        return {
            "missing": self.missing,
            "unexpected": self.unexpected,
            "reordered": self.reordered,
            "admitted_by_pattern": self.admitted_by_pattern,
        }


def drift(
    columns: list[str], expected: tuple[str, ...] | list[str], patterns: tuple[str, ...] | list[str] = ()
) -> Drift:
    """Header versus the active schema mapping: missing columns block the file; unexpected ones are reported."""
    actual = [c.strip().lstrip("﻿") for c in columns]
    compiled = [re.compile(p) for p in patterns]
    by_pattern = [c for c in actual if c not in expected and any(p.match(c) for p in compiled)]
    unexpected = [c for c in actual if c not in expected and c not in by_pattern]
    missing = [c for c in expected if c not in actual]
    present = [c for c in actual if c in expected]
    return Drift(
        missing=missing,
        unexpected=unexpected,
        reordered=present != [c for c in expected if c in present],
        admitted_by_pattern=len(by_pattern),
    )


def kind_drift(columns: list[str], kind: FileKind) -> Drift:
    return drift(columns, kind.expected_columns, kind.column_patterns)
