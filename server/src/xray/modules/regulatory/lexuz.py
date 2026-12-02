"""Parsers for stored lex.uz pages (Ministry of Justice national legislation database).

The page HTML is reduced to text lines (scripts, styles and the site's per-paragraph UI captions removed), and the
legal content is read from those lines. Nothing here knows a product count: the lists are whatever the stored text
numbers, and the tests compare the parsed result with the verified facts in docs/data/SOURCES_STAGE_A.md.

Verified structure (pages retrieved 2026-12-02):
  * PQ-3386 (docs/3409608 official Uzbek Cyrillic, docs/-3409608 Latin, docs/3409606 Russian): the single annex
    "РЎЙХАТИ" / "ROʻYXATI" / "ПЕРЕЧЕНЬ" numbers goods 1..38; an expired position is replaced by an amendment note
    "(... 13-банднинг ўз кучини йўқотиш санаси — 2025 йил 1 январь ...)"; footnotes `*` and `**` follow "Изоҳ:".
  * Cabinet resolution No. 716 (docs/6321693 official Uzbek Cyrillic, docs/-6321693 = mact/-6321693 Latin; lex.uz
    states there is no Russian text): Annex 1 of the resolution is the Nizom on sharp price swings; the goods list is
    Annex 1 *to that Nizom* ("Ijtimoiy ahamiyatga ega mahsulotlar ROʻYXATI"), numbered "1." with the name on the next
    line. Point 3 of the Nizom defines "narxlarining keskin tebranishi".
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser

PARSER_VERSION = "lexuz-1"

# Captions that lex.uz prints under every paragraph (proposal, audio, element link) and other site chrome.
_UI_NOISE = (
    "Hujjatga taklif yuborish",
    "Audioni tinglash",
    "Hujjat elementidan havola olish",
    "Предложения по документу",
    "Прослушать аудио",
    "Получить ссылку из элемента документа",
    "Ҳужжатга таклиф юбориш",
)
_BLOCK_TAGS = frozenset(
    {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "table"}
)

UZC_MONTHS = {
    "январ": 1,
    "феврал": 2,
    "март": 3,
    "апрел": 4,
    "май": 5,
    "июн": 6,
    "июл": 7,
    "август": 8,
    "сентябр": 9,
    "октябр": 10,
    "ноябр": 11,
    "декабр": 12,
}
UZL_MONTHS = {
    "yanvar": 1,
    "fevral": 2,
    "mart": 3,
    "aprel": 4,
    "may": 5,
    "iyun": 6,
    "iyul": 7,
    "avgust": 8,
    "sentabr": 9,
    "sentyabr": 9,
    "oktabr": 10,
    "oktyabr": 10,
    "noyabr": 11,
    "dekabr": 12,
}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_lines(html: str) -> list[str]:
    """Visible text as stripped, NFC-normalised, non-empty lines with lex.uz UI captions removed."""
    extractor = _TextExtractor()
    extractor.feed(html)
    extractor.close()
    text = unicodedata.normalize("NFC", "".join(extractor.parts))
    lines = []
    for raw in text.split("\n"):
        line = re.sub(r"[ \t\r ­]+", " ", raw).strip()
        for noise in _UI_NOISE:
            line = line.replace(noise, "")
        line = line.strip()
        if line:
            lines.append(line)
    return lines


def text_sha256(lines: list[str]) -> str:
    """Hash of the legal content only: two fetches of an unchanged text give the same value."""
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _dmy(text: str) -> date:
    d, m, y = text.split(".")
    return date(int(y), int(m), int(d))


@dataclass(frozen=True)
class Publication:
    published_on: date
    registry_ref: str  # e.g. 06/24/229/1090: bulletin type / year / act number / item

    def as_dict(self) -> dict[str, str]:
        return {"published_on": self.published_on.isoformat(), "registry_ref": self.registry_ref}


@dataclass
class PageInfo:
    heading: str  # "ПҚ-3386-сон 14.11.2017. <title>"
    title: str  # the act's title without number and date
    editions: list[date]  # edition dates offered by the page's edition selector, newest first
    publications: list[Publication]  # the closing "official publication sources" line, oldest first
    content_sha256: str

    @property
    def newest_edition(self) -> date | None:
        candidates = list(self.editions) + [p.published_on for p in self.publications]
        return max(candidates) if candidates else None


_HEADING = re.compile(
    r"^(?P<num>[^\s]+-(?:сон|son|сон\.)?)\s+(?P<date>\d{2}\.\d{2}\.\d{4})\.\s+(?P<title>.+)$"
)
_EDITION = re.compile(r"^(\d{2}\.\d{2}\.\d{4})(?: \d{2})?$")
_PUBLICATION = re.compile(r"(\d{2}\.\d{2}\.\d{4})\s*(?:-?y\.|й\.|г\.)?,?\s*(?:№\s*)?(\d{2}/\d{2}/\d+/\d+)")


def page_info(lines: list[str]) -> PageInfo:
    heading = lines[0] if lines else ""
    match = _HEADING.match(heading)
    title = match.group("title").strip() if match else heading
    editions: list[date] = []
    for line in lines[:80]:
        m = _EDITION.match(line)
        if m:
            day = _dmy(m.group(1))
            if day not in editions:
                editions.append(day)
    editions.sort(reverse=True)
    publications: list[Publication] = []
    for line in reversed(lines):
        if (
            "milliy bazasi" in line
            or "миллий базаси" in line
            or "база данных законодательства" in line.lower()
        ) and (line.startswith("(")):
            for m in _PUBLICATION.finditer(line):
                pub = Publication(_dmy(m.group(1)), m.group(2))
                if pub not in publications:
                    publications.append(pub)
            if len(publications) > 1:
                break
            publications = []
    publications.sort(key=lambda p: (p.published_on, p.registry_ref))
    return PageInfo(
        heading=heading,
        title=title,
        editions=editions,
        publications=publications,
        content_sha256=text_sha256(lines),
    )


# ---------------------------------------------------------------------------------------------------------------- A
@dataclass(frozen=True)
class AnnexItem:
    position: int
    name: str  # verbatim, without footnote marks
    marks: str  # "", "*" or "**"


@dataclass
class ExpiredItem:
    position: int
    expires_on: date  # the first day the position is no longer in force
    note: str  # verbatim amendment note


@dataclass
class ExchangeAnnex:
    items: list[AnnexItem]
    expired: list[ExpiredItem]
    footnotes: dict[str, str]  # mark -> verbatim footnote text
    general_note: str | None
    wording_note: str | None  # e.g. "(илованинг матни ... ПФ-139-сонли Фармони таҳририда)"

    @property
    def positions(self) -> list[int]:
        return sorted({i.position for i in self.items} | {e.position for e in self.expired})


_LIST_HEAD_A = ("РЎЙХАТИ", "ROʻYXATI", "RO‘YXATI", "ПЕРЕЧЕНЬ")
_NOTE_HEAD = ("Изоҳ:", "Izoh:", "Примечание:", "Изоҳ.", "Izoh.", "Примечание.")
_ITEM = re.compile(r"^(\d{1,3})\.\s+(.+?)\s*(\*{0,3})$")
_EXPIRED_UZC = re.compile(
    r"(\d{1,3})-банднинг ўз кучини йўқотиш санаси\s*[—–-]\s*(\d{4}) йил (\d{1,2}) ([а-яёўқғҳ]+)",
    re.IGNORECASE,
)
_EXPIRED_UZL = re.compile(
    r"(\d{1,3})-bandning oʻz kuchini yoʻqotish sanasi\s*[—–-]\s*(\d{4})-yil (\d{1,2})-([a-zʻ’']+)",
    re.IGNORECASE,
)
_EXPIRED_RU = re.compile(
    r"утрат\w*\s+силы\s+пункта\s+(\d{1,3}).*?[—–-]\s*(\d{1,2})\s+([а-я]+)\s+(\d{4})\s+года", re.IGNORECASE
)
_RU_MONTHS = {
    "января": 1,
    "февраля": 2,
    "марта": 3,
    "апреля": 4,
    "мая": 5,
    "июня": 6,
    "июля": 7,
    "августа": 8,
    "сентября": 9,
    "октября": 10,
    "ноября": 11,
    "декабря": 12,
}


def _month(name: str, table: dict[str, int]) -> int:
    lowered = name.lower().replace("ʻ", "").replace("’", "").replace("'", "")
    for stem, value in table.items():
        if lowered.startswith(stem):
            return value
    raise ValueError(f"unknown month name {name!r}")


def _expiry(line: str) -> tuple[int, date] | None:
    m = _EXPIRED_UZC.search(line)
    if m:
        return int(m.group(1)), date(int(m.group(2)), _month(m.group(4), UZC_MONTHS), int(m.group(3)))
    m = _EXPIRED_UZL.search(line)
    if m:
        return int(m.group(1)), date(int(m.group(2)), _month(m.group(4), UZL_MONTHS), int(m.group(3)))
    m = _EXPIRED_RU.search(line)
    if m:
        return int(m.group(1)), date(int(m.group(4)), _RU_MONTHS[m.group(3).lower()], int(m.group(2)))
    return None


def parse_exchange_annex(lines: list[str]) -> ExchangeAnnex:
    """The numbered annex list of PQ-3386 (last occurrence of the list heading: the first is the page's TOC)."""
    starts = [i for i, line in enumerate(lines) if line in _LIST_HEAD_A]
    if not starts:
        raise ValueError("annex list heading not found")
    items: list[AnnexItem] = []
    expired: list[ExpiredItem] = []
    footnotes: dict[str, str] = {}
    general_note: str | None = None
    wording_note: str | None = None
    in_notes = False
    for line in lines[starts[-1] + 1 :]:
        if line in _NOTE_HEAD:
            in_notes = True
            continue
        if in_notes:
            if line.startswith("*"):
                mark = re.match(r"^\*+", line)
                assert mark is not None
                footnotes[mark.group(0)] = line[len(mark.group(0)) :].strip()
                continue
            if line.startswith("(") and ("таҳририда" in line or "tahririda" in line or "редакции" in line):
                wording_note = line
                break
            if general_note is None and not line.startswith("("):
                general_note = line
                continue
            if line.startswith("("):
                break
            continue
        expiry = _expiry(line)
        if expiry is not None:
            expired.append(ExpiredItem(expiry[0], expiry[1], line))
            continue
        m = _ITEM.match(line)
        if m:
            items.append(AnnexItem(int(m.group(1)), m.group(2).strip(), m.group(3)))
    if not items:
        raise ValueError("annex list has no items")
    return ExchangeAnnex(items, expired, footnotes, general_note, wording_note)


# ---------------------------------------------------------------------------------------------------------------- B
@dataclass
class EssentialList:
    items: list[AnnexItem]
    note: str | None  # "Izoh. Ushbu roʻyxat sanoat usulida ..." applies to every item
    wording_note: str | None  # "(1-ilovaning nomi ... 165-sonli qarori tahririda ...)"
    wording_published_on: date | None


_LIST_HEAD_B = ("ROʻYXATI", "RO‘YXATI", "РЎЙХАТИ")
_ESSENTIAL_TITLE = ("Ijtimoiy ahamiyatga ega mahsulotlar", "Ижтимоий аҳамиятга эга маҳсулотлар")


def parse_essential_list(lines: list[str]) -> EssentialList:
    """Annex 1 to the Nizom of resolution 716: the list of socially significant goods."""
    start = None
    for i, line in enumerate(lines):
        if line in _LIST_HEAD_B and i > 0 and any(lines[i - k].startswith(_ESSENTIAL_TITLE) for k in (1, 2)):
            start = i
    if start is None:
        raise ValueError("socially significant goods list not found")
    items: list[AnnexItem] = []
    note: str | None = None
    wording_note: str | None = None
    pending: int | None = None
    for line in lines[start + 1 :]:
        if line.startswith("(") and not items and ("tahririda" in line or "таҳририда" in line):
            wording_note = line
            continue
        if line.startswith(("Izoh", "Изоҳ")):
            note = line
            break
        if pending is not None:
            items.append(AnnexItem(pending, line.strip(), ""))
            pending = None
            continue
        m = re.match(r"^(\d{1,3})\.$", line)
        if m:
            pending = int(m.group(1))
            continue
        m = _ITEM.match(line)
        if m:
            items.append(AnnexItem(int(m.group(1)), m.group(2).strip(), m.group(3)))
            continue
        if items:
            break
    if not items:
        raise ValueError("socially significant goods list has no items")
    published = None
    if wording_note:
        pubs = [_dmy(m.group(1)) for m in _PUBLICATION.finditer(wording_note)]
        published = max(pubs) if pubs else None
    return EssentialList(items, note, wording_note, published)


@dataclass
class NizomDefinition:
    nizom_title: str  # exact title of the Nizom approved by the resolution, as printed
    point: int  # the Nizom point that holds the definition
    term: str
    definition: str  # verbatim
    window_days: int
    amendment_note: str | None
    sources: list[str] = field(default_factory=list)


_SWING_TERMS = ("narxlarining keskin tebranishi", "нархларининг кескин тебраниши")


def parse_sharp_swing_definition(lines: list[str]) -> NizomDefinition:
    """Point 3 of the Nizom approved as Annex 1 of resolution 716: the definition of a sharp price swing."""
    nizom_idx = None
    for i, line in enumerate(lines):
        if line in ("NIZOM", "НИЗОМ") and nizom_idx is None:
            nizom_idx = i
    if nizom_idx is None:
        raise ValueError("Nizom heading not found")
    title_line = lines[nizom_idx - 1]
    if title_line.startswith(("Oldingi", "Олдинги")):
        raise ValueError("unexpected Nizom title position")
    nizom_title = f"{title_line} {lines[nizom_idx].lower()}"
    point_no = None
    for i, line in enumerate(lines[nizom_idx:], start=nizom_idx):
        m = re.match(r"^(\d{1,2})\.\s", line)
        if m:
            point_no = int(m.group(1))
        for term in _SWING_TERMS:
            if line.startswith((term + " —", term + " -")):
                definition = line
                window = re.search(r"(\d+)\s*(?:kungacha|кунгача)", line)
                if window is None:
                    raise ValueError("window length not found in the definition")
                amendment = lines[i + 1] if i + 1 < len(lines) and lines[i + 1].startswith("(") else None
                return NizomDefinition(
                    nizom_title=nizom_title,
                    point=point_no or 0,
                    term=term,
                    definition=definition,
                    window_days=int(window.group(1)),
                    amendment_note=amendment,
                )
    raise ValueError("sharp price swing definition not found")
