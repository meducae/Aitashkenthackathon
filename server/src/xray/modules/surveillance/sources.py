"""The source's own page for the rows behind an episode or event (directive 12 §3, «Asl satrlarni ochish»).

uzex.uz publishes one contract's daily minimum and maximum at /home/monitoring?contractid=…&start=…&end=…, and every
observation read from it stores that page URL (obs.observation_evidence.source_url). The link keeps the stored host,
path and contract and sets the dates, so it opens exactly those rows: `start` is the first day and `end` the day after
the last, because the page's end date is exclusive (the fetcher's rule, sources/fetch.py, SOURCES_STAGE_A.md). Nothing
is built from a template: a stored URL without a numeric contractid (another source) gives no link.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import duckdb

from xray.contracts.surveillance import Episode, SourcePage


def page_for(stored_url: str, first: date, last: date) -> SourcePage | None:
    """The page of the stored URL's contract showing the days first..last, both included."""
    parts = urlsplit(stored_url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    contract = (parse_qs(parts.query).get("contractid") or [""])[0]
    if not contract.isdigit():
        return None
    end = last + timedelta(days=1)  # exclusive on the page
    query = urlencode([("contractid", contract), ("start", first.isoformat()), ("end", end.isoformat())])
    return SourcePage(contract_id=contract, url=urlunsplit(parts._replace(query=query, fragment="")))


def pages_for(urls: Iterable[str], first: date, last: date) -> list[SourcePage]:
    """One link per contract, ordered by contract id, showing first..last."""
    found: dict[str, SourcePage] = {}
    for url in urls:
        page = page_for(url, first, last)
        if page is not None:
            found.setdefault(page.contract_id, page)
    return [found[k] for k in sorted(found, key=lambda c: (len(c), c))]


def has_pages(con: Any, dataset_id: str) -> bool:
    """Whether any observation of the dataset stores a source page URL (a snapshot older than the table has none)."""
    try:
        row = con.execute(
            "SELECT 1 FROM obs.observation_evidence WHERE dataset_id = ? AND source_url IS NOT NULL LIMIT 1",
            [dataset_id],
        ).fetchone()
    except duckdb.CatalogException:
        return False
    return row is not None


def stored_urls(con: Any, dataset_id: str, observation_ids: Iterable[str]) -> dict[str, str]:
    """observation_id -> its stored source page URL, for the ids that have one."""
    ids = sorted(set(observation_ids))
    if not ids or not has_pages(con, dataset_id):
        return {}
    rows = con.execute(
        "SELECT e.observation_id, e.source_url FROM obs.observation_evidence e "
        "JOIN (SELECT unnest(?) AS observation_id) w USING (observation_id) "
        "WHERE e.dataset_id = ? AND e.source_url IS NOT NULL",
        [ids, dataset_id],
    ).fetchall()
    return {str(r[0]): str(r[1]) for r in rows}


def with_source_pages(con: Any, episodes: list[Episode]) -> list[Episode]:
    """Each episode with the pages of its own observations, from its before_date to its end_date."""
    by_dataset: dict[str, set[str]] = {}
    for e in episodes:
        by_dataset.setdefault(e.dataset_id, set()).update(e.observation_ids)
    urls: dict[str, dict[str, str]] = {d: stored_urls(con, d, ids) for d, ids in by_dataset.items()}
    out = []
    for e in episodes:
        stored = urls.get(e.dataset_id, {})
        pages = pages_for((stored[i] for i in e.observation_ids if i in stored), e.before_date, e.end_date)
        out.append(e.model_copy(update={"source_pages": pages}))
    return out
