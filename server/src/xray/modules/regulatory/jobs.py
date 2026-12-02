"""Job handlers of the regulatory module."""

from __future__ import annotations

from typing import Any

from xray.core.objectstore import LocalObjectStore
from xray.modules.ops.jobs import JobContext, handler
from xray.modules.regulatory import service
from xray.modules.regulatory.documents import CBU_RATE_PAGE, PAGES
from xray.modules.regulatory.reference import RATES_KEY, StoredRates, describe_page, find_rate_workbook_url
from xray.modules.sources.net import PoliteClient
from xray.settings import get_settings


def refresh(
    slug: str, client: PoliteClient | None = None
) -> tuple[list[service.PageBytes], list[service.RateBytes]]:
    """Fetch the pages of one document (or the CBU rate workbook) from the network."""
    client = client or PoliteClient()
    pages: list[service.PageBytes] = []
    rates: list[service.RateBytes] = []
    if slug == RATES_KEY:
        page = client.get(CBU_RATE_PAGE)
        workbook = client.get(find_rate_workbook_url(page.content.decode("utf-8", errors="replace")))
        stored = StoredRates(
            key=RATES_KEY,
            page_url=CBU_RATE_PAGE,
            url=workbook.final_url,
            path=workbook.sha256,
            page_path=page.sha256,
            retrieved_at=workbook.retrieved_at.isoformat(),
            sha256=workbook.sha256,
            bytes=len(workbook.content),
        )
        rates.append(service.RateBytes(stored, workbook.content, page.content))
    # Entries are parsed across every page of the registries, so a refresh re-reads all lex.uz pages it needs.
    for spec in PAGES:
        if slug != RATES_KEY:
            result = client.get(spec.url)
            pages.append(service.PageBytes(describe_page(spec, result, result.sha256), result.content))
    return pages, rates


@handler("regulatory.refresh")
def refresh_job(ctx: JobContext) -> dict[str, Any]:
    slug = str(ctx.payload.get("slug", ""))
    pages, rates = refresh(slug)
    ctx.check_cancelled()
    store = LocalObjectStore(get_settings().objects_dir)
    with ctx.engine.begin() as conn:
        if not pages:
            # A rate-only refresh still needs the registry pages to re-run the load: take them from the database.
            return {"reference_rate_rows": service._rates(conn, store, rates)}
        return service.load(conn, store, pages, rates)
