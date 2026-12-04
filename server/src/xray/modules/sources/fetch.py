"""Live refresh of public sources (job `source.refresh`), only with XRAY_ALLOW_NETWORK_SOURCES=true.

Every request goes through PoliteClient: generic User-Agent, robots.txt honoured, at most one request per second per
host, bounded retries and size. Each fetched document is stored content-addressed as a source file (origin `fetch`,
origin_ref = the final URL) and ingested in the same run, in its own transaction, so a long backfill survives an
interruption; the checkpoint advances only past items that were stored. A document already stored (same sha256) is a
duplicate and changes nothing. Availability (requests, failures, robots refusals) is recorded in the run's stats.

  cbu_rates            cbu.uz daily USD JSON from the checkpoint (or config backfill_from) to today,
                       at most config max_days_per_run days per run
  uzex_monitoring      uzex.uz/home/monitoring for the configured contract ids (config contract_ids), every run, plus
                       contract ids the exchange published in its deal register whose grade maps to an in-force entry
                       of config discover_registry (Registry A) and that traded in the open window, each at most once
                       per config refetch_days, oldest fetch first, at most config max_discovered_per_run per run.
                       Per contract from its checkpoint minus 7 days, never before today - 28 days (older data is a
                       paid subscription on uzex.uz), to today. No id is invented.
  uzex_contracts       uzex.uz/Trade/ContractsSumNew listing pages (units and names of contracts with sellers), then
                       uzex.uz/Trade/List deal register pages (which contracts traded in the last week or so, with grade,
                       unit and newest deal date, kept in the checkpoint for 90 days for the discovery above)
  uzex_weekly_quotes   uzex.uz/WeeklyQuotes: the import periods offered on the page that were not fetched before
  siat_3780            the SIAT dataset 3780 CSV (config csv_url)
narxtahlil.uz is not fetched: its robots.txt disallows /api/, so its files are uploaded by hand. The CBU base rate is
refreshed with the regulatory documents (POST /regulatory/documents/{slug}/refresh).

The daily collector (job `source.daily`, `xray sources daily`) runs DAILY_SOURCES in order through one polite client:
the uzex.uz listing and deal register only when due by their cadence (config listing_every_days, register_every_days).
It is not scheduled by the application: a recurring run is installed only after the user confirms it
(docs/data/DAILY_COLLECTION.md). One refresh per source runs at a time (a session advisory lock): a second one is
refused with refresh_running, whatever started it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Protocol
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import Engine, or_, select, text

from xray.core.errors import ApiError, Conflict, UnprocessableData
from xray.core.objectstore import LocalObjectStore
from xray.core.timeutil import tashkent_today, utcnow
from xray.db.schema import reg, src
from xray.modules.ops.jobs import JobCancelled
from xray.modules.sources import ingest
from xray.modules.sources.adapters.common import Parsed, product_for_name
from xray.modules.sources.net import FetchFailed, FetchResult, NetworkDisabled, PoliteClient, RobotsDisallowed
from xray.settings import get_settings

CBU_JSON = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/USD/{day}/"
UZEX_MONITORING = "https://uzex.uz/home/monitoring?contractid={cid}&start={start}&end={end}"
UZEX_CONTRACTS = "https://uzex.uz/Trade/ContractsSumNew?page={page}&status=1&length={length}"
UZEX_DEALS = "https://uzex.uz/Trade/List?page={page}&status=1&length={length}"
REGISTER_KEEP_DAYS = (
    90  # traded contracts (and monitoring fetch dates) are remembered this long in the checkpoints
)
DAILY_SOURCES = ("cbu_rates", "uzex_contracts", "uzex_monitoring", "uzex_weekly_quotes")
NOT_STARTED = frozenset(
    {"refresh_running", "not_refreshable", "unknown_source", "network_disabled"}
)  # no run row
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
    on_attempt: Callable[[bool], None] | None = None  # after every request (True: a document came back)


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


def discover(
    register: dict[str, dict[str, str]], products: set[str], today: date, traded_within_days: int
) -> list[str]:
    """Contract ids from the deal register (the uzex_contracts checkpoint) that traded within the last
    `traded_within_days` days and whose published grade maps to one of `products`. Only ids the exchange published."""
    since = (today - timedelta(days=traded_within_days)).isoformat()
    return sorted(
        (
            cid
            for cid, seen in register.items()
            if cid.isdigit()
            and seen.get("last_deal", "") >= since
            and product_for_name(seen.get("name", "")) in products
        ),
        key=int,
    )


def monitoring_ids(
    cursor: dict[str, Any], config: dict[str, Any], today: date, discovered: list[str]
) -> tuple[list[str], list[str]]:
    """(configured, due): the configured numeric ids, every run; then discovered ids not requested within
    refetch_days, never requested first, then the oldest request, at most max_discovered_per_run. A request that failed
    counts as one too, so ids without a monitoring page wait refetch_days like the others instead of taking the cap
    every run."""
    fetched: dict[str, str] = cursor.get("fetched", {})
    attempted: dict[str, str] = cursor.get("attempted", {})

    def last(cid: str) -> str:
        return max(attempted.get(cid, ""), fetched.get(cid, ""))

    configured = list(
        dict.fromkeys(c for c in (str(x) for x in config.get("contract_ids", [])) if c.isdigit())
    )
    stale = (today - timedelta(days=int(config.get("refetch_days", 7)))).isoformat()
    due = sorted(
        (c for c in dict.fromkeys(discovered) if c.isdigit() and c not in configured and last(c) <= stale),
        key=lambda c: (last(c), int(c)),
    )
    return configured, due[: max(0, int(config.get("max_discovered_per_run", 150)))]


def plan_monitoring(
    cursor: dict[str, Any], config: dict[str, Any], today: date, discovered: list[str] | None = None
) -> Iterator[Item]:
    """One page per contract (monitoring_ids), never earlier than the open window (today - 28 days): older monitoring
    data is a paid subscription on uzex.uz, so it is not requested, whatever an older config or checkpoint says."""
    contracts: dict[str, str] = cursor.setdefault("contracts", {})
    fetched: dict[str, str] = cursor.setdefault("fetched", {})  # a page stored
    attempted: dict[str, str] = cursor.setdefault("attempted", {})  # a request made, whatever came back
    forget = (today - timedelta(days=REGISTER_KEEP_DAYS)).isoformat()
    for seen in (fetched, attempted):
        for cid in [c for c, day in seen.items() if day < forget]:
            del seen[cid]
    open_from = today - timedelta(days=ingest.MONITORING_OPEN_DAYS)
    configured, due = monitoring_ids(cursor, config, today, discovered or [])
    for cid in [*configured, *due]:
        last = contracts.get(cid)
        start = (
            max(open_from, date.fromisoformat(last) - timedelta(days=MONITORING_OVERLAP_DAYS))
            if last
            else open_from
        )

        def advance(parsed: Parsed, cid: str = cid) -> None:
            fetched[cid] = today.isoformat()
            if parsed.prices:
                contracts[cid] = max(p.obs_date for p in parsed.prices).isoformat()

        end = today + timedelta(days=1)  # the page's end date is exclusive (SOURCES_STAGE_A.md)

        def tried(_: bool, cid: str = cid) -> None:
            attempted[cid] = today.isoformat()

        url = UZEX_MONITORING.format(cid=cid, start=start.isoformat(), end=end.isoformat())
        yield Item(url, f"monitoring_{cid}_{today.isoformat()}.html", "monitoring_html", advance, tried)


def plan_contracts(cursor: dict[str, Any], config: dict[str, Any], today: date) -> Iterator[Item]:
    """The ContractsSumNew listing, then the Trade/List deal register; each stops at its first short page. config
    listing / register = false leaves a part out (the daily collector sets them by cadence)."""
    length = int(config.get("page_length", 1000))
    if config.get("listing", True):
        yield from _plan_listing(cursor, config, today, length)
    if config.get("register", True):
        yield from _plan_register(cursor, config, today, length)


def _plan_listing(cursor: dict[str, Any], config: dict[str, Any], today: date, length: int) -> Iterator[Item]:
    """listing_complete: as register_complete, for the ContractsSumNew listing."""
    state = {"more": True}
    stored: set[int] = set()
    # listing_max_pages replaces max_pages (30), which stopped one page short of the listing's end on 2026-12-03:
    # a new key reaches sources seeded before it, whose stored config keeps the old one.
    for page in range(1, int(config.get("listing_max_pages", config.get("max_pages", 30))) + 1):
        if not state["more"]:
            return

        def advance(parsed: Parsed, page: int = page) -> None:
            state["more"] = len(parsed.contracts) >= length
            stored.add(page)
            cursor["last_listing"] = today.isoformat()
            cursor["pages"] = page
            if not state["more"] and stored == set(range(1, page + 1)):
                cursor["listing_complete"] = today.isoformat()

        yield Item(
            UZEX_CONTRACTS.format(page=page, length=length),
            f"contracts_sum_{today.isoformat()}_p{page}.html",
            "contracts_html",
            advance,
        )


def _plan_register(
    cursor: dict[str, Any], config: dict[str, Any], today: date, length: int
) -> Iterator[Item]:
    """Deal register pages, newest deals first. Per contract the checkpoint keeps the published grade, unit and newest
    deal date (cursor["register"]) for REGISTER_KEEP_DAYS; uzex_monitoring discovers contract ids from it.
    register_complete is the day of the last pass whose pages 1..N were all stored and page N was short: the daily
    collector's cadence reads it, so a pass with a missing page is repeated the next day."""
    register: dict[str, dict[str, str]] = cursor.setdefault("register", {})
    state = {"more": True}
    stored: set[int] = set()
    for page in range(1, int(config.get("max_register_pages", 15)) + 1):
        if not state["more"]:
            return

        def advance(parsed: Parsed, page: int = page) -> None:
            state["more"] = parsed.rows >= length
            stored.add(page)
            cursor["last_register"] = today.isoformat()
            cursor["register_pages"] = page
            if not state["more"] and stored == set(range(1, page + 1)):
                cursor["register_complete"] = today.isoformat()
            for c in parsed.contracts:
                if c.last_deal is None:
                    continue
                seen = register.get(c.contract_id)
                if seen is None or seen["last_deal"] <= c.last_deal.isoformat():
                    register[c.contract_id] = {
                        "name": c.name,
                        "unit": c.unit_raw,
                        "last_deal": c.last_deal.isoformat(),
                    }
            forget = (today - timedelta(days=REGISTER_KEEP_DAYS)).isoformat()
            for cid in [k for k, v in register.items() if v["last_deal"] < forget]:
                del register[cid]

        yield Item(
            UZEX_DEALS.format(page=page, length=length),
            f"trade_list_{today.isoformat()}_p{page}.html",
            "deals_html",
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
def registry_products(engine: Engine, registry_id: str, today: date) -> set[str]:
    """Products mapped (not rejected) to entries of the registry's current document version that are in force today."""
    e, ep, dv = reg.entries, reg.entry_products, reg.document_versions
    with engine.connect() as conn:
        rows = conn.execute(
            select(ep.c.product_id)
            .distinct()
            .select_from(ep.join(e, e.c.id == ep.c.entry_id).join(dv, dv.c.id == e.c.document_version_id))
            .where(
                e.c.registry_id == registry_id,
                dv.c.status == "current",
                e.c.status != "expired",
                or_(e.c.effective_to.is_(None), e.c.effective_to >= today),
                ep.c.status != "rejected",
            )
        )
        return {r[0] for r in rows}


def _discovery(engine: Engine, cursor: dict[str, Any], config: dict[str, Any], today: date) -> dict[str, Any]:
    registry_id = config.get("discover_registry")
    if not registry_id:
        return {"registry": None, "ids": []}
    products = registry_products(engine, str(registry_id), today)
    with engine.connect() as conn:
        register = ingest.get_checkpoint(conn, "uzex_contracts").get("register", {})
    ids = discover(
        register, products, today, int(config.get("discover_traded_within_days", ingest.MONITORING_OPEN_DAYS))
    )
    _, due = monitoring_ids(cursor, config, today, ids)
    return {
        "registry": registry_id,
        "products": sorted(products),
        "register_contracts": len(register),
        "traded": len(ids),
        "requested": len(due),
        "ids": ids,
    }


ORPHANED_RUN_UZ = (
    "Yuklash tugallanmadi: jarayon to‘xtab qolgan (masalan, server qayta ishga tushirilgan). "
    "Keyingi yuklash boshlanganda yopildi."
)


def close_orphaned_runs(engine: Engine, source_id: str) -> int:
    """Close as failed the runs of this source still marked running. Called while the source's advisory lock is held, so
    none of them is alive: a fetch run commits its row at the start, and a process stopped mid-run (a restart) leaves
    it running for ever. File ingests commit their run only when finished, so they are never seen here."""
    with engine.begin() as conn:
        closed = conn.execute(
            src.ingestion_runs.update()
            .where(src.ingestion_runs.c.source_id == source_id, src.ingestion_runs.c.status == "running")
            .values(
                status="failed", finished_at=utcnow(), error={"type": "orphaned", "message": ORPHANED_RUN_UZ}
            )
        ).rowcount
    return int(closed or 0)


def refresh(
    engine: Engine,
    source_id: str,
    *,
    client: Fetcher | None = None,
    job_id: UUID | None = None,
    triggered_by: UUID | None = None,
    today: date | None = None,
    overrides: dict[str, Any] | None = None,
    progress: Callable[..., None] = lambda **_: None,
    check_cancelled: Callable[[], None] = lambda: None,
) -> dict[str, Any]:
    """One fetch run of a source. `overrides` change config keys for this run only (the daily collector's cadence).
    Holds the source's session advisory lock for the whole run: a concurrent refresh is refused (409 refresh_running)."""
    check_refreshable(source_id)
    key = {"k": f"xray.source.fetch:{source_id}"}
    with engine.connect() as lock:
        acquired = False
        try:
            acquired = bool(lock.execute(text("SELECT pg_try_advisory_lock(hashtext(:k))"), key).scalar())
            lock.commit()
            if not acquired:
                raise Conflict(f"Bu manba hozir yangilanmoqda: {source_id}.", code="refresh_running")
            close_orphaned_runs(engine, source_id)
            return _refresh(
                engine, source_id, client=client, job_id=job_id, triggered_by=triggered_by, today=today,
                overrides=overrides, progress=progress, check_cancelled=check_cancelled,
            )  # fmt: skip
        finally:
            if acquired:
                try:
                    released = bool(
                        lock.execute(text("SELECT pg_advisory_unlock(hashtext(:k))"), key).scalar()
                    )
                    lock.commit()
                except Exception:
                    released = False
                if not released:  # never hand a connection that may still hold the lock back to the pool
                    lock.invalidate()


def _refresh(
    engine: Engine,
    source_id: str,
    *,
    client: Fetcher | None,
    job_id: UUID | None,
    triggered_by: UUID | None,
    today: date | None,
    overrides: dict[str, Any] | None,
    progress: Callable[..., None],
    check_cancelled: Callable[[], None],
) -> dict[str, Any]:
    client = client or PoliteClient()
    today = today or tashkent_today()
    store = LocalObjectStore(get_settings().objects_dir)
    config = {**_config(engine, source_id), **(overrides or {})}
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

    discovery: dict[str, Any] | None = None
    plans: dict[str, Callable[[], Iterator[Item]]] = {
        "cbu_rates": lambda: plan_cbu(cursor, config, today),
        "uzex_monitoring": lambda: plan_monitoring(
            cursor, config, today, discovery["ids"] if discovery else None
        ),
        "uzex_contracts": lambda: plan_contracts(cursor, config, today),
        "uzex_weekly_quotes": lambda: plan_weekly(cursor, config, today, index),
        "siat_3780": lambda: plan_siat(cursor, config, today),
    }
    stopped_at: str | None = None
    saved = json.dumps(ingest.jsonable(cursor), sort_keys=True)
    try:
        if source_id == "uzex_monitoring":
            discovery = _discovery(engine, cursor, config, today)
        for n, item in enumerate(plans[source_id](), start=1):
            check_cancelled()
            result = fetch(item.url)
            if item.on_attempt is not None:
                item.on_attempt(result is not None)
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
                saved = json.dumps(ingest.jsonable(cursor), sort_keys=True)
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
    stats = {
        **tally.as_dict(),
        **({"stopped_at": stopped_at} if stopped_at else {}),
        **({"discovery": {k: v for k, v in discovery.items() if k != "ids"}} if discovery else {}),
        **({"overrides": overrides} if overrides else {}),
    }
    with engine.begin() as conn:
        if (
            json.dumps(ingest.jsonable(cursor), sort_keys=True) != saved
        ):  # e.g. attempts after the last stored page
            ingest.set_checkpoint(conn, source_id, ingest.jsonable(cursor), run_id)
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


# --------------------------------------------------------------------------------------------------------- daily
def _due(last: str | None, every_days: int, today: date) -> bool:
    return last is None or date.fromisoformat(last) <= today - timedelta(days=every_days)


def daily_plan(engine: Engine, today: date) -> dict[str, dict[str, Any] | None]:
    """Per DAILY_SOURCES entry the config overrides for today's run, or None when nothing of it is due. uzex.uz listing
    and deal register follow their cadence (config listing_every_days, register_every_days); the others run every day
    (each plan itself requests only what is new: CBU days after the checkpoint, unseen weekly imports, contracts due)."""
    with engine.connect() as conn:
        cursor = ingest.get_checkpoint(conn, "uzex_contracts")
    config = _config(engine, "uzex_contracts")
    listing = _due(cursor.get("listing_complete"), int(config.get("listing_every_days", 7)), today)
    register = _due(cursor.get("register_complete"), int(config.get("register_every_days", 3)), today)
    return {
        "cbu_rates": {},
        "uzex_contracts": {"listing": listing, "register": register} if listing or register else None,
        "uzex_monitoring": {},
        "uzex_weekly_quotes": {},
    }


def daily(
    engine: Engine,
    *,
    client: Fetcher | None = None,
    job_id: UUID | None = None,
    triggered_by: UUID | None = None,
    today: date | None = None,
    progress: Callable[..., None] = lambda **_: None,
    check_cancelled: Callable[[], None] = lambda: None,
) -> dict[str, Any]:
    """The daily collector (job source.daily): DAILY_SOURCES in order through one polite client, so the per-host rate
    limit holds across sources. The register runs before monitoring, so discovery reads it fresh. A source that fails
    is recorded (its own ingestion run says failed) and the next one still runs; cancellation stops the collector."""
    if not get_settings().allow_network_sources:
        raise Conflict(
            "Tarmoqdan olish o‘chirilgan (XRAY_ALLOW_NETWORK_SOURCES=false).", code="network_disabled"
        )
    client = client or PoliteClient()
    today = today or tashkent_today()
    out: dict[str, Any] = {}
    for source_id, overrides in daily_plan(engine, today).items():
        check_cancelled()
        if overrides is None:
            out[source_id] = {"status": "not_due"}
            continue

        def step(source_id: str = source_id, **kw: Any) -> None:
            progress(source=source_id, **kw)

        try:
            out[source_id] = refresh(
                engine, source_id, client=client, job_id=job_id, triggered_by=triggered_by, today=today,
                overrides=overrides or None, progress=step, check_cancelled=check_cancelled,
            )  # fmt: skip
        except JobCancelled:
            raise
        except ApiError as exc:
            # refused before a run started; any other error was recorded as a failed run by refresh
            state = "not_run" if exc.code in NOT_STARTED else "failed"
            out[source_id] = {"status": state, "code": exc.code, "detail": exc.detail}
        except Exception as exc:  # the run is already recorded as failed by refresh
            out[source_id] = {"status": "failed", "error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    return {"date": today.isoformat(), "sources": out}
