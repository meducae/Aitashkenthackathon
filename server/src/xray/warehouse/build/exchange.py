"""obs.exchange_coverage (contract 2.4.0): what the public exchange shows for each catalogue product.

Derived from stored documents only:
* exchange prices in this snapshot (observed_public, market_type exchange: uzex.uz monitoring and weekly quotes);
* the newest complete uzex.uz ContractsSumNew listing of active contracts. The fetcher walks pages 1, 2, ... until a
  page holds fewer contracts than the page length it asked for (sources/fetch.py plan_contracts), so a day is complete
  when its pages run 1..N without a gap and page N is short. Only a complete day can show that a product is absent.

The listing names contracts; our name rules (adapters/common.py product_for_name) map them to products. A product
"absent" from the listing is absent under those rules, so each row also states how many listed contracts map to no
product.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import duckdb

from xray.modules.sources import ingest
from xray.modules.sources import products as catalog
from xray.modules.sources.adapters.common import ContractRecord
from xray.warehouse.build.observed import SourceFile

TASHKENT = ZoneInfo("Asia/Tashkent")
LISTING_NAME = re.compile(r"^contracts_sum_(\d{4}-\d{2}-\d{2})_p(\d+)\.html$")


@dataclass(frozen=True)
class Listing:
    day: date
    pages: int
    contracts: list[ContractRecord]


def _page_length(url: str | None) -> int | None:
    values = parse_qs(urlparse(url or "").query).get("length")
    try:
        return int(values[0]) if values else None
    except ValueError:
        return None


def complete_listing(rows: list[ingest.FileRow], parsed: dict[str, SourceFile]) -> Listing | None:
    """The newest listing day whose pages run 1..N and whose page N is short; None when no day is complete."""
    days: dict[date, dict[int, tuple[ingest.FileRow, SourceFile]]] = {}
    for row in sorted(rows, key=lambda r: r.received_at):  # a page fetched twice: the newer copy counts
        m = LISTING_NAME.match(row.original_name)
        if m and str(row.id) in parsed:
            days.setdefault(date.fromisoformat(m.group(1)), {})[int(m.group(2))] = (row, parsed[str(row.id)])
    for day in sorted(days, reverse=True):
        pages = days[day]
        last = max(pages)
        if sorted(pages) != list(range(1, last + 1)):
            continue
        last_row, last_page = pages[last]
        length = _page_length(last_row.origin_ref)
        if length is None or len(last_page.parsed.contracts) >= length:
            continue
        contracts = [c for page in sorted(pages) for c in pages[page][1].parsed.contracts]
        return Listing(day, last, contracts)
    return None


def _d(day: date) -> str:
    return day.strftime("%d.%m.%Y")


def write_exchange_coverage(
    con: duckdb.DuckDBPyConnection, listing_rows: list[ingest.FileRow], parsed: dict[str, SourceFile]
) -> dict[str, Any]:
    prices = {
        r[0]: r[1:]
        for r in con.execute(
            """SELECT o.product_id, min(o.obs_date), max(o.obs_date), list(DISTINCT o.dataset_id ORDER BY o.dataset_id),
                      max(f.received_at)
               FROM obs.price_observations o LEFT JOIN meta.source_file_receipts f ON f.file_id = o._file_id
               WHERE o.data_class = 'observed_public' AND o.market_type = 'exchange' GROUP BY 1"""
        ).fetchall()
    }
    listing = complete_listing(listing_rows, parsed)
    listed: dict[str, set[str]] = {}
    unmapped: set[str] = set()
    if listing:
        for c in listing.contracts:
            (listed.setdefault(c.product_id, set()) if c.product_id else unmapped).add(c.contract_id)
    rows = []
    for product_id in sorted(catalog.BY_ID):
        n = len(listed.get(product_id, ())) if listing else None
        on_listing = (
            f" uzex.uz ochiq shartnomalar ro‘yxatida ({_d(listing.day)}, {listing.pages} sahifa) {n} ta faol "
            "shartnoma bor."
            if listing and n
            else ""
        )
        if product_id in prices:
            first, last, datasets, received = prices[product_id]
            checked = received.astimezone(TASHKENT).date() if received else last
            status = "observed"
            note = f"Birja narxlari bu snapshotda bor: {', '.join(datasets)}, {_d(first)} – {_d(last)}.{on_listing}"
        elif listing:
            first = last = None
            datasets, checked = [], listing.day
            if n:
                status = "listed_no_prices"
                note = f"{on_listing.strip()} Ularning narxi bu snapshotda saqlanmagan."
            else:
                status = "no_public_exchange_data"
                note = (
                    f"uzex.uz ochiq shartnomalar ro‘yxatida ({_d(listing.day)}, {listing.pages} sahifa, to‘liq) bu "
                    "mahsulotga nomi bo‘yicha moslangan faol shartnoma yo‘q, birja narxi ham saqlanmagan."
                )
                if unmapped:
                    note += f" Ro‘yxatdagi {len(unmapped)} ta shartnoma nomi hech bir mahsulotga moslanmagan."
        else:
            continue  # neither a price nor a complete listing: not checked, no row
        rows.append(
            [product_id, status, checked, n, len(unmapped) if listing else None, first, last,
             json.dumps(datasets), note]
        )  # fmt: skip
    if rows:  # none when there is neither an exchange price nor a complete listing
        con.executemany("INSERT INTO obs.exchange_coverage VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    counts: dict[str, Any] = {s: sum(1 for r in rows if r[1] == s) for s in
                              ("observed", "listed_no_prices", "no_public_exchange_data")}  # fmt: skip
    counts["listing_day"] = listing.day.isoformat() if listing else None
    return counts
