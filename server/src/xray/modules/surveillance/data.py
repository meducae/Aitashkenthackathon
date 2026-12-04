"""Reading obs.* from a DuckDB snapshot (or an in-memory DuckDB holding an uploaded file in the same shape).

Only eligible daily rows (freq = 'day', eligible) enter a series; excluded rows are counted per series. A day with
several observations becomes one point: min for range_min, max for range_max, median otherwise (never a volume-weighted
price and never an average of minimum and maximum)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Any

from xray.core.errors import UnprocessableData
from xray.core.schemas import Provenance
from xray.modules.surveillance.detectors import AuctionDeal, SupplyPoint
from xray.modules.surveillance.engine import DayPoint, Frequency, Series, SeriesKey, TradingCalendar

REGISTRY_DATASET = "uzex_registry_sample"
LABEL_ORGANIZER = "Sintetik baholash — tashkilotchi namunasi"
LABEL_SYNTHETIC = "Sun’iy sinov ma’lumoti"
UZEX_URL = "https://www.uzex.uz"
NON_OBSERVED = {Provenance.synthetic_evaluation, Provenance.simulation_output}
OBSERVED_FAMILY = {
    Provenance.observed_public,
    Provenance.observed_authorized,
    Provenance.aggregated_observations,
}

# Matrix default when no price type is requested: the first one a dataset has, in this order.
PRICE_TYPE_PREFERENCE = (
    "executed",
    "weighted_avg",
    "avg_transaction",
    "range_min",
    "range_max",
    "listed",
    "initial_offered",
    "average_market",
    "district_average",
    "retail_shelf",
    "receipt_line",
    "simulated",
)


@dataclass(frozen=True)
class DatasetMeta:
    dataset_id: str
    source_id: str
    label: str
    provenance: Provenance
    observation_kind: str
    coverage_start: date | None
    coverage_end: date | None
    calendar_id: str | None
    origin_refs: tuple[str, ...]
    demo: bool = (
        False  # README decision 53: listed in the snapshot's meta.dataset_demo (a generated demo dataset)
    )

    @property
    def display_label(self) -> str:
        """The label every surface shows (docs/architecture/CONTRACTS.md, data honesty rules)."""
        if self.dataset_id == REGISTRY_DATASET:
            return LABEL_ORGANIZER
        if self.provenance == Provenance.synthetic_evaluation:
            return LABEL_SYNTHETIC
        return self.label

    @property
    def source_url(self) -> str | None:
        """Attribution link required by the source's terms (uzex.uz asks for a link to www.uzex.uz)."""
        if self.provenance in NON_OBSERVED:
            return None
        refs = " ".join((self.source_id, *self.origin_refs)).lower()
        if "uzex.uz" in refs or self.source_id.startswith("uzex"):
            return UZEX_URL
        for ref in self.origin_refs:
            if ref.startswith(("http://", "https://")):
                parts = ref.split("/", 3)
                return "/".join(parts[:3])
        return None


def _has_column(con: Any, schema: str, table: str, column: str) -> bool:
    row = con.execute(
        "SELECT count(*) FROM information_schema.columns WHERE table_schema = ? AND table_name = ? AND column_name = ?",
        [schema, table, column],
    ).fetchone()
    return bool(row and row[0])


def dataset_meta(con: Any, dataset_id: str) -> DatasetMeta | None:
    cal = "calendar_id" if _has_column(con, "meta", "datasets", "calendar_id") else "NULL"
    row = con.execute(
        f"SELECT source_id, label, provenance, observation_kind, coverage_start, coverage_end, {cal} "
        "FROM meta.datasets WHERE dataset_id = ?",
        [dataset_id],
    ).fetchone()
    if row is None:
        return None
    refs = con.execute(
        "SELECT DISTINCT origin_ref FROM meta.source_files WHERE dataset_id = ? AND origin_ref IS NOT NULL "
        "ORDER BY origin_ref",
        [dataset_id],
    ).fetchall()
    demo = _has_column(con, "meta", "dataset_demo", "dataset_id") and bool(
        con.execute("SELECT count(*) FROM meta.dataset_demo WHERE dataset_id = ?", [dataset_id]).fetchone()[0]
    )
    return DatasetMeta(
        dataset_id=dataset_id,
        source_id=str(row[0]),
        label=str(row[1]),
        provenance=Provenance(row[2]),
        observation_kind=str(row[3]),
        coverage_start=row[4],
        coverage_end=row[5],
        calendar_id=row[6],
        origin_refs=tuple(str(r[0]) for r in refs),
        demo=demo,
    )


def require_dataset(con: Any, dataset_id: str) -> DatasetMeta:
    meta = dataset_meta(con, dataset_id)
    if meta is None:
        raise UnprocessableData(f"Ma’lumotlar to‘plami topilmadi: {dataset_id}", code="unknown_dataset")
    return meta


def daily_datasets(con: Any) -> list[str]:
    rows = con.execute(
        "SELECT DISTINCT dataset_id FROM obs.price_observations WHERE freq = 'day' ORDER BY dataset_id"
    ).fetchall()
    return [str(r[0]) for r in rows]


def daily_price_types(con: Any, dataset_id: str) -> list[str]:
    rows = con.execute(
        "SELECT DISTINCT price_type FROM obs.price_observations WHERE dataset_id = ? AND freq = 'day' AND eligible",
        [dataset_id],
    ).fetchall()
    present = {str(r[0]) for r in rows}
    ordered = [p for p in PRICE_TYPE_PREFERENCE if p in present]
    return ordered + sorted(present - set(ordered))


def load_calendar(con: Any, meta: DatasetMeta) -> TradingCalendar:
    """The dataset's trading calendar (meta.datasets.calendar_id); without one, Monday to Friday plus observed days
    (basis weekday_rule), so a weekday without rows counts as missing."""
    if meta.calendar_id:
        rows = con.execute(
            "SELECT cal_date, is_trading_day, basis FROM obs.trading_calendar WHERE calendar_id = ? ORDER BY cal_date",
            [meta.calendar_id],
        ).fetchall()
        if rows:
            bases = sorted({str(r[2]) for r in rows})
            return TradingCalendar({r[0]: bool(r[1]) for r in rows}, "+".join(bases), meta.calendar_id)
    dates = con.execute(
        "SELECT DISTINCT obs_date FROM obs.price_observations WHERE dataset_id = ? AND freq = 'day' AND eligible",
        [meta.dataset_id],
    ).fetchall()
    return TradingCalendar.weekday_rule({r[0] for r in dates})


def load_essential_periods(con: Any, dataset_id: str) -> dict[str, list[tuple[date | None, date | None]]]:
    """Registry B membership of the dataset's daily products: essential_goods entries verified from the legal source
    (716-son qaror, 1-ilova), as (effective_from, effective_to) periods per product_key; None is open."""
    rows = con.execute(
        """
        SELECT DISTINCT o.product_key, m.effective_from, m.effective_to
        FROM obs.price_observations o
        JOIN obs.monitored_products m ON m.product_id = o.product_id
        WHERE o.dataset_id = ? AND o.freq = 'day' AND m.registry_id = 'essential_goods'
          AND m.entry_status = 'verified_from_source'
        """,
        [dataset_id],
    ).fetchall()
    out: dict[str, list[tuple[date | None, date | None]]] = {}
    for product_key, start, end in rows:
        out.setdefault(str(product_key), []).append((start, end))
    return out


@dataclass(frozen=True)
class SeriesFilter:
    price_types: tuple[str, ...] = ()
    product_keys: tuple[str, ...] = ()
    entity_ids: tuple[str, ...] = ()
    registry_id: str | None = None
    date_to: date | None = None
    date_from: date | None = (
        None  # a bounded load (the matrix); runs and enterprise views load the whole history
    )
    # the stored frequency loaded (obs.price_observations.freq); the rules run on daily series, so "day" unless a
    # view such as the replay asks for another; the loaded series state it (directive 11 §20)
    freq: Frequency = "day"


def _where(dataset_id: str, f: SeriesFilter, alias: str = "o") -> tuple[str, list[Any]]:
    sql = [f"{alias}.dataset_id = ?", f"{alias}.freq = ?"]
    params: list[Any] = [dataset_id, f.freq]
    for column, values in (
        ("price_type", f.price_types),
        ("product_key", f.product_keys),
        ("entity_id", f.entity_ids),
    ):
        if values:
            sql.append(f"{alias}.{column} IN ({', '.join('?' * len(values))})")
            params.extend(values)
    if f.registry_id:
        sql.append(
            f"{alias}.product_id IN (SELECT product_id FROM obs.monitored_products WHERE registry_id = ?)"
        )
        params.append(f.registry_id)
    if f.date_to:
        sql.append(f"{alias}.obs_date <= ?")
        params.append(f.date_to)
    if f.date_from:
        sql.append(f"{alias}.obs_date >= ?")
        params.append(f.date_from)
    return " AND ".join(sql), params


def load_entities(con: Any, dataset_id: str) -> dict[str, tuple[str, str | None, bool]]:
    rows = con.execute(
        "SELECT entity_id, display_label, owner_id, owner_verified FROM obs.entities WHERE dataset_id = ?",
        [dataset_id],
    ).fetchall()
    return {str(r[0]): (str(r[1]), r[2], bool(r[3])) for r in rows}


# Observation kinds with many prices a day (deals): the daily value is the median (or the min/max of a range type).
# Every other kind publishes one price per series and day, so two different prices that day are a conflict
# (price_data_guard): the day gets no price, and the rows are shown as a data issue.
AGGREGATED_KINDS = frozenset({"executed_transactions"})


# decision 69: price_data_guard's findings go to data's record-decision queue under these rule ids (guard.py); a
# scale break a reviewer accepts as a valid extreme counts as a price move from the next snapshot
SCALE_BREAK_RULE = "price_data_guard.scale_break"
DATA_CONFLICT_RULE = "price_data_guard.data_conflict"
ACCEPTED_DECISIONS = ("accept", "accept_with_limitations")


def reviewed_extremes(con: Any, dataset_id: str) -> frozenset[str]:
    """Observation ids whose scale break a reviewer accepted (meta.quality_findings, written by data's build)."""
    if not _has_column(con, "meta", "quality_findings", "decision"):
        return frozenset()
    rows = con.execute(
        "SELECT record_id FROM meta.quality_findings WHERE dataset_id = ? AND rule_id = ? AND decision IN (?, ?)",
        [dataset_id, SCALE_BREAK_RULE, *ACCEPTED_DECISIONS],
    ).fetchall()
    return frozenset(str(r[0]) for r in rows)


def load_series(con: Any, meta: DatasetMeta, f: SeriesFilter) -> list[Series]:
    """Daily series (one value per observed day) of eligible rows with a positive price. Region and district are
    part of the key: rows of one seller in two regions are two series, never a median across regions. The region
    label is the reference name (norm.regions), or the region as recorded when the reference has none (an upload's
    free-text region)."""
    where, params = _where(meta.dataset_id, f)
    group = "o.entity_id, o.product_key, o.price_type, o.unit, o.market_type, o.contract_type, o.region_id, o.district"
    rows = con.execute(
        f"""
        SELECT {group}, o.obs_date,
               CASE WHEN o.price_type = 'range_min' THEN min(o.price)
                    WHEN o.price_type = 'range_max' THEN max(o.price)
                    ELSE median(o.price) END AS price,
               list(o.observation_id ORDER BY o.observation_id) AS ids,
               min(o.spec_label), min(o.price_unit_label), min(o.data_class), min(r.name_uz),
               list_sort(list_distinct(list(o.price))) AS prices
        FROM obs.price_observations o
        LEFT JOIN norm.regions r ON r.region_id = o.region_id
        WHERE {where} AND o.eligible AND o.price > 0
        GROUP BY {group}, o.obs_date
        ORDER BY {group}, o.obs_date
        """,
        params,
    ).fetchall()
    excluded_rows = con.execute(
        f"""
        SELECT {group}, count(*)
        FROM obs.price_observations o WHERE {where} AND (NOT o.eligible OR o.price IS NULL OR o.price <= 0)
        GROUP BY ALL
        """,
        params,
    ).fetchall()
    excluded = {tuple(r[:8]): int(r[8]) for r in excluded_rows}
    entities = load_entities(con, meta.dataset_id)
    accepted = reviewed_extremes(con, meta.dataset_id)
    out: list[Series] = []
    current: Series | None = None
    current_raw: tuple[Any, ...] | None = None
    for r in rows:
        raw = r[:8]
        if current is None or raw != current_raw:
            current_raw = raw
            key = SeriesKey(
                meta.dataset_id, str(r[0]), str(r[1]), str(r[2]), str(r[3]), str(r[4]), r[5], r[6], r[7]
            )
            label, owner, verified = entities.get(key.entity_id, (key.entity_id, None, False))
            current = Series(
                key=key,
                data_class=str(r[13]),
                entity_label=label,
                owner_id=owner,
                owner_verified=verified,
                spec_label=str(r[11]),
                price_unit_label=str(r[12]),
                points=[],
                excluded_rows=excluded.get(tuple(r[:8]), 0),
                region_label=(str(r[14]) if r[14] is not None else key.region_id),
                frequency=f.freq,
            )
            out.append(current)
        if len(r[15]) > 1 and meta.observation_kind not in AGGREGATED_KINDS:
            prices = tuple(Decimal(x) for x in r[15])
            current.conflict_days = (*current.conflict_days, (r[8], prices, tuple(map(str, r[10]))))
            continue
        ids = tuple(map(str, r[10]))
        current.points.append(
            DayPoint(r[8], Decimal(r[9]), ids, reviewed_extreme=not accepted.isdisjoint(ids))
        )
    return out


def series_bounds(con: Any, meta: DatasetMeta, f: SeriesFilter) -> dict[str, tuple[date, date]]:
    """Series key -> (first, last) eligible observation with a positive price over the whole history (f.date_from
    and f.date_to are ignored): tells a bounded load whether it holds a series' whole history, and when the series
    was last observed (staleness)."""
    where, params = _where(meta.dataset_id, replace(f, date_from=None, date_to=None))
    group = "o.entity_id, o.product_key, o.price_type, o.unit, o.market_type, o.contract_type, o.region_id, o.district"
    rows = con.execute(
        f"SELECT {group}, min(o.obs_date), max(o.obs_date) FROM obs.price_observations o "
        f"WHERE {where} AND o.eligible AND o.price > 0 "
        f"GROUP BY ALL",
        params,
    ).fetchall()
    return {
        SeriesKey(
            meta.dataset_id, str(r[0]), str(r[1]), str(r[2]), str(r[3]), str(r[4]), r[5], r[6], r[7]
        ).key: (r[8], r[9])
        for r in rows
    }


def multi_observation_days(series: list[Series]) -> int:
    return sum(1 for s in series for p in s.points if len(p.observation_ids) > 1)


def load_products(con: Any, dataset_id: str) -> list[tuple[str, str, list[str]]]:
    """(product_key, label, registry_ids) of the dataset's daily series. The label is the catalogue's Uzbek title
    (norm.product_keys.label_uz), as observations, the market watch and the pickers serve it; the source's own text
    (spec_label, often Russian) only where no title is stated. The source text stays on the rows and series as
    spec_label."""
    titled = _has_column(con, "norm", "product_keys", "label_uz")
    title = "min(NULLIF(k.label_uz, ''))" if titled else "NULL"
    join = "LEFT JOIN norm.product_keys k ON k.product_key = o.product_key" if titled else ""
    rows = con.execute(
        f"""
        SELECT o.product_key, coalesce({title}, min(o.spec_label)),
               list(DISTINCT m.registry_id) FILTER (WHERE m.registry_id IS NOT NULL)
        FROM obs.price_observations o
        LEFT JOIN obs.monitored_products m ON m.product_id = o.product_id
        {join}
        WHERE o.dataset_id = ? AND o.freq = 'day' AND o.eligible
        GROUP BY o.product_key ORDER BY o.product_key
        """,
        [dataset_id],
    ).fetchall()
    return [(str(r[0]), str(r[1]), sorted(str(x) for x in (r[2] or []))) for r in rows]


def series_count(con: Any, dataset_id: str) -> int:
    row = con.execute(
        """
        SELECT count(*) FROM (SELECT DISTINCT entity_id, product_key, price_type, unit, market_type, contract_type,
               region_id, district
        FROM obs.price_observations WHERE dataset_id = ? AND freq = 'day' AND eligible AND price > 0)
        """,
        [dataset_id],
    ).fetchone()
    return int(row[0]) if row else 0


def supply_rows_without_quantity(con: Any, dataset_id: str) -> int:
    """Supply rows whose offered quantity is not published (NULL): the supply rule cannot use them."""
    row = con.execute(
        "SELECT count(*) FROM obs.supply_observations WHERE dataset_id = ? AND offered_qty IS NULL",
        [dataset_id],
    ).fetchone()
    return int(row[0]) if row else 0


def load_supply(con: Any, dataset_id: str) -> dict[tuple[str, str, str, str], list[SupplyPoint]]:
    rows = con.execute(
        """
        SELECT entity_id, product_key, unit, market_type, obs_date, sum(offered_qty)::DOUBLE,
               list(observation_id ORDER BY observation_id)
        FROM obs.supply_observations
        WHERE dataset_id = ? AND offered_qty IS NOT NULL
        GROUP BY ALL ORDER BY entity_id, product_key, unit, market_type, obs_date
        """,
        [dataset_id],
    ).fetchall()
    out: dict[tuple[str, str, str, str], list[SupplyPoint]] = defaultdict(list)
    for r in rows:
        out[(str(r[0]), str(r[1]), str(r[2]), str(r[3]))].append(
            SupplyPoint(r[4], float(r[5]), tuple(str(i) for i in r[6]))
        )
    return dict(out)


def load_auction_deals(con: Any, dataset_id: str) -> list[AuctionDeal]:
    """Start and final price of one source line (the same file and line carries both price types)."""
    rows = con.execute(
        """
        SELECT f.entity_id, f.product_key, f.obs_date, s.price_value, f.price_value, f.observation_id, s.observation_id
        FROM obs.price_observations f
        JOIN obs.price_observations s
          ON s.dataset_id = f.dataset_id AND s._file_id = f._file_id AND s._line = f._line
         AND s.entity_id = f.entity_id AND s.product_key = f.product_key AND s.price_type = 'initial_offered'
        WHERE f.dataset_id = ? AND f.price_type = 'executed' AND f.eligible AND s.eligible
        ORDER BY f.product_key, f.obs_date, f.observation_id
        """,
        [dataset_id],
    ).fetchall()
    return [
        AuctionDeal(str(r[0]), str(r[1]), r[2], float(r[3]), float(r[4]), (str(r[6]), str(r[5])))
        for r in rows
    ]
