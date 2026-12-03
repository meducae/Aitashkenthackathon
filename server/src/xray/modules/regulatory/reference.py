"""Fetching the regulatory pages and keeping their offline copies.

`fetch_all()` downloads every PageSpec and the CBU base-rate workbook (network must be allowed). `write_reference()`
stores them under data/reference/regulatory/ with manifest.json (URL, final URL, retrieval time, sha256, bytes,
content hash of the legal text, edition date). `read_reference()` reads that manifest back for an offline load.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import openpyxl

from xray.modules.regulatory import lexuz
from xray.modules.regulatory.documents import (
    CBU_BASE_RATE_FROM,
    CBU_RATE_LINK_TEXT,
    CBU_RATE_PAGE,
    PAGES,
    PageSpec,
)
from xray.modules.sources.net import FetchResult, PoliteClient

MANIFEST = "manifest.json"
RATES_KEY = "cbu-base-rate"


@dataclass
class StoredPage:
    key: str
    document: str
    url: str
    final_url: str
    language: str
    role: str
    edition_query: str | None
    path: str  # relative to the reference directory
    retrieved_at: str  # ISO 8601 UTC
    sha256: str
    bytes: int
    content_sha256: str  # hash of the extracted legal text (lexuz.text_sha256)
    edition_date: str | None  # newest edition the page itself states


@dataclass
class StoredRates:
    key: str
    page_url: str
    url: str
    path: str
    page_path: str
    retrieved_at: str
    sha256: str
    bytes: int


@dataclass
class Fetched:
    pages: list[tuple[PageSpec, FetchResult]]
    rate_page: FetchResult
    rate_file: FetchResult


def find_rate_workbook_url(page_html: str, base_url: str = CBU_RATE_PAGE) -> str:
    """The official history workbook linked from the CBU base-rate page (its path is not stable, so it is discovered)."""
    for m in re.finditer(r'<a\s+href="([^"]+\.xlsx)"[^>]*>(.*?)</a>', page_html, flags=re.S | re.I):
        if CBU_RATE_LINK_TEXT in re.sub(r"<[^>]+>", " ", m.group(2)):
            return urljoin(base_url, m.group(1))
    raise ValueError("CBU base-rate workbook link not found on the page")


def fetch_all(client: PoliteClient) -> Fetched:
    pages = [(spec, client.get(spec.url)) for spec in PAGES]
    rate_page = client.get(CBU_RATE_PAGE)
    rate_url = find_rate_workbook_url(rate_page.content.decode("utf-8", errors="replace"))
    rate_file = client.get(rate_url)
    return Fetched(pages, rate_page, rate_file)


def describe_page(spec: PageSpec, result: FetchResult, path: str) -> StoredPage:
    lines = lexuz.html_to_lines(result.content.decode("utf-8"))
    info = lexuz.page_info(lines)
    edition = info.newest_edition
    if spec.edition_query:
        d, m, y = spec.edition_query.split(".")
        edition = date(int(y), int(m), int(d))
    return StoredPage(
        key=spec.key,
        document=spec.document,
        url=spec.url,
        final_url=result.final_url,
        language=spec.language,
        role=spec.role,
        edition_query=spec.edition_query,
        path=path,
        retrieved_at=result.retrieved_at.isoformat(),
        sha256=result.sha256,
        bytes=len(result.content),
        content_sha256=info.content_sha256,
        edition_date=edition.isoformat() if edition else None,
    )


def write_reference(fetched: Fetched, directory: Path) -> dict[str, list[dict[str, Any]]]:
    directory.mkdir(parents=True, exist_ok=True)
    pages: list[StoredPage] = []
    for spec, result in fetched.pages:
        rel = f"{spec.key}.html"
        (directory / rel).write_bytes(result.content)
        pages.append(describe_page(spec, result, rel))
    (directory / f"{RATES_KEY}_page.html").write_bytes(fetched.rate_page.content)
    (directory / f"{RATES_KEY}.xlsx").write_bytes(fetched.rate_file.content)
    rates = StoredRates(
        key=RATES_KEY,
        page_url=CBU_RATE_PAGE,
        url=fetched.rate_file.final_url,
        path=f"{RATES_KEY}.xlsx",
        page_path=f"{RATES_KEY}_page.html",
        retrieved_at=fetched.rate_file.retrieved_at.isoformat(),
        sha256=fetched.rate_file.sha256,
        bytes=len(fetched.rate_file.content),
    )
    manifest = {"pages": [asdict(p) for p in pages], "rates": [asdict(rates)]}
    (directory / MANIFEST).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    return manifest


@dataclass
class Reference:
    directory: Path
    pages: list[StoredPage]
    rates: list[StoredRates]

    def read(self, rel: str, expected_sha256: str) -> bytes:
        data = (self.directory / rel).read_bytes()
        actual = hashlib.sha256(data).hexdigest()
        if actual != expected_sha256:
            raise ValueError(f"{rel}: sha256 {actual} does not match the manifest ({expected_sha256})")
        return data


def read_reference(directory: Path) -> Reference:
    manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    return Reference(
        directory=directory,
        pages=[StoredPage(**p) for p in manifest["pages"]],
        rates=[StoredRates(**r) for r in manifest["rates"]],
    )


# ------------------------------------------------------------------------------------------------ CBU rate workbook
@dataclass(frozen=True)
class RatePeriod:
    rate_id: str  # cbu_base_rate | cbu_refinancing_rate
    value: float  # percent per year, as published
    effective_from: date
    effective_to: date | None  # last day in force; None = still in force
    source_row: int


_PERIOD = re.compile(r"^(\d{2}\.\d{2}\.\d{4})\s*[—–-]\s*(\d{2}\.\d{2}\.\d{4}|\.\.\.|…)$")


def _d(text: str) -> date:
    return datetime.strptime(text, "%d.%m.%Y").date()  # noqa: DTZ007 - a calendar date, no time zone


def parse_rate_workbook(data: bytes) -> list[RatePeriod]:
    """Rows of the first sheet ('Amal qilish muddati', '%'). A period that spans 01.01.2020 is split: CBU states the base
    rate exists from that day and the refinancing rate was set equal to it, so the same published value is the
    refinancing rate before and the base rate from that day."""
    from xray.modules.sources.files import guard_archive

    guard_archive(data)  # a zip bomb never reaches openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    periods: list[RatePeriod] = []
    for index, row in enumerate(ws.iter_rows(values_only=True), start=1):
        if index == 1 or not row or row[0] is None or row[1] is None:
            continue
        m = _PERIOD.match(str(row[0]).strip())
        if not m:
            raise ValueError(f"unexpected period cell in row {index}: {row[0]!r}")
        start = _d(m.group(1))
        end = None if m.group(2) in ("...", "…") else _d(m.group(2))
        value = float(row[1])
        if start < CBU_BASE_RATE_FROM and (end is None or end >= CBU_BASE_RATE_FROM):
            periods.append(RatePeriod("cbu_refinancing_rate", value, start, date(2019, 12, 31), index))
            periods.append(RatePeriod("cbu_base_rate", value, CBU_BASE_RATE_FROM, end, index))
        elif start >= CBU_BASE_RATE_FROM:
            periods.append(RatePeriod("cbu_base_rate", value, start, end, index))
        else:
            periods.append(RatePeriod("cbu_refinancing_rate", value, start, end, index))
    wb.close()
    periods.sort(key=lambda p: (p.rate_id, p.effective_from))
    return periods
