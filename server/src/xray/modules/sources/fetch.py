"""Live refresh of public sources (job `source.refresh`), only with XRAY_ALLOW_NETWORK_SOURCES=true.

Every request goes through PoliteClient: generic User-Agent, robots.txt honoured, at most one request per second per
host, bounded retries and size. Each fetched document is stored content-addressed as a source file (origin `fetch`,
origin_ref = the final URL) and ingested in the same run, in its own transaction, so a long backfill survives an
interruption; the checkpoint advances only past items that were stored. A document already stored (same sha256) is a
duplicate and changes nothing. Availability (requests, failures, robots refusals) is recorded in the run's stats.

  cbu_rates            cbu.uz daily USD JSON from the checkpoint (or config backfill_from) to today,
                       at most config max_days_per_run days per run
  uzex_monitoring      uzex.uz/home/monitoring for the CONFIGURED contract ids only (config contract_ids); per contract
                       from its checkpoint minus 7 days, never before today - 28 days (older data is a paid
                       subscription on uzex.uz), to today. No id is invented.
  uzex_contracts       uzex.uz/Trade/ContractsSumNew listing pages (units and names of contracts)
  uzex_weekly_quotes   uzex.uz/WeeklyQuotes: the import periods offered on the page that were not fetched before
  siat_3780            the SIAT dataset 3780 CSV (config csv_url)
narxtahlil.uz is not fetched: its robots.txt disallows /api/, so its files are uploaded by hand. The CBU base rate is
refreshed with the regulatory documents (POST /regulatory/documents/{slug}/refresh).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Protocol
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import Engine, select

from xray.core.errors import Conflict, UnprocessableData
from xray.core.objectstore import LocalObjectStore
from xray.core.timeutil import tashkent_today
from xray.db.schema import src
from xray.modules.sources import ingest
from xray.modules.sources.adapters.common import Parsed
from xray.modules.sources.net import FetchFailed, FetchResult, NetworkDisabled, PoliteClient, RobotsDisallowed
from xray.settings import get_settings

CBU_JSON = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/USD/{day}/"
UZEX_MONITORING = "https://uzex.uz/home/monitoring?contractid={cid}&start={start}&end={end}"
UZEX_CONTRACTS = "https://uzex.uz/Trade/ContractsSumNew?page={page}&status=1&length={length}"
UZEX_WEEKLY = "https://uzex.uz/WeeklyQuotes"
UZEX_WEEKLY_PAGE = "https://uzex.uz/WeeklyQuotes?importId={iid}&page={page}&length={length}"
WEEKLY_PAGE_LENGTH = 100
WEEKLY_MAX_PAGES = 50
WEEKLY_MAX_IMPORTS_PER_RUN = 8
MONITORING_OVERLAP_DAYS = 7
REFRESHABLE = ("cbu_rates", "uzex_monitoring", "uzex_contracts", "uzex_weekly_quotes", "siat_3780")
NOT_REFRESHABLE = {
    "narxtahlil_districts": "narxtahlil.uz robots.txt /api/ yo‘lini taqiqlaydi: fayllar qo‘lda yuklanadi.",
    "cbu_base_rate": "Asosiy stavka me’yoriy hujjatlar bilan yangilanadi (/regulatory/documents/{slug}/refresh).",
    "uzex_registry_sample": "Tashkilotchi reyestri joyida o‘qiladi; tarmoqdan olinmaydi.",
    "price_observation_csv": "Narx kuzatuvlari CSV fayllari faqat yuklanadi.",
    "soliq_fiscal": "Soliq fiskal cheklari uchun ruxsat etilgan kirish yo‘q: integratsiya ruxsat kutmoqda.",
    "soliq_receipt_check": (
        "Cheklar faqat tahlilchi orqali kiritiladi (fiscal moduli): server ofd.soliq.uz sahifalarini ochmaydi."
    ),
    "narxstat_weekly": (
        "narx.stat.uz faylini /api/ orqali yaratadi (robots.txt taqiqlaydi): inson brauzerda yuklab oladi, "
        "`xray sources ingest <fayl> --source narxstat_weekly` bilan yuklanadi."
    ),
}
FORBIDDEN_PATHS = ("/trade/offer",)  # offered-lot pages are never crawled, whatever robots.txt says
_OPTION = re.compile(r'<option[^>]*value="(\d+)"', re.IGNORECASE)
_IMPORT_SELECT = re.compile(r'<select[^>]*id="ImportId"[^>]*>(.*?)</select>', re.IGNORECASE | re.DOTALL)


class Fetcher(Protocol):
    def get(self, url: str) -> FetchResult: ...


@dataclass
class Item:
    url: str
    name: str
    kind: str
    on_stored: Callable[[Parsed], None] | None = None  # advances the checkpoint after the file is stored


@dataclass
class Tally:
    requests: int = 0
    ok: int = 0
    failed: int = 0
    robots_disallowed: int = 0
    new_files: int = 0
    duplicates: int = 0
    rejected_files: int = 0
    records: int = 0
    record_errors: int = 0
    outside_open_window: int = 0
    last_error: str | None = None
    failures: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "availability": {
                "requests": self.requests,
                "ok": self.ok,
                "failed": self.failed,
                "robots_disallowed": self.robots_disallowed,
                "last_error": self.last_error,
            },
            "new_files": self.new_files,
            "duplicates": self.duplicates,
            "rejected_files": self.rejected_files,
            "read": self.records,
            "errors": self.record_errors,
            "failures": self.failures[:50],
            **(
                {
                    "outside_open_window": self.outside_open_window,
                    "outside_open_window_reason": (
                        f"uzex.uz: faqat so‘nggi {ingest.MONITORING_OPEN_DAYS} kun ochiq, undan eskisi pulli obuna; "
                        "eski qatorlar faylda saqlangan, snapshotga kiritilmaydi."
                    ),
                }
                if self.outside_open_window
                else {}
            ),
        }


def check_refreshable(source_id: str) -> None:
    if source_id in NOT_REFRESHABLE:
        raise UnprocessableData(NOT_REFRESHABLE[source_id], code="not_refreshable")
    if source_id not in REFRESHABLE:
        raise UnprocessableData(f"Manba topilmadi: {source_id}", code="unknown_source")
    if not get_settings().allow_network_sources:
        raise Conflict(
            "Tarmoqdan olish o‘chirilgan (XRAY_ALLOW_NETWORK_SOURCES=false).", code="network_disabled"
        )


def _config(engine: Engine, source_id: str) -> dict[str, Any]:
    with engine.connect() as conn:
        value = conn.execute(select(src.sources.c.config).where(src.sources.c.id == source_id)).scalar()
    return dict(value or {})


# --------------------------------------------------------------------------------------------------------- plans
def plan_cbu(cursor: dict[str, Any], config: dict[str, Any], today: date) -> Iterator[Item]:
    last = cursor.get("last_date")
    start = (
        date.fromisoformat(last) + timedelta(days=1) if last else date.fromisoformat(config["backfill_from"])
    )
    end = min(today, start + timedelta(days=int(config.get("max_days_per_run", 400)) - 1))
    day = start
    while day <= end:

        def advance(_: Parsed, day: date = day) -> None:
            cursor["last_date"] = day.isoformat()

        yield Item(
            CBU_JSON.format(day=day.isoformat()), f"cbu_usd_{day.isoformat()}.json", "cbu_json", advance
        )
        day += timedelta(days=1)


def plan_monitoring(cursor: dict[str, Any], config: dict[str, Any], today: date) -> Iterator[Item]:
    """One page per configured contract, never earlier than the open window (today - 28 days): older monitoring data is
    a paid subscription on uzex.uz, so it is not requested, whatever an older config or checkpoint says."""
    contracts: dict[str, str] = cursor.setdefault("contracts", {})
    open_from = today - timedelta(days=ingest.MONITORING_OPEN_DAYS)
    for cid in [str(c) for c in config.get("contract_ids", [])]:
        if not cid.isdigit():
            continue  # only numeric uzex.uz contract ids are ever requested
        last = contracts.get(cid)
        start = (
            max(open_from, date.fromisoformat(last) - timedelta(days=MONITORING_OVERLAP_DAYS))
            if last
            else open_from
        )

        def advance(parsed: Parsed, cid: str = cid) -> None:
            if parsed.prices:
                contracts[cid] = max(p.obs_date for p in parsed.prices).isoformat()

        end = today + timedelta(days=1)  # the page's end date is exclusive (SOURCES_STAGE_A.md)
        url = UZEX_MONITORING.format(cid=cid, start=start.isoformat(), end=end.isoformat())
        yield Item(url, f"monitoring_{cid}_{today.isoformat()}.html", "monitoring_html", advance)


def plan_contracts(cursor: dict[str, Any], config: dict[str, Any], today: date) -> Iterator[Item]:
    length = int(config.get("page_length", 1000))
    state = {"more": True}
    for page in range(1, int(config.get("max_pages", 30)) + 1):
        if not state["more"]:
            return

        def advance(parsed: Parsed, page: int = page) -> None:
            state["more"] = len(parsed.contracts) >= length
            cursor["last_listing"] = today.isoformat()
            cursor["pages"] = page

        yield Item(
            UZEX_CONTRACTS.format(page=page, length=length),
            f"contracts_sum_{today.isoformat()}_p{page}.html",
            "contracts_html",
            advance,
        )


def import_ids(html: str) -> list[str]:
    select_html = _IMPORT_SELECT.search(html)
    return _OPTION.findall(select_html.group(1)) if select_html else []


def plan_weekly(
    cursor: dict[str, Any], config: dict[str, Any], today: date, fetch_index: Callable[[], str]
) -> Iterator[Item]:
    done: list[str] = cursor.setdefault("imports_done", [])
    pending = [i for i in import_ids(fetch_index()) if i not in done][:WEEKLY_MAX_IMPORTS_PER_RUN]
    for iid in pending:
        state = {"more": True}
        for page in range(1, WEEKLY_MAX_PAGES + 1):
            if not state["more"]:
                break

            def advance(
                parsed: Parsed, page: int = page, iid: str = iid, state: dict[str, bool] = state
            ) -> None:
                state["more"] = parsed.rows >= WEEKLY_PAGE_LENGTH
                if not state["more"] and iid not in done:
                    done.append(iid)

            yield Item(
                UZEX_WEEKLY_PAGE.format(iid=iid, page=page, length=WEEKLY_PAGE_LENGTH),
                f"weekly_quotes_{iid}_p{page}.html",
                "weekly_quotes_html",
                advance,
            )


def plan_siat(cursor: dict[str, Any], config: dict[str, Any], today: date) -> Iterator[Item]:
    def advance(_: Parsed) -> None:
        cursor["last_fetch"] = today.isoformat()

    yield Item(config["csv_url"], f"siat-3780-{today.isoformat()}.csv", "siat_csv", advance)


# ------------------------------------------------------------------------------------------------------- refresh
def refresh(
    engine: Engine,
    source_id: str,
    *,
    client: Fetcher | None = None,
    job_id: UUID | None = None,
    triggered_by: UUID | None = None,
    today: date | None = None,
    progress: Callable[..., None] = lambda **_: None,
    check_cancelled: Callable[[], None] = lambda: None,
) -> dict[str, Any]:
    check_refreshable(source_id)
    client = client or PoliteClient()
    today = today or tashkent_today()
    store = LocalObjectStore(get_settings().objects_dir)
    config = _config(engine, source_id)
    with engine.begin() as conn:
        before = ingest.get_checkpoint(conn, source_id)
        mode = "incremental" if before else "backfill"
        run_id = ingest.start_run(
            conn, source_id, mode=mode, job_id=job_id, triggered_by=triggered_by, checkpoint_before=before
        )
    cursor = dict(before)
    tally = Tally()
    outcomes: list[ingest.FileOutcome] = []
    file_ids: list[UUID] = []

    def fetch(url: str) -> FetchResult | None:
        if urlsplit(url).path.lower().startswith(FORBIDDEN_PATHS):
            tally.failures.append({"url": url, "reason": "forbidden_path"})
            return None
        tally.requests += 1
        try:
            result = client.get(url)
        except RobotsDisallowed as exc:
            tally.robots_disallowed += 1
            tally.last_error = f"robots.txt: {exc}"
            tally.failures.append({"url": url, "reason": "robots_disallowed"})
            return None
        except (FetchFailed, NetworkDisabled, OSError) as exc:
            tally.failed += 1
            tally.last_error = str(exc)[:300]
            tally.failures.append({"url": url, "reason": str(exc)[:200]})
            return None
        tally.ok += 1
        return result

    def index() -> str:
        result = fetch(UZEX_WEEKLY)
        return result.content.decode("utf-8", errors="replace") if result else ""

    plans: dict[str, Callable[[], Iterator[Item]]] = {
        "cbu_rates": lambda: plan_cbu(cursor, config, today),
        "uzex_monitoring": lambda: plan_monitoring(cursor, config, today),
        "uzex_contracts": lambda: plan_contracts(cursor, config, today),
        "uzex_weekly_quotes": lambda: plan_weekly(cursor, config, today, index),
        "siat_3780": lambda: plan_siat(cursor, config, today),
    }
    stopped_at: str | None = None
    try:
        for n, item in enumerate(plans[source_id](), start=1):
            check_cancelled()
            result = fetch(item.url)
            if result is None:
                if source_id == "cbu_rates":
                    stopped_at = item.url  # days must stay contiguous: resume from here next run
                    break
                continue
            with engine.begin() as conn:
                row, created = ingest.register_file(
                    conn,
                    store,
                    source_id,
                    data=result.content,
                    original_name=item.name,
                    origin="fetch",
                    origin_ref=result.final_url,
                    file_kind=item.kind,
                    received_by=triggered_by,
                )
                file_ids.append(row.id)
                if created or row.status == "received":
                    outcome = ingest.ingest_into_run(conn, store, run_id, ingest.get_file(conn, row.id))
                    outcomes.append(outcome)
                    tally.new_files += 1
                    tally.records += int(outcome.stats.get("read", 0))
                    tally.record_errors += sum(outcome.stats.get("errors_by_code", {}).values())
                    tally.outside_open_window += int(outcome.stats.get("outside_open_window", 0))
                    if outcome.status == "rejected":
                        tally.rejected_files += 1
                else:
                    tally.duplicates += 1
                if row.status != "rejected" and item.on_stored is not None:
                    item.on_stored(ingest.parse_stored(row, result.content))
                ingest.set_checkpoint(conn, source_id, ingest.jsonable(cursor), run_id)
            progress(step=item.name, done=n, new_files=tally.new_files)
    except Exception as exc:
        with engine.begin() as conn:
            ingest.finish_run(
                conn, run_id, status="failed", stats=tally.as_dict(), file_ids=file_ids,
                error={"type": type(exc).__name__, "message": str(exc)[:500]}, checkpoint_after=cursor,
            )  # fmt: skip
        raise
    if tally.requests and tally.ok == 0:
        status = "failed"
    elif tally.failed or tally.robots_disallowed or any(o.status == "rejected" or o.drift for o in outcomes):
        status = "partially_succeeded"
    else:
        status = "succeeded"
    stats = {**tally.as_dict(), **({"stopped_at": stopped_at} if stopped_at else {})}
    with engine.begin() as conn:
        ingest.finish_run(
            conn,
            run_id,
            status=status,
            stats=stats,
            file_ids=file_ids,
            drift=next((o.drift for o in outcomes if o.drift), None),
            error={"message": tally.last_error} if status == "failed" else None,
            checkpoint_after=ingest.jsonable(cursor),
        )
    return {"run_id": str(run_id), "status": status, "stats": stats}
