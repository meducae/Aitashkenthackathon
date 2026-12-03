"""The analyst's tool registry: typed, read-only wrappers over the platform's analytics services.

A tool never computes a market number itself. It validates its input (strict Pydantic model), calls the owning module's
service on the run's pinned snapshot, and returns that service's `AnalyticResult`. Where a service answers with another
response model (the surveillance matrix, episodes and signals; the regulatory registry; simulation run lists) the tool
re-shapes the same values into result tables, without recalculating them.

Services listed in `contracts.analytics.SERVICES` are resolved through `resolve_service`; the services of the
observation, surveillance, regulatory and simulation modules are resolved lazily by module and function name. A tool is
registered only when its service resolves, the user holds its permission and its data exists in the current snapshot.

Database access is read-only: DuckDB snapshots are opened read-only and PostgreSQL reads run in a READ ONLY
transaction, so no tool can change data, evidence or investigation state."""

from __future__ import annotations

import contextlib
import importlib
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal, cast
from uuid import UUID

import duckdb
from pydantic import Field
from sqlalchemy import Connection, Engine, text

from xray.contracts.analytics import (
    AnomalyRequest,
    StrictModel,
    StructuralChangeRequest,
    SynchronizationRequest,
    resolve_service,
)
from xray.contracts.dna import DEFAULT_DRIVERS, Driver
from xray.contracts.observations import FactorSeriesRequest, ObservationSeriesRequest
from xray.contracts.results import (
    AnalyticResult,
    ColumnRole,
    ColumnType,
    Fact,
    MethodInfo,
    QualityReport,
    ResultColumn,
    ResultTable,
    SourceRef,
)
from xray.contracts.tools import ToolContext, ToolSpec
from xray.core.schemas import DATA_CLASS_LABELS_UZ, DataContext, Eligibility, Provenance
from xray.core.timeutil import utcnow
from xray.modules.analyst.cache import SnapshotVersion, per_snapshot, snapshot_version

log = logging.getLogger("xray.analyst.tools")

CATALOG_VERSION = "1"
ToolOutput = AnalyticResult | list[AnalyticResult]


class ToolUnavailable(RuntimeError):
    """The data or service a tool needs is not available (reported to the model as a failed call)."""


# --------------------------------------------------------------------------------------------- environment


@dataclass
class ToolEnv:
    """Read-only access for one run: the snapshot pinned when the run started and the operational database."""

    snapshot_id: str | None
    snapshot_path: str | None
    engine: Engine
    _cursors: list[duckdb.DuckDBPyConnection] = field(default_factory=list, repr=False)
    _version: list[SnapshotVersion | None] = field(default_factory=list, repr=False)  # computed once per run
    _stopped: bool = field(default=False, repr=False)  # the run interrupted everything: no new cursor

    def duck(self) -> duckdb.DuckDBPyConnection:
        if not self.snapshot_id or not self.snapshot_path:
            raise ToolUnavailable("Tahliliy snapshot yo‘q: ma’lumot hali yuklanmagan.")
        from xray.warehouse.access import open_snapshot

        scope = _CALL_CURSORS.get()
        cursor = open_snapshot(self.snapshot_id, self.snapshot_path)
        self._cursors.append(cursor)
        if scope is not None:
            scope.append(cursor)
        # Checked after the cursor is listed: an interrupt either sees this cursor or has set its flag already, so a
        # call that timed out (or a run that stopped) before its query began cannot start one afterwards.
        if self._stopped or (scope is not None and scope.interrupted):
            raise ToolUnavailable("So‘rov to‘xtatildi.")
        return cursor

    def version(self) -> SnapshotVersion | None:
        """The pinned snapshot file's version, the key of the per-snapshot caches (cache.py)."""
        if not self._version:
            self._version.append(snapshot_version(self.snapshot_id, self.snapshot_path))
        return self._version[0]

    @contextmanager
    def call_scope(self) -> Iterator[CallCursors]:
        """Collects the cursors one tool call opens, in this context and in the thread asyncio.to_thread starts from
        it (the thread runs in a copy of the context), so a timed-out call interrupts its own queries only."""
        cursors = CallCursors()
        token = _CALL_CURSORS.set(cursors)
        try:
            yield cursors
        finally:
            _CALL_CURSORS.reset(token)

    def interrupt(self, cursors: CallCursors | None = None) -> None:
        """Interrupt one call's running queries and refuse it new cursors; without a call, every cursor of the run."""
        if cursors is None:
            self._stopped = True
        else:
            cursors.interrupted = True
        for cursor in list(self._cursors if cursors is None else cursors):
            with contextlib.suppress(Exception):  # a closed cursor has nothing to interrupt
                cursor.interrupt()

    def close(self) -> None:
        for cursor in self._cursors:
            with contextlib.suppress(Exception):
                cursor.close()
        self._cursors.clear()

    @contextmanager
    def pg(self) -> Iterator[Connection]:
        with self.engine.begin() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            yield conn

    def analytics(self, ctx: ToolContext) -> Any:
        """An AnalyticsContext for the services of contracts.analytics (screening detectors)."""
        from xray.warehouse.access import AnalyticsContextImpl

        if not self.snapshot_id or not self.snapshot_path:
            raise ToolUnavailable("Tahliliy snapshot yo‘q: ma’lumot hali yuklanmagan.")
        impl = AnalyticsContextImpl(
            snapshot_id=self.snapshot_id,
            path=self.snapshot_path,
            user_id=ctx.user_id,
            permissions=ctx.permissions,
        )
        impl._cursor = self.duck()
        return impl


class CallCursors(list[duckdb.DuckDBPyConnection]):
    """The cursors one tool call opened; once interrupted, the call may open no more."""

    interrupted = False


_CALL_CURSORS: ContextVar[CallCursors | None] = ContextVar("analyst_call_cursors", default=None)


def _version_of(ctx: ToolContext) -> SnapshotVersion | None:
    env = ctx.extras.get("env")
    return env.version() if isinstance(env, ToolEnv) else None


snapshot_only = per_snapshot(_version_of)  # an availability check that reads nothing but the snapshot


def env_of(ctx: ToolContext) -> ToolEnv:
    env = ctx.extras.get("env")
    if not isinstance(env, ToolEnv):
        raise ToolUnavailable("tool environment missing")
    return env


def _module_function(module: str, name: str) -> Callable[..., Any] | None:
    try:
        mod = importlib.import_module(f"xray.modules.{module}")
    except ModuleNotFoundError:
        return None
    fn = getattr(mod, name, None)
    return fn if callable(fn) else None


# --------------------------------------------------------------------------------------------- result helpers


def column(
    name: str,
    type_: str,
    label: str,
    role: str = "measure",
    unit: str | None = None,
    currency: str | None = None,
) -> ResultColumn:
    return ResultColumn(
        name=name, type=ColumnType(type_), role=ColumnRole(role), label_uz=label, unit=unit, currency=currency
    )


def table(
    name: str, title: str, columns: list[ResultColumn], rows: list[list[Any]], total: int | None = None
) -> ResultTable:
    total = len(rows) if total is None else total
    return ResultTable(
        name=name, title_uz=title, columns=columns, rows=rows, row_count=total, truncated=total > len(rows)
    )


def _snapshot_built_at(con: duckdb.DuckDBPyConnection) -> Any:
    try:
        row = con.execute("SELECT built_at FROM meta.snapshot").fetchone()
    except duckdb.Error:
        return None
    return row[0] if row else None


# ------------------------------------------------------------------------------------------- input models


class DatasetCatalogInput(StrictModel):
    data_class: Provenance | None = None  # only datasets of this class
    query: str = Field(default="", max_length=80)  # filter product keys by name (Uzbek, Russian or English)


class MonitoringInput(StrictModel):
    dataset_id: str = Field(max_length=80)
    product_key: list[str] = Field(default_factory=list, max_length=20)
    date_from: date | None = None
    date_to: date | None = None
    mode: Literal["strict", "lenient", "net"] = "strict"
    sort: Literal["cumulative_desc", "consecutive_desc", "last_change_desc", "entity"] = "consecutive_desc"
    limit: int = Field(default=30, ge=1, le=100)


class EnterpriseInput(StrictModel):
    dataset_id: str = Field(max_length=80)
    entity_id: str = Field(max_length=120)
    product_key: str | None = Field(default=None, max_length=120)
    price_type: str | None = Field(default=None, max_length=40)


class EpisodesInput(StrictModel):
    dataset_id: str = Field(max_length=80)
    product_key: list[str] = Field(default_factory=list, max_length=20)
    entity_id: list[str] = Field(default_factory=list, max_length=50)
    status: Literal["ongoing", "closed"] | None = None
    min_cumulative_pct: float | None = Field(default=None, ge=0.0, le=1000.0)
    date_from: date | None = None
    date_to: date | None = None
    limit: int = Field(default=50, ge=1, le=200)


class SignalsInput(StrictModel):
    dataset_id: str = Field(max_length=80)
    kind: list[str] = Field(default_factory=list, max_length=20)
    product_key: list[str] = Field(default_factory=list, max_length=20)
    entity_id: list[str] = Field(default_factory=list, max_length=50)
    tier: Literal["high", "medium", "low", "info"] | None = None
    date_from: date | None = None
    date_to: date | None = None
    limit: int = Field(default=50, ge=1, le=200)


class RegistryInput(StrictModel):
    registry_id: Literal["exchange_listed", "essential_goods"] | None = None
    query: str = Field(default="", max_length=80)


class SimRunsInput(StrictModel):
    limit: int = Field(default=20, ge=1, le=100)


class SimResultsInput(StrictModel):
    run_id: str = Field(max_length=64)
    product_key: list[str] = Field(default_factory=list, max_length=30)
    freq: Literal["day", "week"] = "week"


class SimCompareInput(StrictModel):
    baseline_run_id: str = Field(max_length=64)
    scenario_run_id: str = Field(max_length=64)
    product_key: list[str] = Field(default_factory=list, max_length=30)
    freq: Literal["day", "week"] = "week"


class ConsumerImpactInput(StrictModel):
    scenario_run_id: str = Field(max_length=64)
    product_key: list[str] = Field(default_factory=list, max_length=30)
    region_id: list[str] = Field(default_factory=list, max_length=14)
    group_by: Literal["product", "region", "month", "product_region", "total"] = "product"


class ExplainInput(StrictModel):
    dataset_id: str = Field(max_length=80)
    product_key: str = Field(max_length=120)
    entity_id: str | None = Field(default=None, max_length=120)  # None: the market (aggregate) series
    price_type: str | None = Field(default=None, max_length=40)
    event_start: date
    event_end: date
    drivers: list[Driver] = Field(default_factory=lambda: list(DEFAULT_DRIVERS), max_length=7)


class DecisionHistoryInput(StrictModel):
    dataset_id: str = Field(max_length=80)
    entity_id: str = Field(max_length=120)
    product_key: str = Field(max_length=120)
    price_type: str | None = Field(default=None, max_length=40)  # needed when the unit has several


class DnaProfileInput(StrictModel):
    entity_id: str = Field(max_length=120)
    dataset_id: str | None = Field(default=None, max_length=80)
    product_key: str | None = Field(default=None, max_length=120)


MAX_PROFILE_RESULTS = 12


class MarketsInput(StrictModel):
    dataset_id: str | None = Field(default=None, max_length=80)  # None: the only dataset with districts
    product_key: str | None = Field(default=None, max_length=120)
    region_id: str | None = Field(default=None, max_length=80)


class DistrictCompareInput(StrictModel):
    market_id: str = Field(max_length=160)  # from list_geographic_markets
    dataset_id: str | None = Field(default=None, max_length=80)
    product_key: str | None = Field(default=None, max_length=120)
    price_type: str | None = Field(default=None, max_length=40)


class DistrictObservationsInput(StrictModel):
    product_key: str = Field(max_length=120)
    dataset_id: str | None = Field(default=None, max_length=80)
    price_type: str | None = Field(default=None, max_length=40)
    region_id: str | None = Field(default=None, max_length=80)
    date_from: date | None = None
    date_to: date | None = None


# ---------------------------------------------------------------------------------------------- catalogue


def _catalog(ctx: ToolContext, req: DatasetCatalogInput) -> list[AnalyticResult]:
    from xray.modules.observations import service as observations

    env = env_of(ctx)
    con = env.duck()
    items = observations.datasets(con, None, [req.data_class.value] if req.data_class else None)
    notes: list[str] = []
    if req.data_class and not items:
        # A class the snapshot has no dataset of is an answer, not a tool error: the catalogue says so and lists the
        # classes it has, so the model can tell the user what exists instead of stopping on an error row.
        asked = DATA_CLASS_LABELS_UZ.get(req.data_class.value, req.data_class.value)
        notes.append(
            f"«{asked}» sinfidagi to‘plam joriy snapshotda yo‘q; mavjud sinflardagi to‘plamlar ko‘rsatildi."
        )
        items = observations.datasets(con, None, None)
    built_at = _snapshot_built_at(con)
    needle = req.query.strip().casefold()
    by_class: dict[str, list[Any]] = {}
    for item in items:
        by_class.setdefault(item.data_class.value, []).append(item)
    results: list[AnalyticResult] = []
    for data_class, group in sorted(by_class.items()):
        dataset_rows = []
        product_rows: list[list[Any]] = []
        matched = 0
        for d in group:
            dataset_rows.append(
                [
                    d.dataset_id,
                    d.label,
                    d.market_type,
                    d.entity_level,
                    d.geography,
                    d.freq,
                    ", ".join(p.price_type for p in d.price_types),
                    d.price_unit_label,
                    d.coverage_start.isoformat() if d.coverage_start else None,
                    d.coverage_end.isoformat() if d.coverage_end else None,
                    len(d.product_keys),
                    d.source_url,
                ]
            )
            for p in d.product_keys:
                haystack = f"{p.product_key} {p.label} {p.spec_label or ''}".casefold()
                if needle and needle not in haystack:
                    continue
                matched += 1
                if len(product_rows) < 60:
                    product_rows.append([d.dataset_id, p.product_key, p.label, p.spec_label])
        label = DATA_CLASS_LABELS_UZ.get(data_class, data_class)
        results.append(
            AnalyticResult(
                kind="analyst.dataset_catalog",
                title_uz=f"Ma’lumot to‘plamlari: {label}",
                context=DataContext(
                    dataset_id=f"catalog:{data_class}",
                    dataset_label=f"Snapshotdagi to‘plamlar ({label})",
                    provenance=Provenance(data_class),
                    snapshot_id=env.snapshot_id,
                    as_of=built_at,
                ),
                params=req.model_dump(mode="json"),
                eligibility=Eligibility(eligible=True),
                quality=QualityReport(limitations=list(notes)),
                tables=[
                    table(
                        "datasets",
                        f"To‘plamlar ({label})",
                        [
                            column("dataset_id", "string", "To‘plam", "identifier"),
                            column("label", "string", "Nomi", "dimension"),
                            column("market_type", "string", "Bozor turi", "dimension"),
                            column("entity_level", "string", "Daraja", "dimension"),
                            column("geography", "string", "Hudud darajasi", "dimension"),
                            column("freq", "string", "Chastota", "dimension"),
                            column("price_types", "string", "Narx turlari", "annotation"),
                            column("unit", "string", "Birlik", "annotation"),
                            column("coverage_start", "date", "Boshlanishi", "dimension"),
                            column("coverage_end", "date", "Tugashi", "dimension"),
                            column("product_count", "integer", "Mahsulot kalitlari", "measure", "kalit"),
                            column("source_url", "string", "Manba", "annotation"),
                        ],
                        dataset_rows,
                    ),
                    table(
                        "products",
                        f"Mahsulot kalitlari ({label})",
                        [
                            column("dataset_id", "string", "To‘plam", "identifier"),
                            column("product_key", "string", "Mahsulot kaliti", "identifier"),
                            column("label", "string", "Mahsulot", "dimension"),
                            column("spec_label", "string", "Spetsifikatsiya", "annotation"),
                        ],
                        product_rows,
                        matched,
                    ),
                ],
                facts=[
                    Fact(name="datasets", label_uz="To‘plamlar", value=len(group), unit="to‘plam"),
                    Fact(
                        name="products_matched",
                        label_uz="Mos mahsulot kalitlari",
                        value=matched,
                        unit="kalit",
                    ),
                ],
                method=MethodInfo(
                    method_id="analyst.dataset_catalog",
                    version=CATALOG_VERSION,
                    description_uz="Joriy snapshotdagi kuzatuv to‘plamlari (observations.datasets), sinf bo‘yicha.",
                ),
                source_refs=[
                    SourceRef(
                        dataset_id=d.dataset_id,
                        provenance=Provenance(data_class),
                        snapshot_id=env.snapshot_id,
                        table="obs.price_observations",
                        period_start=d.coverage_start,
                        period_end=d.coverage_end,
                    )
                    for d in group
                ],
                computed_at=utcnow(),
            )
        )
    if not results:
        raise ToolUnavailable("Joriy snapshotda bu shartga mos kuzatuv to‘plami yo‘q.")
    return results


@snapshot_only
def _has_observations(ctx: ToolContext) -> bool:
    try:
        con = env_of(ctx).duck()
        return bool(con.execute("SELECT count(*) FROM obs.price_observations").fetchone()[0])  # type: ignore[index]
    except Exception:  # noqa: BLE001 - no snapshot, no table: the tool is not offered
        return False


@snapshot_only
def _has_factors(ctx: ToolContext) -> bool:
    try:
        con = env_of(ctx).duck()
        return bool(con.execute("SELECT count(*) FROM obs.factor_observations").fetchone()[0])  # type: ignore[index]
    except Exception:  # noqa: BLE001
        return False


@snapshot_only
def _has_deals(ctx: ToolContext) -> bool:
    try:
        con = env_of(ctx).duck()
        return bool(con.execute("SELECT count(*) FROM norm.deals").fetchone()[0])  # type: ignore[index]
    except Exception:  # noqa: BLE001
        return False


def _observed_series(ctx: ToolContext, req: ObservationSeriesRequest) -> AnalyticResult:
    from xray.modules.observations import service as observations

    env = env_of(ctx)
    return observations.series(env.duck(), env.snapshot_id or "", req)


def _factor_series(ctx: ToolContext, req: FactorSeriesRequest) -> AnalyticResult:
    from xray.modules.observations import service as observations

    env = env_of(ctx)
    return observations.factors(env.duck(), env.snapshot_id or "", req)


# ---------------------------------------------------------------------------------------------- surveillance


@snapshot_only
def _surveillance_available(ctx: ToolContext) -> bool:
    fn = _module_function("surveillance.service", "datasets")
    if fn is None:
        return False
    try:
        return bool(fn(env_of(ctx).duck()))
    except Exception:  # noqa: BLE001
        return False


def _rules_and_rates(conn: Connection) -> tuple[Any, Any]:
    from xray.modules.surveillance.rules import apply_requirements, load_active_rules, load_base_rates

    return apply_requirements(conn, load_active_rules(conn)), load_base_rates(conn)


def _dec(value: Any) -> str | None:
    return None if value is None else format(value, "f") if not isinstance(value, str) else value


def _monitoring(ctx: ToolContext, req: MonitoringInput) -> AnalyticResult:
    from xray.contracts.surveillance import MatrixRequest
    from xray.modules.surveillance import service as surveillance

    env = env_of(ctx)
    con = env.duck()
    with env.pg() as conn:
        rules, rates = _rules_and_rates(conn)
    matrix_req = MatrixRequest.model_validate(
        req.model_dump(exclude_unset=True, exclude={"limit"}) | {"limit": req.limit}
    )
    resp = surveillance.matrix(con, env.snapshot_id or "", matrix_req, rules, rates)
    unit = resp.rows[0].price_unit_label if resp.rows else None
    rows = []
    for r in resp.rows:
        episode = r.current_episode
        rows.append(
            [
                r.series_key,
                r.entity_id,
                r.entity_label,
                getattr(r, "region_label", None),
                r.product_key,
                r.spec_label,
                r.price_type,
                _dec(r.last_price),
                r.last_change_pct,
                r.consecutive_increases,
                r.period_change_pct,
                r.episodes_in_window,
                episode.start_date.isoformat() if episode else None,
                episode.cumulative_pct if episode else None,
                episode.status if episode else None,
            ]
        )
    dates = resp.dates
    applied_mode = getattr(resp, "mode", req.mode)
    return AnalyticResult(
        kind="surveillance.matrix_summary",
        title_uz="UZEX kunlik kuzatuvi: qatorlar holati",
        context=resp.context,
        params={**req.model_dump(mode="json"), "mode_applied": applied_mode},
        eligibility=Eligibility(
            eligible=bool(rows), reasons=[] if rows else ["Tanlangan oynada kuzatuv qatori yo‘q."]
        ),
        tables=[
            table(
                "series_summary",
                "Korxona qatorlari: oxirgi narx, o‘zgarish va epizodlar",
                [
                    column("series_key", "string", "Qator", "identifier"),
                    column("entity_id", "string", "Korxona kodi", "identifier"),
                    column("entity_label", "string", "Korxona", "dimension"),
                    column("region_label", "string", "Hudud", "dimension"),
                    column("product_key", "string", "Mahsulot kaliti", "identifier"),
                    column("spec_label", "string", "Spetsifikatsiya", "dimension"),
                    column("price_type", "string", "Narx turi", "dimension"),
                    column(
                        "last_price",
                        "decimal",
                        "Oxirgi narx",
                        "measure",
                        unit,
                        "UZS" if unit and "so" in unit else None,
                    ),
                    column("last_change_pct", "number", "Oxirgi o‘zgarish", "measure", "%"),
                    column("consecutive_increases", "integer", "Ketma-ket o‘sishlar", "measure", "kun"),
                    column("period_change_pct", "number", "Oynadagi o‘zgarish", "measure", "%"),
                    column("episodes_in_window", "integer", "Epizodlar", "measure", "epizod"),
                    column("episode_start", "date", "Joriy epizod boshlanishi", "annotation"),
                    column("episode_cumulative_pct", "number", "Joriy epizod jami o‘sishi", "measure", "%"),
                    column("episode_status", "string", "Epizod holati", "annotation"),
                ],
                rows,
                resp.total_rows,
            )
        ],
        facts=[
            Fact(name="series_total", label_uz="Qatorlar", value=resp.total_rows, unit="qator"),
            Fact(
                name="trading_days",
                label_uz="Savdo kunlari",
                value=sum(1 for v in resp.calendar.values() if v),
                unit="kun",
            ),
            Fact(
                name="window_start",
                label_uz="Oyna boshlanishi",
                value=dates[0].isoformat() if dates else None,
            ),
            Fact(name="window_end", label_uz="Oyna tugashi", value=dates[-1].isoformat() if dates else None),
        ],
        quality=QualityReport(limitations=list(resp.limitations)),
        method=MethodInfo(
            method_id="surveillance.matrix",
            version=",".join(f"{r.rule_id}:{r.version}" for r in resp.rules) or "1",
            description_uz="Kunlik narx matritsasi: kuzatilgan savdo kunlari, ketma-ket o‘sishlar va epizodlar.",
            parameters={"mode": applied_mode, "min_move_pct": getattr(resp, "min_move_pct", None)},
        ),
        source_refs=[
            SourceRef(
                dataset_id=resp.context.dataset_id,
                provenance=resp.context.provenance,
                snapshot_id=env.snapshot_id,
                table="obs.price_observations",
                period_start=dates[0] if dates else None,
                period_end=dates[-1] if dates else None,
                filters={k: v for k, v in req.model_dump(mode="json").items() if v not in (None, [], "")},
                method_id="surveillance.matrix",
            )
        ],
        computed_at=utcnow(),
    )


def _enterprise(ctx: ToolContext, req: EnterpriseInput) -> AnalyticResult:
    from xray.modules.surveillance import service as surveillance

    env = env_of(ctx)
    con = env.duck()
    with env.pg() as conn:
        rules, rates = _rules_and_rates(conn)
    resp = surveillance.enterprise_series(
        con,
        env.snapshot_id or "",
        req.dataset_id,
        req.entity_id,
        req.product_key,
        req.price_type,
        rules,
        rates,
    )
    unit = resp.price_unit_label
    rows = []
    ids: list[str] = []
    for p in resp.points:
        rows.append(
            [
                p.date.isoformat(),
                str(p.status),
                _dec(p.price),
                p.change_pct,
                _dec(p.change_abs),
                ", ".join(str(f) for f in p.flags) or None,
            ]
        )
        ids.extend(p.observation_ids)
    observed = [r for r in rows if r[2] is not None]
    return AnalyticResult(
        kind="surveillance.enterprise_series",
        title_uz=f"Korxona narx qatori: {resp.entity_label}",
        context=resp.context,
        params=req.model_dump(mode="json"),
        eligibility=Eligibility(
            eligible=bool(observed), reasons=[] if observed else ["Qatorda kuzatilgan narx yo‘q."]
        ),
        tables=[
            table(
                "points",
                f"{resp.entity_label} · {resp.spec_label} · {resp.price_type}",
                [
                    column("date", "date", "Sana", "dimension"),
                    column("status", "string", "Holat", "annotation"),
                    column(
                        "price", "decimal", "Narx", "measure", unit, "UZS" if unit and "so" in unit else None
                    ),
                    column("change_pct", "number", "O‘zgarish", "measure", "%"),
                    column("change_abs", "decimal", "O‘zgarish (mutlaq)", "measure", unit),
                    column("flags", "string", "Belgilar", "annotation"),
                ],
                rows,
            )
        ],
        facts=[
            Fact(name="observed_days", label_uz="Kuzatilgan kunlar", value=len(observed), unit="kun"),
            Fact(name="entity_label", label_uz="Korxona", value=resp.entity_label),
        ],
        method=MethodInfo(
            method_id="surveillance.enterprise_series",
            version="1",
            description_uz="Bitta korxona qatori: har savdo kuni narxi va oldingi kuzatilgan kunga nisbatan o‘zgarish.",
        ),
        source_refs=[
            SourceRef(
                dataset_id=resp.context.dataset_id,
                provenance=resp.context.provenance,
                snapshot_id=env.snapshot_id,
                table="obs.price_observations",
                observation_ids=ids[:500],
                observation_count=len(ids),
                period_start=resp.points[0].date if resp.points else None,
                period_end=resp.points[-1].date if resp.points else None,
                filters=req.model_dump(mode="json", exclude_none=True),
                method_id="surveillance.enterprise_series",
            )
        ],
        computed_at=utcnow(),
    )


def _surveillance_context(con: Any, dataset_id: str, snapshot_id: str | None) -> DataContext:
    from xray.modules.surveillance import data
    from xray.modules.surveillance import service as surveillance

    return surveillance.data_context(data.require_dataset(con, dataset_id), snapshot_id)


def _episodes(ctx: ToolContext, req: EpisodesInput) -> AnalyticResult:
    from xray.contracts.surveillance import EpisodeQuery
    from xray.modules.surveillance import store

    env = env_of(ctx)
    context = _surveillance_context(env.duck(), req.dataset_id, env.snapshot_id)
    with env.pg() as conn:
        run_id = store.latest_run_id(conn, req.dataset_id, env.snapshot_id or "")
        page = store.episodes_page(conn, run_id, EpisodeQuery.model_validate(req.model_dump()))
    rows = [
        [
            e.episode_key,
            e.entity_id,
            e.entity_label,
            e.product_key,
            e.price_type,
            e.mode,
            e.start_date.isoformat(),
            e.end_date.isoformat(),
            _dec(e.before_price),
            _dec(e.end_price),
            e.cumulative_pct,
            e.increases,
            e.observed_days,
            e.missing_trading_days,
            e.status,
            e.rule_version,
        ]
        for e in page.items
    ]
    ids = [i for e in page.items for i in e.observation_ids]
    reasons = []
    if run_id is None:
        reasons.append("Bu to‘plam uchun epizodlar hali hisoblanmagan (kuzatuv hisobi yo‘q).")
    return AnalyticResult(
        kind="surveillance.episodes",
        title_uz="Narx o‘sish epizodlari",
        context=context,
        params=req.model_dump(mode="json"),
        eligibility=Eligibility(eligible=run_id is not None, reasons=reasons),
        tables=[
            table(
                "episodes",
                "Narx o‘sish epizodlari (oxirgi hisob)",
                [
                    column("episode_key", "string", "Epizod", "identifier"),
                    column("entity_id", "string", "Korxona kodi", "identifier"),
                    column("entity_label", "string", "Korxona", "dimension"),
                    column("product_key", "string", "Mahsulot kaliti", "identifier"),
                    column("price_type", "string", "Narx turi", "dimension"),
                    column("mode", "string", "Rejim", "annotation"),
                    column("start_date", "date", "Boshlanishi", "dimension"),
                    column("end_date", "date", "Tugashi", "dimension"),
                    column("before_price", "decimal", "Oldingi narx", "measure"),
                    column("end_price", "decimal", "Oxirgi narx", "measure"),
                    column("cumulative_pct", "number", "Jami o‘sish", "measure", "%"),
                    column("increases", "integer", "O‘sishlar", "measure", "kun"),
                    column("observed_days", "integer", "Kuzatilgan kunlar", "measure", "kun"),
                    column(
                        "missing_trading_days", "integer", "Yetishmayotgan savdo kunlari", "measure", "kun"
                    ),
                    column("status", "string", "Holat", "annotation"),
                    column("rule_version", "string", "Qoida versiyasi", "annotation"),
                ],
                rows,
                page.total if page.total is not None else len(rows),
            )
        ],
        facts=[Fact(name="episodes_total", label_uz="Epizodlar", value=page.total or 0, unit="epizod")],
        method=MethodInfo(
            method_id="surveillance.episodes",
            version="1",
            description_uz="Saqlangan oxirgi kuzatuv hisobidagi narx o‘sish epizodlari (qoida versiyasi bilan).",
        ),
        source_refs=[
            SourceRef(
                dataset_id=context.dataset_id,
                provenance=context.provenance,
                snapshot_id=env.snapshot_id,
                table="ana.price_episodes",
                observation_ids=ids[:500],
                observation_count=len(ids),
                filters=req.model_dump(mode="json", exclude_none=True),
                method_id="surveillance.episodes",
            )
        ],
        computed_at=utcnow(),
    )


def _signals(ctx: ToolContext, req: SignalsInput) -> AnalyticResult:
    from xray.contracts.surveillance import SignalQuery
    from xray.modules.surveillance import store

    env = env_of(ctx)
    context = _surveillance_context(env.duck(), req.dataset_id, env.snapshot_id)
    with env.pg() as conn:
        run_id = store.latest_run_id(conn, req.dataset_id, env.snapshot_id or "")
        page = store.signals_page(conn, run_id, SignalQuery.model_validate(req.model_dump()))
    rows = [
        [
            s.id,
            s.kind,
            s.title,
            s.entity_label,
            s.product_key,
            s.start_date.isoformat(),
            s.end_date.isoformat(),
            s.priority_tier,
            s.method,
            s.rule_version,
            s.recommendation_uz,
        ]
        for s in page.items
    ]
    ids = [i for s in page.items for i in s.evidence_observation_ids]
    return AnalyticResult(
        kind="surveillance.signals",
        title_uz="Kuzatuv signallari",
        context=context,
        params=req.model_dump(mode="json"),
        eligibility=Eligibility(
            eligible=run_id is not None,
            reasons=[] if run_id is not None else ["Bu to‘plam uchun signallar hali hisoblanmagan."],
        ),
        tables=[
            table(
                "signals",
                "Kuzatuv signallari (tahlilchi uchun yo‘nalish, qoidabuzarlik xulosasi emas)",
                [
                    column("signal_id", "string", "Signal", "identifier"),
                    column("kind", "string", "Turi", "dimension"),
                    column("title", "string", "Sarlavha", "annotation"),
                    column("entity_label", "string", "Korxona", "dimension"),
                    column("product_key", "string", "Mahsulot kaliti", "identifier"),
                    column("start_date", "date", "Boshlanishi", "dimension"),
                    column("end_date", "date", "Tugashi", "dimension"),
                    column("priority_tier", "string", "Ustuvorlik darajasi", "annotation"),
                    column("method", "string", "Usul", "annotation"),
                    column("rule_version", "string", "Qoida versiyasi", "annotation"),
                    column("recommendation", "string", "Tavsiya", "annotation"),
                ],
                rows,
                page.total if page.total is not None else len(rows),
            )
        ],
        facts=[Fact(name="signals_total", label_uz="Signallar", value=page.total or 0, unit="signal")],
        quality=QualityReport(
            limitations=[
                "Signal — tahlilchi uchun yo‘nalish; qoidabuzarlik yoki til biriktirish isboti emas."
            ]
        ),
        method=MethodInfo(
            method_id="surveillance.signals",
            version="1",
            description_uz="Saqlangan oxirgi kuzatuv hisobining signallari; ustuvorlik darajasi ehtimol emas.",
        ),
        source_refs=[
            SourceRef(
                dataset_id=context.dataset_id,
                provenance=context.provenance,
                snapshot_id=env.snapshot_id,
                table="ana.signals",
                observation_ids=ids[:500],
                observation_count=len(ids),
                filters=req.model_dump(mode="json", exclude_none=True),
                method_id="surveillance.signals",
            )
        ],
        computed_at=utcnow(),
    )


# ---------------------------------------------------------------------------------------------- regulatory


def _regulatory_available(ctx: ToolContext) -> bool:
    fn = _module_function("regulatory.service", "list_entries")
    if fn is None:
        return False
    try:
        with env_of(ctx).pg() as conn:
            return bool(fn(conn, None, None, {}))
    except Exception:  # noqa: BLE001
        return False


def _registry(ctx: ToolContext, req: RegistryInput) -> AnalyticResult:
    from xray.modules.regulatory import service as regulatory

    env = env_of(ctx)
    with env.pg() as conn:
        entries = regulatory.list_entries(conn, req.registry_id, None, {})
    needle = req.query.strip().casefold()
    rows = []
    for e in entries:
        names = " ".join(n for n in (e.official_name, e.name_uz, e.name_ru, e.name_uzc) if n)
        if needle and needle not in names.casefold():
            continue
        rows.append(
            [
                e.registry_id,
                e.position,
                e.name_uz or e.official_name,
                e.official_name,
                e.applicability,
                ", ".join(e.units),
                e.status,
                e.effective_from.isoformat() if e.effective_from else None,
                e.document_slug,
                ", ".join(e.product_ids) or None,
            ]
        )
    return AnalyticResult(
        kind="regulatory.registry",
        title_uz="Normativ mahsulot reyestri",
        context=DataContext(
            dataset_id=f"regulatory:{req.registry_id or 'all'}",
            dataset_label="Normativ reyestrlar (lex.uz matni)",
            provenance=Provenance.observed_public,
            snapshot_id=env.snapshot_id,
        ),
        params=req.model_dump(mode="json"),
        eligibility=Eligibility(
            eligible=bool(rows), reasons=[] if rows else ["Mos reyestr yozuvi topilmadi."]
        ),
        tables=[
            table(
                "entries",
                "Amaldagi reyestr yozuvlari",
                [
                    column("registry_id", "string", "Reyestr", "dimension"),
                    column("position", "string", "Pozitsiya", "identifier"),
                    column("name", "string", "Nomi", "dimension"),
                    column("official_name", "string", "Rasmiy nomi", "annotation"),
                    column("applicability", "string", "Qo‘llanishi", "dimension"),
                    column("units", "string", "Birliklar", "annotation"),
                    column("status", "string", "Holati", "annotation"),
                    column("effective_from", "date", "Kuchga kirgan", "dimension"),
                    column("document_slug", "string", "Hujjat", "identifier"),
                    column("product_ids", "string", "Tahliliy mahsulotlar", "identifier"),
                ],
                rows,
            )
        ],
        facts=[Fact(name="entries", label_uz="Yozuvlar", value=len(rows), unit="yozuv")],
        method=MethodInfo(
            method_id="regulatory.list_entries",
            version="1",
            description_uz="Saqlangan lex.uz matnidan olingan amaldagi reyestr yozuvlari.",
        ),
        source_refs=[
            SourceRef(
                dataset_id=f"regulatory:{req.registry_id or 'all'}",
                provenance=Provenance.observed_public,
                table="reg.entries",
                observation_count=len(rows),
                filters=req.model_dump(mode="json", exclude_none=True),
                method_id="regulatory.list_entries",
            )
        ],
        computed_at=utcnow(),
    )


# ---------------------------------------------------------------------------------------------- screening


def _screening(name: str) -> Callable[[ToolContext, Any], AnalyticResult]:
    def run(ctx: ToolContext, req: Any) -> AnalyticResult:
        fn = resolve_service(name)
        if fn is None:
            raise ToolUnavailable(f"service {name} is not implemented")
        env = env_of(ctx)
        return cast(AnalyticResult, fn(env.analytics(ctx), req))

    return run


# ------------------------------------------------------------------------------------------- local markets
# The district services of explanation.local_markets, read-only over the run's snapshot: what each returns is the
# service's own result (kinds local_markets.*), so the analyst shows exactly what /explanation shows.


@snapshot_only
def _has_districts(ctx: ToolContext) -> bool:
    try:
        con = env_of(ctx).duck()
        found = con.execute(
            "SELECT count(*) FROM obs.price_observations WHERE district IS NOT NULL AND eligible"
        ).fetchone()
        return bool(found and found[0])
    except Exception:  # noqa: BLE001 - no snapshot, no table: the tool is not offered
        return False


def _markets(ctx: ToolContext, req: MarketsInput) -> AnalyticResult:
    from xray.contracts.dna import MarketsQuery
    from xray.modules.explanation.local_markets import geographic_markets

    return geographic_markets(env_of(ctx).analytics(ctx), MarketsQuery.model_validate(req.model_dump()))


def _district_compare(ctx: ToolContext, req: DistrictCompareInput) -> AnalyticResult:
    from xray.contracts.dna import CompetitorsQuery
    from xray.modules.explanation.local_markets import district_competitors

    query = CompetitorsQuery.model_validate(req.model_dump(exclude={"market_id"}))
    return district_competitors(env_of(ctx).analytics(ctx), req.market_id, query)


def _district_observations(ctx: ToolContext, req: DistrictObservationsInput) -> AnalyticResult:
    from xray.contracts.dna import DistrictObservationsQuery
    from xray.modules.explanation.local_markets import district_observations

    return district_observations(
        env_of(ctx).analytics(ctx), DistrictObservationsQuery.model_validate(req.model_dump())
    )


def _explain(ctx: ToolContext, req: ExplainInput) -> AnalyticResult:
    """The engine directly, never service.create: the analyst's explanation is computed and not stored."""
    from xray.contracts.dna import ExplanationRequest
    from xray.modules.analyst.explanation_result import explanation_result
    from xray.modules.explanation.engine import explain

    out = explain(env_of(ctx).analytics(ctx), ExplanationRequest.model_validate(req.model_dump())).out
    return explanation_result(out, req.model_dump(mode="json"))


def _decision_history(ctx: ToolContext, req: DecisionHistoryInput) -> AnalyticResult:
    from xray.contracts.dna import DecisionHistoryQuery
    from xray.modules.analyst.dna_result import decision_history_result
    from xray.modules.market_dna.history import decision_history

    out = decision_history(env_of(ctx).analytics(ctx), DecisionHistoryQuery.model_validate(req.model_dump()))
    return decision_history_result(out, req.model_dump(mode="json"))


def _has_dna_profiles(ctx: ToolContext) -> bool:
    from xray.modules.market_dna import service

    try:
        with env_of(ctx).pg() as conn:
            page = service.list_profiles(
                conn,
                entity_id=None,
                product_key=None,
                dataset_id=None,
                price_type=None,
                latest=True,
                limit=1,
                offset=0,
            )
        return bool(page.total)
    except Exception:  # noqa: BLE001
        return False


def _dna_profiles(ctx: ToolContext, req: DnaProfileInput) -> list[AnalyticResult]:
    """The unit's latest stored profiles, one result each (one price series and one data class per profile)."""
    from xray.modules.analyst.dna_result import profile_result
    from xray.modules.market_dna import service

    env = env_of(ctx)
    with env.pg() as conn:
        profiles = service.entity_profiles(conn, req.entity_id, req.dataset_id)
    if req.product_key:
        profiles = [p for p in profiles if p.product_key == req.product_key]
    if not profiles:
        raise ToolUnavailable(f"«{req.entity_id}» uchun saqlangan DNA profili yo‘q.")
    if len(profiles) > MAX_PROFILE_RESULTS:
        raise ToolUnavailable(
            f"«{req.entity_id}» uchun {len(profiles)} ta profil bor; product_key yoki dataset_id bilan toraytiring."
        )
    return [profile_result(p, env.snapshot_id) for p in profiles]


def _local_markets_resolve() -> bool:
    return all(
        _module_function("explanation.local_markets", name) is not None
        for name in ("geographic_markets", "district_competitors", "district_observations")
    )


# ---------------------------------------------------------------------------------------------- simulation


def _uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as exc:
        raise ToolUnavailable(f"run id is not a UUID: {value}") from exc


def _sim_available(ctx: ToolContext) -> bool:
    if _module_function("simulation.runs", "list_runs") is None:
        return False
    try:
        with env_of(ctx).pg() as conn:
            return bool(
                conn.execute(text("SELECT count(*) FROM sim.runs WHERE status = 'succeeded'")).scalar()
            )
    except Exception:  # noqa: BLE001
        return False


def _sim_runs(ctx: ToolContext, req: SimRunsInput) -> AnalyticResult:
    from xray.modules.simulation import runs

    env = env_of(ctx)
    with env.pg() as conn:
        items, total = runs.list_runs(conn, scenario_id=None, job_id=None, limit=req.limit, offset=0)
    rows = [
        [
            r.id,
            r.scenario_id,
            r.role,
            r.paired_run_id,
            r.status,
            r.created_at,
            r.finished_at,
        ]
        for r in items
    ]
    return AnalyticResult(
        kind="simulation.runs",
        title_uz="Simulyatsiya hisoblari",
        context=DataContext(
            dataset_id="simulation_runs",
            dataset_label="Bozor simulyatsiyasi hisoblari",
            provenance=Provenance.simulation_output,
        ),
        params=req.model_dump(mode="json"),
        eligibility=Eligibility(eligible=bool(rows), reasons=[] if rows else ["Simulyatsiya hisobi yo‘q."]),
        tables=[
            table(
                "runs",
                "Simulyatsiya hisoblari (model natijasi, kuzatuv emas)",
                [
                    column("run_id", "string", "Hisob", "identifier"),
                    column("scenario_id", "string", "Ssenariy", "identifier"),
                    column("role", "string", "Roli", "dimension"),
                    column("paired_run_id", "string", "Juft hisob", "identifier"),
                    column("status", "string", "Holati", "annotation"),
                    column("created_at", "datetime", "Yaratilgan", "dimension"),
                    column("finished_at", "datetime", "Tugagan", "annotation"),
                ],
                rows,
                total,
            )
        ],
        facts=[Fact(name="runs_total", label_uz="Hisoblar", value=total, unit="hisob")],
        method=MethodInfo(
            method_id="simulation.list_runs", version="1", description_uz="Saqlangan simulyatsiya hisoblari."
        ),
        source_refs=[
            SourceRef(
                dataset_id="simulation_runs",
                provenance=Provenance.simulation_output,
                table="sim.runs",
                observation_count=total,
            )
        ],
        computed_at=utcnow(),
    )


def _sim_results(ctx: ToolContext, req: SimResultsInput) -> AnalyticResult:
    from xray.modules.simulation import runs
    from xray.modules.simulation.results import ResultsQuery, run_results

    with env_of(ctx).pg() as conn:
        row = runs.get_run_row(conn, _uuid(req.run_id))
    return run_results(row, ResultsQuery(product_key=req.product_key, freq=req.freq))


def _sim_compare(ctx: ToolContext, req: SimCompareInput) -> AnalyticResult:
    from xray.modules.simulation import runs
    from xray.modules.simulation.results import CompareRequest, compare_runs

    with env_of(ctx).pg() as conn:
        base, scen = runs.runs_for_compare(conn, _uuid(req.baseline_run_id), _uuid(req.scenario_run_id))
    return compare_runs(base, scen, CompareRequest.model_validate(req.model_dump()))


@snapshot_only
def _has_scenario_base(ctx: ToolContext) -> bool:
    """Per-seller observed prices of a type the conditional price scenario takes."""
    try:
        con = env_of(ctx).duck()
        found = con.execute(
            "SELECT count(*) FROM obs.price_observations WHERE eligible AND entity_id IS NOT NULL"
            " AND price_type IN ('range_min', 'range_max', 'retail_shelf')"
        ).fetchone()
        return bool(found and found[0])
    except Exception:  # noqa: BLE001
        return False


def _price_scenario(ctx: ToolContext, req: Any) -> AnalyticResult:
    from xray.modules.simulation.price_scenario import price_scenario

    env = env_of(ctx)
    with env.pg() as conn:  # the active parameter set (import share) is read, nothing is written
        return price_scenario(env.analytics(ctx), conn, req)


def _consumer_impact(ctx: ToolContext, req: ConsumerImpactInput) -> AnalyticResult:
    from xray.modules.simulation import runs
    from xray.modules.simulation.impact import ImpactQuery, consumer_impact

    with env_of(ctx).pg() as conn:
        scenario, baseline = runs.pair_rows(conn, _uuid(req.scenario_run_id))
    if scenario["status"] != "succeeded" or (baseline is not None and baseline["status"] != "succeeded"):
        baseline = None
    return consumer_impact(
        scenario,
        baseline,
        ImpactQuery(product_key=req.product_key, region_id=req.region_id, group_by=req.group_by),
    )


# ---------------------------------------------------------------------------------------------- registry


def _spec(
    name: str,
    purpose: str,
    label_uz: str,
    input_model: type[StrictModel],
    run: Callable[[ToolContext, Any], ToolOutput],
    permission: str,
    *,
    available: Callable[[ToolContext], bool],
    deep_stage: str | None,
    resolves: Callable[[], bool] = lambda: True,
    timeout_s: float = 20.0,
) -> tuple[ToolSpec[Any], Callable[[], bool]]:
    spec: ToolSpec[Any] = ToolSpec(
        name=name,
        purpose=purpose,
        label_uz=label_uz,
        input_model=input_model,
        permission=permission,
        dataset_scope=frozenset(),
        # A tool may return one result per data class (requested contract change: ToolSpec.run -> list).
        run=cast(Callable[[ToolContext, Any], AnalyticResult], run),
        available=available,
        timeout_s=timeout_s,
        deep_stage=deep_stage,
    )
    return spec, resolves


SYNTHETIC_NOTE = (
    "It reads the organizer's sample registry: data class synthetic_evaluation, labelled «Sintetik baholash — "
    "tashkilotchi namunasi» (the organizer's synthetic sample of exchange deals). Its prices are never market or "
    "retail prices; say so whenever you use it."
)


def _price_scenario_input() -> type[StrictModel]:
    from xray.modules.simulation.price_scenario import PriceScenarioRequest

    return PriceScenarioRequest


# Tools whose results depend only on their validated arguments and the snapshot file: DuckDB reads, no Postgres, no
# user, no clock beyond computed_at. Their outputs are reused across runs on the same snapshot version (cache.py).
# Not here: surveillance (rules and rates in Postgres), regulatory registry, simulations, DNA profiles, the price
# scenario (active parameter set in Postgres), price synchronization (verified ownership links in Postgres decide
# which sellers count as independent). test_analyst_tools_read fails any listed tool that opens a Postgres connection.
SNAPSHOT_PURE_TOOLS = frozenset(
    {
        "list_available_datasets",
        "get_observed_price_series",
        "get_economic_factor_series",
        "detect_price_anomalies",
        "detect_structural_changes",
        "list_geographic_markets",
        "compare_district_prices",
        "get_district_price_observations",
        "explain_price_change",
        "get_price_decision_history",
    }
)


def all_tools() -> list[tuple[ToolSpec[Any], Callable[[], bool]]]:
    """Every tool the analyst knows, with a check that its service resolves. Order = priority for strict mode."""
    return [
        _spec(
            "list_available_datasets",
            "Lists the datasets in the current snapshot, one result per data class, and the product keys that match "
            "an optional name query. Use it first to find dataset_id, product_key, price types, frequency, units and "
            "coverage before any series request.",
            "Mavjud ma’lumot to‘plamlari aniqlanmoqda",
            DatasetCatalogInput,
            _catalog,
            "market.read",
            available=_has_observations,
            deep_stage="scope_coverage",
            resolves=lambda: _module_function("observations.service", "datasets") is not None,
        ),
        _spec(
            "get_observed_price_series",
            "One observed price series: one dataset, product_key, price type and frequency, with every period of the "
            "window (null price = no observation, never 'unchanged'). price_type 'range' returns value_min and "
            "value_max, the source's min and max, which are never averaged. Units come from the source.",
            "Tarixiy kuzatuvlar olinmoqda",
            ObservationSeriesRequest,
            _observed_series,
            "market.read",
            available=_has_observations,
            deep_stage="primary_calculation",
            resolves=lambda: _module_function("observations.service", "series") is not None,
        ),
        _spec(
            "get_economic_factor_series",
            "An economic factor series: factor_id 'usd_uzs' (CBU official USD/UZS rate) or 'cbu_base_rate' (CBU "
            "base rate, % per year). Use it to test exchange-rate or monetary explanations of a price move.",
            "Iqtisodiy omillar tekshirilmoqda",
            FactorSeriesRequest,
            _factor_series,
            "market.read",
            available=_has_factors,
            deep_stage="alternatives_context",
            resolves=lambda: _module_function("observations.service", "factors") is not None,
        ),
        _spec(
            "get_uzex_daily_monitoring",
            "Daily surveillance of exchange price series (uzex.uz monitoring): per enterprise series the last price, "
            "the last daily change, consecutive increases, the change over the window and price-increase episodes. "
            "mode strict|lenient|net sets how episodes are counted.",
            "Kunlik narx matritsasi hisoblanmoqda",
            MonitoringInput,
            _monitoring,
            "market.read",
            available=_surveillance_available,
            deep_stage="primary_calculation",
            resolves=lambda: _module_function("surveillance.service", "matrix") is not None,
        ),
        _spec(
            "get_enterprise_price_history",
            "The daily price series of one enterprise (entity_id from get_uzex_daily_monitoring) with each day's "
            "status, price and change against the previous observed trading day.",
            "Korxona narx qatori olinmoqda",
            EnterpriseInput,
            _enterprise,
            "market.read",
            available=_surveillance_available,
            deep_stage="primary_calculation",
            resolves=lambda: _module_function("surveillance.service", "enterprise_series") is not None,
        ),
        _spec(
            "get_price_increase_episodes",
            "Stored price-increase episodes of the latest surveillance run for a dataset (start, end, cumulative "
            "increase, missing trading days, rule version).",
            "Narx o‘sish epizodlari olinmoqda",
            EpisodesInput,
            _episodes,
            "market.read",
            available=_surveillance_available,
            deep_stage="primary_calculation",
            resolves=lambda: _module_function("surveillance.store", "episodes_page") is not None,
        ),
        _spec(
            "get_monitoring_signals",
            "Monitoring signals of the latest surveillance run (sudden, persistent, sharp swing per Nizom point 3 of "
            "resolution 716, ...). A signal is a lead for an analyst, never a finding of a violation; the priority "
            "tier is a rank, not a probability.",
            "Kuzatuv signallari olinmoqda",
            SignalsInput,
            _signals,
            "signals.read",
            available=_surveillance_available,
            deep_stage="primary_calculation",
            resolves=lambda: _module_function("surveillance.store", "signals_page") is not None,
        ),
        _spec(
            "get_regulatory_product_registry",
            "Entries in force of the regulatory registries from stored lex.uz text: exchange_listed (PQ-3386 annex) "
            "and essential_goods (Cabinet of Ministers resolution 716, Annex 1), with their mapped product ids.",
            "Normativ reyestr tekshirilmoqda",
            RegistryInput,
            _registry,
            "market.read",
            available=_regulatory_available,
            deep_stage="scope_coverage",
            resolves=lambda: _module_function("regulatory.service", "list_entries") is not None,
        ),
        _spec(
            "detect_price_anomalies",
            "Robust outliers in a market or seller price series of exchange deals. " + SYNTHETIC_NOTE,
            "Noodatiy narx o‘zgarishlari aniqlanmoqda",
            AnomalyRequest,
            _screening("detect_anomalies"),
            "market.read",
            available=_has_deals,
            deep_stage="primary_calculation",
            resolves=lambda: resolve_service("detect_anomalies") is not None,
            timeout_s=30.0,
        ),
        _spec(
            "detect_structural_changes",
            "Change points (PELT or CUSUM) with segment levels in a price series of exchange deals. "
            + SYNTHETIC_NOTE,
            "Tarkibiy o‘zgarishlar aniqlanmoqda",
            StructuralChangeRequest,
            _screening("detect_structural_changes"),
            "market.read",
            available=_has_deals,
            deep_stage="sensitivity",
            resolves=lambda: resolve_service("detect_structural_changes") is not None,
            timeout_s=30.0,
        ),
        _spec(
            "analyze_price_synchronization",
            "Same-week, same-direction price moves by groups of sellers compared with an independent control group "
            "(a screening lead, never proof of coordination). " + SYNTHETIC_NOTE,
            "Sotuvchilarning parallel harakatlari tekshirilmoqda",
            SynchronizationRequest,
            _screening("price_synchronization"),
            "signals.read",
            available=_has_deals,
            deep_stage="benchmark_control",
            resolves=lambda: resolve_service("price_synchronization") is not None,
            timeout_s=30.0,
        ),
        _spec(
            "list_simulation_runs",
            "Stored market simulation runs (data class simulation_output: computed scenario states, not "
            "observations). Use it to find baseline and scenario run ids.",
            "Simulyatsiya hisoblari ro‘yxati olinmoqda",
            SimRunsInput,
            _sim_runs,
            "market.read",
            available=_sim_available,
            deep_stage=None,
            resolves=lambda: _module_function("simulation.runs", "list_runs") is not None,
        ),
        _spec(
            "get_simulation_results",
            "Computed prices of one simulation run per product and period. Simulation output only; never present "
            "it as an observed market fact.",
            "Simulyatsiya natijalari olinmoqda",
            SimResultsInput,
            _sim_results,
            "market.read",
            available=_sim_available,
            deep_stage="primary_calculation",
            resolves=lambda: _module_function("simulation.results", "run_results") is not None,
        ),
        _spec(
            "compare_simulation_runs",
            "Scenario minus baseline per product and period for two simulation runs that share random numbers.",
            "Ssenariy va bazaviy hisob solishtirilmoqda",
            SimCompareInput,
            _sim_compare,
            "market.read",
            available=_sim_available,
            deep_stage="benchmark_control",
            resolves=lambda: _module_function("simulation.results", "compare_runs") is not None,
        ),
        _spec(
            "calculate_consumer_impact",
            "Consumer impact of a simulated scenario against its baseline (illustrative units, simulation output).",
            "Iste’molchiga ta’sir hisoblanmoqda",
            ConsumerImpactInput,
            _consumer_impact,
            "market.read",
            available=_sim_available,
            deep_stage="primary_calculation",
            resolves=lambda: _module_function("simulation.impact", "consumer_impact") is not None,
        ),
        _spec(
            "list_geographic_markets",
            "Districts (local markets) with observed prices, with units, observations and periods per district. Use "
            "it first for a regional or district question: it gives the market_id the district tools take. Districts "
            "are administrative areas, not catchments, and there are no market shares.",
            "Hududiy bozorlar aniqlanmoqda",
            MarketsInput,
            _markets,
            "market.read",
            available=_has_districts,
            deep_stage="scope_coverage",
            resolves=_local_markets_resolve,
        ),
        _spec(
            "compare_district_prices",
            "One district's prices over time beside the other districts of its region, period by period, in observed "
            "units only (never averaged across units; aggregates compared only with aggregates). Takes a market_id "
            "from list_geographic_markets.",
            "Tumanlar narxlari solishtirilmoqda",
            DistrictCompareInput,
            _district_compare,
            "market.read",
            available=_has_districts,
            deep_stage="benchmark_control",
            resolves=_local_markets_resolve,
        ),
        _spec(
            "get_district_price_observations",
            "For one product, per district and period: the value, the previous period's value and the exact change, "
            "with the source row. Use it to show or check a district's published price change.",
            "Tuman kuzatuvlari olinmoqda",
            DistrictObservationsInput,
            _district_observations,
            "market.read",
            available=_has_districts,
            deep_stage="primary_calculation",
            resolves=_local_markets_resolve,
        ),
        _spec(
            "explain_price_change",
            "Splits one series' price change between two dates into the contributions of external factors (USD/UZS, "
            "wholesale price, seasonality, a common market shock, optional benchmarks), each with its evidence state "
            "and 95 % interval, and the unexplained residual, with the observed and expected price path. A "
            "decomposition, not a cause or a verdict; computed, never stored.",
            "Narx o‘zgarishi omillarga ajratilmoqda",
            ExplainInput,
            _explain,
            "market.read",
            available=_has_observations,
            deep_stage="alternatives_context",
            resolves=lambda: _module_function("explanation.engine", "explain") is not None,
            timeout_s=40.0,
        ),
        _spec(
            "get_price_decision_history",
            "One unit's (seller's or store's) price decisions for one product on the snapshot: each change against "
            "the adjacent period with its rows, consecutive rises, documented events, up and down shares with 95 % "
            "intervals, typical step and parallel moves of other units tested against chance (a question for a "
            "specialist, never a finding). A published bound's history is the bound's, not a store's policy.",
            "Narx qarorlari tarixi olinmoqda",
            DecisionHistoryInput,
            _decision_history,
            "market.read",
            available=_has_observations,
            deep_stage="primary_calculation",
            resolves=lambda: _module_function("market_dna.history", "decision_history") is not None,
        ),
        _spec(
            "get_market_dna_profile",
            "A unit's latest stored Market DNA profiles (one per product and price type): estimated parameters of "
            "price behaviour, sensitivity, pass-through, rigidity, competition, chain and local position, each with "
            "its status (observed, estimated, assumed for simulation, not identifiable), uncertainty and coverage. "
            "Profiles may come from an earlier snapshot; the result says so.",
            "Market DNA profili olinmoqda",
            DnaProfileInput,
            _dna_profiles,
            "market.read",
            available=_has_dna_profiles,
            deep_stage="alternatives_context",
            resolves=lambda: _module_function("market_dna.service", "entity_profiles") is not None,
        ),
        _spec(
            "simulate_price_scenario",
            "A deterministic one-month what-if per observed seller: each seller's observed base-day price moved by a "
            "change of FX-exposed costs, of local costs and optionally one chosen seller's own change (percent). "
            "Simulation output beside the observed base, never a forecast; observations never change and nothing is "
            "stored. Exchange bounds stay wholesale prices.",
            "Shartli narx ssenariysi hisoblanmoqda",
            _price_scenario_input(),
            _price_scenario,
            "market.read",
            available=_has_scenario_base,
            deep_stage="sensitivity",
            resolves=lambda: _module_function("simulation.price_scenario", "price_scenario") is not None,
        ),
    ]


# Next stage, not offered in the final (docs/PRODUCT.md): the one-month price scenario is development-only there (the
# web's PRICE_SCENARIO_READY=false, which the server cannot read). The tool stays registered and tested; release it
# by removing its name here when the scenario ships.
NOT_IN_FINAL = frozenset({"simulate_price_scenario"})


def build_registry(ctx: ToolContext) -> list[ToolSpec[Any]]:
    """The tools this user may call in this run: implemented, permitted, released and with data in the snapshot."""
    out: list[ToolSpec[Any]] = []
    for spec, resolves in all_tools():
        if spec.name in NOT_IN_FINAL or spec.permission not in ctx.permissions:
            continue
        try:
            if not resolves() or not spec.available(ctx):
                continue
        except Exception:  # noqa: BLE001 - a broken check hides the tool rather than the analyst
            log.warning("analyst tool %s availability check failed", spec.name, exc_info=True)
            continue
        out.append(spec)
    return out
