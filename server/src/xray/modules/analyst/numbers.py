"""Numbers written in block text, and the values of the cited results they may quote (the server's number check).

A written number is accepted when it equals, at the precision it is written, a value that the block's cited
results hold or that follows deterministically from them:

  plain numbers   facts; counts (rows, observations); aggregates of measure columns (first, last, min, max, mean,
                  median, sum) and their changes last - first and max - min; cells cited with a ref path
                  rows.<i>.<column>; every cell of a result with at most SMALL_RESULT_ROWS rows.
  percentages     ("%", "foiz", "percent", "p.p."): percent facts and percent columns (with their changes in
                  percentage points), share or ratio values x 100, and the relative changes of a measure column
                  from first to last and between its extremes (from the earlier extreme to the later one, so the
                  sign is the direction). A count never supports a percentage. A direction word in the same
                  clause (oshdi / tushdi, rose / fell) or a minus sign must match the sign of the value.
  multiples       ("N marta", "N times"): last / first and max / min of a measure column, ratio facts.

A percentage written in words ("o'n besh foiz") is refused: it cannot be checked, and digits cost nothing. Other
numbers written in words ("ikki sotuvchi", "bir marta") are not checked. Dates, years, ordinals ("5-hafta",
"2024-yil") and product codes ("TS-2", "A-92") are not values. The check establishes that each number exists in the cited data
at that precision; whether the sentence attributes it correctly (which entity, which period) stays with the reader,
who sees the cited results in the evidence panel."""

from __future__ import annotations

import math
import re
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from xray.contracts.results import ColumnRole
from xray.modules.analyst.results import (
    NUMERIC_TYPES,
    RefError,
    Stored,
    as_number,
    method_numbers,
    resolve_path,
)

SMALL_RESULT_ROWS = 20
Kind = Literal["plain", "percent", "multiple"]
Direction = Literal["up", "down"] | None

_APOSTROPHES = str.maketrans({"‘": "'", "’": "'", "ʻ": "'", "ʼ": "'", "`": "'", "´": "'"})
_DATES = re.compile(
    r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?\b|\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b|\b\d{4}[./]\d{1,2}[./]\d{1,2}\b"
)
_NUMBER = re.compile(
    r"(?<![\w~./])(?P<sign>[-−])?(?P<num>\d{1,3}(?:[   ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(?![\w~])"
)
_SCALE = re.compile(
    r"^\s*(?P<word>ming|mln|million|millon|mlrd|milliard|trln|тыс|млн|млрд|thousand|billion|k\b)",
    re.IGNORECASE,
)
_SCALES = {
    "ming": 1e3,
    "тыс": 1e3,
    "thousand": 1e3,
    "k": 1e3,
    "mln": 1e6,
    "million": 1e6,
    "millon": 1e6,
    "млн": 1e6,
    "mlrd": 1e9,
    "milliard": 1e9,
    "млрд": 1e9,
    "billion": 1e9,
    "trln": 1e12,
}
_PERCENT_AFTER = re.compile(r"^\s?(%|foiz\b|percent\b|процент|p\.\s?p\.|п\.\s?п\.)", re.IGNORECASE)
_MULTIPLE_AFTER = re.compile(r"^\s?(marta\b|baravar\b|barobar\b|times\b|раза?\b)", re.IGNORECASE)
_WORD_PERCENT = re.compile(
    r"\b(bir|ikki|uch|to'rt|besh|olti|yetti|sakkiz|to'qqiz|o'n|yigirma|o'ttiz|qirq|ellik|oltmish|yetmish|sakson|"
    r"to'qson|yuz|yarim|one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|fifty|half)\s+"
    r"(foiz|percent|процент\w*)",
    re.IGNORECASE,
)
_UP = re.compile(
    r"\b(oshdi|oshgan\w*|oshib|oshish\w*|o'sdi|o'sgan\w*|o'sib|o'sish\w*|ko'taril\w*|qimmatla\w*|ortdi|ortgan\w*|"
    r"ortib|ortish\w*|yuqorila\w*|increas\w*|rose|rise[sn]?|rising|grew|grow\w*|вырос\w*|увелич\w*|подорож\w*)\b",
    re.IGNORECASE,
)
_DOWN = re.compile(
    r"\b(tushdi|tushgan\w*|tushib|tushish\w*|pasay\w*|kamay\w*|arzonla\w*|decreas\w*|fell|fall\w*|drop\w*|"
    r"declin\w*|сниз\w*|сниж\w*|упал\w*|подешев\w*)\b",
    re.IGNORECASE,
)
_CLAUSE = re.compile(r"(?<!\d)[.;!?](?!\d)")
_PHRASE = re.compile(
    r"(?<!\d)[.;!?,:](?!\d)|\b(va|lekin|ammo|biroq|esa|and|but|while|whereas)\b", re.IGNORECASE
)
_PERCENT_NAME = re.compile(r"pct|percent|foiz", re.IGNORECASE)
_SHARE_NAME = re.compile(r"share|ratio|ulush", re.IGNORECASE)
_COUNT_NAME = re.compile(
    r"count|observations|entities|periods|days|series|rows|total|episodes|signals|datasets|products|entries|runs|"
    r"anomalies|evaluated|reversals|^n_|_n$",
    re.IGNORECASE,
)


def normalize(text: str) -> str:
    return text.translate(_APOSTROPHES)


# ------------------------------------------------------------------------------------------------ written numbers


@dataclass(frozen=True)
class Reading:
    value: float
    precision: float  # half a unit in the last written place, times the scale word


@dataclass(frozen=True)
class WrittenNumber:
    text: str
    readings: tuple[Reading, ...]  # a decimal comma and a thousands separator read the same token differently
    kind: Kind
    direction: Direction  # percentages only: the sign the text gives the value


def _span(text: str, start: int, end: int, bounds: re.Pattern[str]) -> tuple[int, int]:
    before = max((m.end() for m in bounds.finditer(text, 0, start)), default=0)
    after = bounds.search(text, end)
    return before, after.start() if after else len(text)


def _nearest(text: str, lo: int, start: int, end: int, hi: int) -> Direction:
    """The direction word nearest after the number (Uzbek puts the verb last), else the nearest before it."""
    words = [(m.start(), "up") for m in _UP.finditer(text, lo, hi)]
    words += [(m.start(), "down") for m in _DOWN.finditer(text, lo, hi)]
    following = sorted((pos, d) for pos, d in words if pos >= end)
    if following:
        return following[0][1]  # type: ignore[return-value]
    preceding = sorted((pos, d) for pos, d in words if pos < start)
    return preceding[-1][1] if preceding else None  # type: ignore[return-value]


def _direction(text: str, start: int, end: int, negative: bool) -> Direction:
    if negative:
        return "down"
    lo, hi = _span(text, start, end, _PHRASE)
    found = _nearest(text, lo, start, end, hi)
    if found is None:
        lo, hi = _span(text, start, end, _CLAUSE)
        found = _nearest(text, max(lo, start - 80), start, end, min(hi, end + 80))
    return found


def written_numbers(value: str) -> list[WrittenNumber]:
    """Numbers in a text as a reader takes them, without dates, years and ordinals."""
    text = _DATES.sub(" ", normalize(value))
    out: list[WrittenNumber] = []
    for match in _NUMBER.finditer(text):
        raw = match.group("num")
        after = text[match.end() : match.end() + 24]
        if re.match(r"^-[^\W\d_]", after):  # ordinal or suffix: "5-hafta", "2024-yil", "3-chorak"
            continue
        start = match.start()
        if (
            start >= 2 and text[start - 1] in "-‐" and text[start - 2].isalpha()
        ):  # a code: "TS-2", "A-92", "K-4"
            continue
        compact = re.sub(r"[   ]", "", raw)
        if re.fullmatch(r"(19|20|21)\d{2}", compact):  # a year
            continue
        scale = 1.0
        scale_match = _SCALE.match(after)
        if scale_match:
            scale = _SCALES.get(scale_match.group("word").lower(), 1.0)
            after = after[scale_match.end() :]
        sign = -1.0 if match.group("sign") else 1.0
        readings: list[Reading] = []
        if "," in compact or "." in compact:
            sep = "," if "," in compact else "."
            whole, frac = compact.split(sep, 1)
            readings.append(
                Reading(sign * float(f"{whole}.{frac}") * scale, 0.5 * 10.0 ** -len(frac) * scale)
            )
            if len(frac) == 3 and " " not in raw:
                readings.append(
                    Reading(sign * float(whole + frac) * scale, 0.5 * scale)
                )  # 1,234 as thousands
        else:
            readings.append(Reading(sign * float(compact) * scale, 0.5 * scale))
        kind: Kind = (
            "percent"
            if _PERCENT_AFTER.match(after)
            else "multiple"
            if _MULTIPLE_AFTER.match(after)
            else "plain"
        )
        direction = _direction(text, match.start(), match.end(), sign < 0) if kind == "percent" else None
        out.append(WrittenNumber(raw, tuple(readings), kind, direction))
    return out


def word_percentages(value: str) -> list[str]:
    """Percentages written in words: they cannot be checked, so they are refused."""
    return [m.group(0) for m in _WORD_PERCENT.finditer(normalize(value))]


# ------------------------------------------------------------------------------------------------ candidate values


@dataclass
class NumberPool:
    plain: list[float] = field(default_factory=list)
    percent: list[float] = field(default_factory=list)
    multiple: list[float] = field(default_factory=list)

    def __iadd__(self, other: NumberPool) -> NumberPool:
        self.plain += other.plain
        self.percent += other.percent
        self.multiple += other.multiple
        return self

    def __bool__(self) -> bool:
        return bool(self.plain or self.percent or self.multiple)

    def of(self, kind: Kind) -> list[float]:
        return {"plain": self.plain, "percent": self.percent, "multiple": self.multiple}[kind]


def _numbers(values: Iterable[object]) -> list[float]:
    out = []
    for value in values:
        number = as_number(value)
        if number is not None and math.isfinite(number):
            out.append(number)
    return out


def _is_percent(name: str, unit: str | None) -> bool:
    return "%" in (unit or "") or bool(_PERCENT_NAME.search(name))


def counts_of(stored: Stored) -> list[float]:
    out = [float(stored.row_count), float(len(stored.rows))]
    out += [float(ref.observation_count) for ref in stored.source_refs]
    out += _numbers(stored.quality.get(k) for k in ("eligible_observations", "excluded_observations"))
    out += _numbers(f.get("value") for name, f in stored.facts.items() if _COUNT_NAME.search(name))
    return out


def pool_of(stored: Stored, cited_paths: Iterable[str] = ()) -> NumberPool:
    """Every value a text citing this result may quote (see the module docstring)."""
    pool = NumberPool(plain=counts_of(stored))
    for name, fact in stored.facts.items():
        number = as_number(fact.get("value"))
        if number is None or not math.isfinite(number):
            continue
        if _is_percent(name, fact.get("unit")):
            pool.percent.append(number)
        elif _SHARE_NAME.search(name):
            pool.percent.append(number * 100)
            pool.multiple.append(number)
            pool.plain.append(number)
        else:
            pool.plain.append(number)
    small = len(stored.rows) <= SMALL_RESULT_ROWS
    for col in stored.columns:
        if col.type not in NUMERIC_TYPES:
            continue
        values = _numbers(stored.values(col.name))
        if not values:
            continue
        percent = _is_percent(col.name, col.unit)
        target = pool.percent if percent else pool.plain
        if small:
            target += values
        if col.role != ColumnRole.measure:
            continue  # dimensions and identifiers are quotable as cells, never aggregated
        first, last, low, high = values[0], values[-1], min(values), max(values)
        target += [
            first,
            last,
            low,
            high,
            statistics.fmean(values),
            statistics.median(values),
            math.fsum(values),
        ]
        # The change between the extremes keeps its direction: from the extreme that comes first to the one that comes
        # later (row order, i.e. time order in a series), so a fall from an early maximum never supports "rose".
        start, end = (low, high) if values.index(low) <= values.index(high) else (high, low)
        target += [last - first, end - start]  # for a percent column: the changes in percentage points
        if percent:
            continue
        if _SHARE_NAME.search(col.name):
            pool.percent += [v * 100 for v in (first, last, low, high)]
            pool.multiple += [first, last, low, high]
        if first:
            pool.percent.append((last - first) / abs(first) * 100)
            pool.multiple.append(last / first)
        if start > 0:
            pool.percent.append((end - start) / start * 100)
        if low > 0:
            pool.multiple.append(high / low)
    for path in cited_paths:
        try:
            number = as_number(resolve_path(stored, path))
        except RefError:
            continue
        if number is None:
            continue
        parts = path.split(".")
        col_name = (
            parts[2] if parts[0] == "rows" and len(parts) > 2 else parts[1] if parts[0] == "column" else None
        )
        cited = stored.column(col_name) if col_name else None
        (pool.percent if cited is not None and _is_percent(cited.name, cited.unit) else pool.plain).append(
            number
        )
    return pool


def method_pool(stored: Stored) -> NumberPool:
    """What methodology and limitation text may quote: method and request parameters, and counts. No prices."""
    params = method_numbers(stored)
    return NumberPool(plain=counts_of(stored) + params, percent=list(params))


# ------------------------------------------------------------------------------------------------ matching


def supported(number: WrittenNumber, pool: NumberPool) -> bool:
    for reading in number.readings:
        for candidate in pool.of(number.kind):
            if abs(abs(reading.value) - abs(candidate)) > reading.precision + 1e-9 * max(1.0, abs(candidate)):
                continue
            if number.direction == "up" and candidate <= 0:
                continue
            if number.direction == "down" and candidate >= 0:
                continue
            return True
    return False


def problems_in(
    label: str, value: str, pool: NumberPool, *, has_refs: bool = True, source: str = "the cited results"
) -> list[str]:
    problems = [
        f"{label}: write the percentage '{words}' in digits so it can be checked"
        for words in word_percentages(value)
    ]
    for number in written_numbers(value):
        if supported(number, pool):
            continue
        if not has_refs:
            problems.append(
                f"{label}: the number '{number.text}' needs a source: a block that states numbers must cite the "
                "results it takes them from in refs"
            )
        elif number.kind == "percent":
            sign = {"up": " with an increase", "down": " with a decrease"}.get(number.direction or "", "")
            problems.append(
                f"{label}: the percentage '{number.text}'{sign} is not a percent value or a first-to-last / extreme-to-extreme "
                f"change of {source} at that precision"
            )
        elif number.kind == "multiple":
            problems.append(
                f"{label}: '{number.text}' times is not a last/first or max/min ratio of {source}"
            )
        else:
            problems.append(
                f"{label}: the number '{number.text}' is not a value of {source} at that precision (facts, counts, "
                "column first/last/min/max/mean/median/sum, or a cell cited by path rows.<i>.<column>); write a "
                "rounded number with its precision, e.g. 8,4 mln"
            )
    return problems


def combined(pools: Sequence[NumberPool]) -> NumberPool:
    out = NumberPool()
    for pool in pools:
        out += pool
    return out
