"""The numbers the public landing shows, one definition per stable number_id, each with its lineage.

A Number is the value, the exact string the page shows (and its precision), and everything needed to prove it: the
observations used with their raw file and line, the formula and the method version. The landing items
(service.highlights), the evidence (GET /public/evidence/{number_id}) and `xray verify` all start from here, so what is
shown, what is documented and what is verified cannot drift apart.

number_id is stable per definition, not per snapshot: `uzex.wq4w.<spec>` keeps naming "the 4-week change of this
spec's weekly exchange quote" after every refresh; the evidence states the snapshot it was computed on. <spec> comes
from the source's own text of the spec, never from a product key, which the normalisation may re-hash or merge (D1 did
both). Ids published while they embedded the product key resolve through LEGACY_WEEKLY_IDS.

Definitions (all over observed classes only):
- uzex.wq4w.<spec>  uzex.uz WeeklyQuotes, domestic segment, over the four open weekly publications W−3 … W
  (uzex.uz keeps the last 4 weeks open). W is the newest quote week of the dataset and the product must have a quote
  dated W. The start quote is the one in force in week W−3: the newest quote dated on or before that Monday, which is
  the quote the W−3 page lists (each page lists a product's latest quote with its own date, 0 to 3 weeks old).
  value = 100 × (P_W / P_start − 1), shown with 2 decimals and a sign. Anyone can recompute it from the oldest and the
  newest of the four open pages.
- cbu.base_rate  the CBU base rate in force on the series' last day, shown with the decimals it was published with.
- cbu.usd_uzs    the latest official USD/UZS rate (CBU), 2 decimals.
"""

from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import groupby
from typing import Any

import duckdb

from xray.core.schemas import Provenance
from xray.modules.sources import catalog

log = logging.getLogger("xray.public")

METHOD_VERSION = "1.0"
OBSERVED: tuple[Provenance, ...] = (Provenance.observed_public, Provenance.aggregated_observations)
WEEKLY_DATASET = "uzex_weekly_quotes"
WEEKLY_SEGMENT = "domestic"
WINDOW_DAYS = 21  # W−3 … W: the four open weekly publications
BASE_RATE_DATASET = "cbu_base_rate"
BASE_RATE_ID = "cbu.base_rate"
FX_ID = "cbu.usd_uzs"
WEEKLY_PREFIX = "uzex.wq4w."
NUMBER_ID = re.compile(r"^[a-z0-9][a-z0-9._~-]{0,95}$")
# Ids shown before they stopped embedding the product key, with the source's spec text each one named. They resolve to
# that spec's number today. The keys were re-hashed in D1 (snapshot snp_20261202T203829_f5ad28), which changed all four.
LEGACY_WEEKLY_IDS = {
    "uzex.wq4w.sugar~3d8a3875": "Shakar (TS-2 toifali)",
    "uzex.wq4w.sugar~ee79ebe7": "Shakar (TS-2 toifali)",
    "uzex.wq4w.flour~0e2dd409": "Bug‘doy uni to‘yintirilgan vitamin va mineral aralashmasi bilan boyitilgan 1 nav",
    "uzex.wq4w.flour~15238d2e": "Bug‘doy uni 1 n\u0430v (Forvard)",  # the source writes "nav" with a Cyrillic а
}
MINUS = "−"
NBSP = " "
STALE_GRACE_DAYS = 7
# Sources whose history beyond an open window is not public: uzex.uz states that only the last 4 weeks of monitoring are
# open and older history is a paid subscription. Public pages use such rows only inside the window, counted back from
# the snapshot's build date; without a build date they are not used at all.
OPEN_WINDOW_DAYS = {"uzex_monitoring": 28}


@dataclass(frozen=True)
class Row:
    """One observation a number uses. file_id is the snapshot's _file_id; line is the adapter's line in that file."""

    role: str  # start | end | value | context
    observation_id: str
    obs_date: date
    label: str
    value: Decimal
    unit: str
    file_id: str
    line: int


@dataclass
class Number:
    number_id: str
    kind: str  # change | level
    title_uz: str
    method_id: str
    formula: str
    dataset_id: str
    source_id: str
    data_class: Provenance
    value: Decimal
    precision: int
    unit: str  # "%" or "so‘m"
    as_of: date
    window_start: date | None
    window_end: date | None
    rows: list[Row]
    limitations: list[str] = field(default_factory=list)
    product_id: str | None = None
    product_key: str | None = None
    label: str = ""  # the product or factor as published
    aliases: tuple[str, ...] = ()  # ids of other spellings the normalisation merged into the series
    spec: str = ""  # the spec identity the id comes from (spec_identity of the source text)
    history: int = 0  # quotes of the series in the stored history up to as_of

    @property
    def signed(self) -> bool:
        return self.kind == "change"

    @property
    def shown(self) -> str:
        return shown(self.value, self.precision, self.unit, signed=self.signed)

    def recompute(self, values: dict[str, Decimal]) -> Decimal:
        """The formula over the given values by role; `xray verify` passes the values re-read from the raw files."""
        if self.kind == "change":
            return change_pct(values["start"], values["end"])
        return values["value"]


# ------------------------------------------------------------------------------------------------- formatting
def quantize(value: Decimal, precision: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP)


def shown(value: Decimal, precision: int, unit: str, *, signed: bool = False) -> str:
    """The landing's text for a number: decimal comma, no-break-space thousands, U+2212 minus, '+' on a rise."""
    q = quantize(value, precision)
    sign = MINUS if q < 0 else ("+" if signed and q > 0 else "")
    whole, _, frac = f"{abs(q):.{precision}f}".partition(".")
    groups: list[str] = []
    while whole:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    text = NBSP.join(groups) + (f",{frac}" if frac else "")
    return f"{sign}{text}%" if unit == "%" else f"{sign}{text}{NBSP}{unit}"


def natural_precision(value: Decimal, most: int = 2) -> int:
    """The decimals a published value carries (14.0 → 0, 13.5 → 1), at most `most`."""
    exponent = value.normalize().as_tuple().exponent
    return min(max(-exponent, 0), most) if isinstance(exponent, int) else most


def change_pct(start: Decimal, end: Decimal) -> Decimal:
    return Decimal(100) * (end / start - Decimal(1))


def as_decimal(value: Any) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


# --------------------------------------------------------------------------------------------------- freshness
def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    days = (date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)).day
    return date(year, month, min(d.day, days))


def stale_after(as_of: date, cadence: str | None) -> date | None:
    """The last day an observation dated `as_of` counts as current: 2 × cadence + 7 days (one missed publication and a
    week of publication lag). None for a source without a cadence (static files)."""
    m = re.fullmatch(r"P(\d+)([DWM])", cadence or "")
    if m is None:
        return None
    n, unit = int(m.group(1)), m.group(2)
    if unit == "M":
        return _add_months(as_of, 2 * n) + timedelta(days=STALE_GRACE_DAYS)
    days = n * (7 if unit == "W" else 1)
    return as_of + timedelta(days=2 * days + STALE_GRACE_DAYS)


def is_stale(as_of: date, cadence: str | None, today: date) -> bool:
    last = stale_after(as_of, cadence)
    return last is not None and today > last


def open_from(source_id: str, today: date | None) -> date | None:
    """The first day of `source_id` a public page may use: None when the whole history is open, date.max when none
    of it may be used."""
    days = OPEN_WINDOW_DAYS.get(source_id)
    if days is None:
        return None
    return today - timedelta(days=days) if today is not None else date.max


def cadence_of(source_id: str) -> str | None:
    spec = catalog.SOURCES_BY_ID.get(source_id)
    return spec.expected_cadence if spec else None


# ------------------------------------------------------------------------------------------------- definitions
def spec_identity(text: str) -> str:
    """The source's spec text as it identifies the spec: NFC with every whitespace character removed, because
    uzex.uz prints one spec with and without spaces ("Bug‘doy uni2 nav"). Nothing else is folded (case, apostrophes,
    look-alike letters), so two specs the source keeps apart never share an identity."""
    return "".join(unicodedata.normalize("NFC", text).split())


def weekly_id(spec_text: str) -> str:
    """uzex.wq4w.<first 10 hex of SHA-256 of the spec identity>: the same spec keeps its id across snapshots."""
    return WEEKLY_PREFIX + hashlib.sha256(spec_identity(spec_text).encode()).hexdigest()[:10]


def _dataset(con: duckdb.DuckDBPyConnection, dataset_id: str) -> tuple[str, Provenance] | None:
    row = con.execute(
        "SELECT source_id, provenance FROM meta.datasets WHERE dataset_id = ?", [dataset_id]
    ).fetchone()
    if row is None or row[1] not in {c.value for c in OBSERVED}:
        return None
    return str(row[0]), Provenance(row[1])


def weekly_changes(con: duckdb.DuckDBPyConnection) -> list[Number]:
    """uzex.wq4w.<spec> for every domestic spec with a quote in the latest week and one in force 4 weeks earlier.
    A series is the normalisation's product_key; its id comes from its spec text (the first in code-point order when
    the normalisation merged several spellings, the others becoming aliases). Two series with one spec text would be
    ambiguous and are left out."""
    meta = _dataset(con, WEEKLY_DATASET)
    if meta is None:
        return []
    source_id, data_class = meta
    latest = con.execute(
        "SELECT max(obs_date) FROM obs.price_observations WHERE dataset_id = ? AND price_type = 'exchange_quote' "
        "AND eligible AND segment = ? AND data_class = ?",
        [WEEKLY_DATASET, WEEKLY_SEGMENT, data_class.value],
    ).fetchone()
    if latest is None or latest[0] is None:
        return []
    end_week: date = latest[0]
    start_day = end_week - timedelta(days=WINDOW_DAYS)
    rows = con.execute(
        """
        SELECT product_key, product_id, spec_label, obs_date, price, coalesce(price_unit_label, unit), observation_id,
               _file_id, _line
        FROM obs.price_observations
        WHERE dataset_id = ? AND price_type = 'exchange_quote' AND eligible AND segment = ? AND data_class = ?
          AND obs_date <= ?
        ORDER BY product_key, obs_date, observation_id
        """,
        [WEEKLY_DATASET, WEEKLY_SEGMENT, data_class.value, end_week],
    ).fetchall()
    out: list[Number] = []
    for key, group in groupby(rows, key=lambda r: r[0]):
        items = list(group)
        dates = [r[3] for r in items]
        if len(set(dates)) != len(dates):
            log.warning("public: %s has two quotes in one week; left out", key)
            continue
        end = items[-1]
        before = [r for r in items if r[3] <= start_day]
        if end[3] != end_week or not before or before[-1][4] <= 0:
            continue
        first = before[-1]
        context = [r for r in items if first[3] < r[3] < end_week]
        label = str(end[2])
        ids = sorted({weekly_id(str(r[2])) for r in items})
        identities = sorted({spec_identity(str(r[2])) for r in items})
        primary = weekly_id(identities[0])

        def row(role: str, r: Any) -> Row:
            return Row(role, str(r[6]), r[3], str(r[2]), as_decimal(r[4]), str(r[5]), str(r[7]), int(r[8]))

        limitations = [
            "Birja kotirovkasi mahsulot darajasida, sotuvchi darajasida emas; manba uni taklif yoki bitim narxi deb "
            "ko‘rsatmaydi. Chakana narx emas.",
            "Jadval narx birligini ko‘rsatmaydi; foiz o‘zgarish birlikka bog‘liq emas.",
            "Hafta sanasi — kotirovka davrining boshlanish kuni (dushanba). uzex.uz faqat oxirgi 4 haftalik e’lonni "
            "ochiq ko‘rsatadi; har bir e’lon mahsulotning oxirgi kotirovkasini o‘z sanasi bilan beradi.",
        ]
        if first[3] < start_day:
            limitations.append(
                f"Boshlang‘ich kotirovka {first[3]:%d.%m.%Y} da e’lon qilingan va {start_day:%d.%m.%Y} haftasida ham "
                "amal qilgan: kotirovka keyingisi e’lon qilinguncha amal qiladi."
            )
        out.append(
            Number(
                number_id=primary,
                kind="change",
                title_uz=f"{label}: so‘nggi 4 haftalik birja kotirovkasi o‘zgarishi",
                method_id="public.weekly_quote_change",
                formula=(
                    "100 × (P_oxirgi / P_boshlang‘ich − 1). P_oxirgi — oxirgi e’lon haftasidagi kotirovka; "
                    "P_boshlang‘ich — 4 ta ochiq e’londan birinchisi haftasida amal qilgan kotirovka (o‘sha hafta "
                    "dushanbasigacha sanalgan oxirgisi, ya’ni o‘sha sahifada ko‘rsatilgani). Natija 2 kasr xonasigacha "
                    "yaxlitlanadi (0,005 yuqoriga)."
                ),
                dataset_id=WEEKLY_DATASET,
                source_id=source_id,
                data_class=data_class,
                value=change_pct(as_decimal(first[4]), as_decimal(end[4])),
                precision=2,
                unit="%",
                as_of=end_week,
                window_start=start_day,
                window_end=end_week,
                rows=[row("start", first), *(row("context", r) for r in context), row("end", end)],
                limitations=limitations,
                product_id=str(end[1]) if end[1] else None,
                product_key=str(key),
                label=label,
                aliases=tuple(i for i in ids if i != primary),
                spec=identities[0],
                history=len(items),
            )
        )
    seen: dict[str, int] = {}
    for n in out:
        for i in (n.number_id, *n.aliases):
            seen[i] = seen.get(i, 0) + 1
    clashing = {i for i, count in seen.items() if count > 1}
    for i in sorted(clashing):
        log.warning("public: two weekly series share the spec id %s; both left out", i)
    return [n for n in out if not clashing & {n.number_id, *n.aliases}]


def _factor_rows(con: duckdb.DuckDBPyConnection, dataset_id: str, factor_id: str) -> list[tuple[Any, ...]]:
    return con.execute(
        "SELECT obs_date, value, unit, _file_id, _line FROM obs.factor_observations "
        "WHERE dataset_id = ? AND factor_id = ? ORDER BY obs_date",
        [dataset_id, factor_id],
    ).fetchall()


def base_rate(con: duckdb.DuckDBPyConnection) -> Number | None:
    """The base rate in force on the series' last day, and the day that decision took effect."""
    meta = _dataset(con, BASE_RATE_DATASET)
    rows = _factor_rows(con, BASE_RATE_DATASET, "cbu_base_rate") if meta else []
    if meta is None or not rows:
        return None
    last = rows[-1]
    value = as_decimal(last[1])
    since = last[0]
    for r in reversed(rows[:-1]):  # the series is daily: walk back over the same value
        if as_decimal(r[1]) != value or r[0] != since - timedelta(days=1):
            break
        since = r[0]
    label = "Markaziy bankning asosiy stavkasi"
    return Number(
        number_id=BASE_RATE_ID,
        kind="level",
        title_uz=label,
        method_id="public.base_rate",
        formula=(
            "Oxirgi kunda amal qilgan qaror qiymati (cbu.uz jadvali: amal qilish davri shu kunni o‘z ichiga olgan "
            "qator); e’lon qilingan kasr xonalari bilan."
        ),
        dataset_id=BASE_RATE_DATASET,
        source_id=meta[0],
        data_class=meta[1],
        value=value,
        precision=natural_precision(value),
        unit="%",
        as_of=last[0],
        window_start=since,
        window_end=last[0],
        rows=[
            Row(
                "value",
                f"cbu_base_rate:{since.isoformat()}",
                since,
                label,
                value,
                str(last[2]),
                str(last[3]),
                int(last[4]),
            )
        ],  # fmt: skip
        limitations=[
            "Stavka cbu.uz rasmiy jadvalining saqlangan nusxasidan; nusxa olingandan keyingi qarorlar keyingi "
            "yangilanishda kiradi.",
        ],
        label=label,
    )


def fx_rate(con: duckdb.DuckDBPyConnection) -> Number | None:
    """The latest official USD/UZS rate of an observed CBU dataset."""
    datasets = con.execute(
        "SELECT dataset_id FROM obs.factor_observations WHERE factor_id = 'usd_uzs' AND data_class = ? "
        "GROUP BY 1 ORDER BY 1",
        [Provenance.observed_public.value],
    ).fetchall()
    for (dataset_id,) in datasets:
        meta = _dataset(con, dataset_id)
        rows = _factor_rows(con, dataset_id, "usd_uzs") if meta else []
        if meta is None or not rows:
            continue
        last = rows[-1]
        value = as_decimal(last[1])
        label = "AQSh dollarining rasmiy kursi (USD/UZS)"
        return Number(
            number_id=FX_ID,
            kind="level",
            title_uz=label,
            method_id="public.fx_rate",
            formula="Markaziy bank e’lon qilgan oxirgi kurs (1 AQSh dollari uchun so‘m), 2 kasr xonasi.",
            dataset_id=dataset_id,
            source_id=meta[0],
            data_class=meta[1],
            value=value,
            precision=2,
            unit="so‘m",
            as_of=last[0],
            window_start=last[0],
            window_end=last[0],
            rows=[
                Row(
                    "value",
                    f"usd_uzs:{last[0].isoformat()}",
                    last[0],
                    label,
                    value,
                    "so‘m",
                    str(last[3]),
                    int(last[4]),
                )
            ],  # fmt: skip
            limitations=["Rasmiy kurs, bozor kursi emas."],
            label=label,
        )
    return None


def all_numbers(con: duckdb.DuckDBPyConnection) -> list[Number]:
    out = weekly_changes(con)
    out.extend(n for n in (base_rate(con), fx_rate(con)) if n is not None)
    return out


def known(number_id: str) -> bool:
    """Whether the id names a definition at all (checked before any work or cache entry)."""
    return bool(NUMBER_ID.match(number_id)) and (
        number_id in (BASE_RATE_ID, FX_ID) or number_id.startswith(WEEKLY_PREFIX)
    )


def find(con: duckdb.DuckDBPyConnection, number_id: str) -> Number | None:
    if not known(number_id):
        return None
    if number_id == BASE_RATE_ID:
        return base_rate(con)
    if number_id == FX_ID:
        return fx_rate(con)
    if number_id.startswith(WEEKLY_PREFIX):
        wanted = weekly_id(LEGACY_WEEKLY_IDS[number_id]) if number_id in LEGACY_WEEKLY_IDS else number_id
        return next((n for n in weekly_changes(con) if wanted == n.number_id or wanted in n.aliases), None)
    return None
