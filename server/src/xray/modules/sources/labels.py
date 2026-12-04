"""Display labels in Uzbek Latin for a source's product or specification text.

The source's own text stays verbatim as evidence (obs.price_observations.spec_label, norm.product_keys spec
`source_label`); screens show the Latin label with the source text under it. Each label states its basis:

  catalogue        our catalogue's name: CATALOGUE below for this exact source text, or the product's catalogue name
                   when the source text is that name
  source           the source already writes Uzbek Latin; only its apostrophes are typeset (o‘, g‘, ’)
  transliteration  the source text has Cyrillic letters, converted letter by letter by the Uzbek Cyrillic -> Latin
                   correspondence (no word translated, nothing reinterpreted). Inside a word that is otherwise Latin
                   a Cyrillic letter is a look-alike typed by mistake ("Аvtobenzin", "nаv") and becomes the Latin
                   letter it looks like. A screen marks these labels as transliterated.

A Latin letter is never changed: "42,5H" stays "42,5H" even where a standard writes the Cyrillic "Н".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from xray.modules.sources import products as catalog

Basis = Literal["catalogue", "source", "transliteration"]

# Exact source text -> our catalogue name. Only where the catalogue names a specification the source writes
# differently; a name absent here falls back to the rules above.
CATALOGUE: dict[str, str] = {
    # narxtahlil.uz district prices: the source's column headers (Uzbek Cyrillic)
    "Ун (1-нав)": "Bug‘doy uni (1-nav)",
    "Ун (олий нав)": "Bug‘doy uni (oliy nav)",
    # narx.stat.uz weekly prices and SIAT 3780: the same flour grades
    "Birinchi navli bug'doy uni": "Bug‘doy uni (1-nav)",
    "1-navli bug'doy uni": "Bug‘doy uni (1-nav)",
    "Oliy navli bug'doy uni": "Bug‘doy uni (oliy nav)",
}

_CYR = re.compile(r"[Ѐ-ӿ]")
_LAT = re.compile(r"[A-Za-z]")
_WORD = re.compile(r"[^\W\d_]+(?:['‘’ʻʼ`][^\W\d_]+)*")
# A Cyrillic letter inside an otherwise Latin word -> the Latin letter it looks like.
_LOOKALIKE = str.maketrans("АВЕКМНОРСТХаеорсухіјѕІЈЅ", "ABEKMHOPCTXaeopcyxijsIJS")
_VOWELS = set("аеёиоуэюяўАЕЁИОУЭЮЯЎ")
_SIMPLE = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "x", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "’", "ь": "", "ы": "i", "э": "e", "ю": "yu",
    "я": "ya", "ў": "o‘", "қ": "q", "ғ": "g‘", "ҳ": "h", "і": "i",
}  # fmt: skip


@dataclass(frozen=True)
class Label:
    text: str
    basis: Basis
    source_text: str


_LETTER = r"[^\W\d_]"


def typeset_apostrophes(text: str) -> str:
    """Inside a word: o' g' -> o‘ g‘ (U+2018), and g' at a word's end ("Sariyog'"); any other apostrophe between two
    letters -> ’ (U+2019, tutuq belgisi). A quote mark next to a space or a digit is left as it is."""
    text = re.sub(rf"(?<=[oOgG])['`ʻʼ’](?={_LETTER})", "‘", text)
    text = re.sub(r"(?:(?<=[^\W\d_][gG])|(?<=‘[gG]))['`ʻʼ](?![^\W_])", "‘", text)
    return re.sub(rf"(?<={_LETTER})['`ʻʼ](?={_LETTER})", "’", text)


def _letter(ch: str, prev: str, nxt: str) -> str:
    low = ch.lower()
    if low == "е":
        out = "ye" if not prev or prev in _VOWELS or prev in "ъьЪЬ" else "e"
    elif low == "ц":
        out = "ts" if prev and prev in _VOWELS else "s"
    else:
        out = _SIMPLE.get(low, ch)
    if ch != low and out:  # upper case: "Ш" -> "Sh", or "SH" inside an upper-case word
        return out.upper() if nxt.isupper() or (prev.isupper() and not nxt) else out[0].upper() + out[1:]
    return out


def _cyrillic_word(word: str) -> str:
    return "".join(
        _letter(ch, word[i - 1] if i else "", word[i + 1] if i + 1 < len(word) else "")
        for i, ch in enumerate(word)
    )


def transliterate(text: str) -> str:
    def word(m: re.Match[str]) -> str:
        w = m.group(0)
        if not _CYR.search(w):
            return w
        if _LAT.search(w):  # a mixed word: its Cyrillic letters are look-alikes typed for Latin ones ...
            latin = w.translate(_LOOKALIKE)
            if not _CYR.search(latin):
                return latin
        return _cyrillic_word(w)  # ... unless one has no Latin twin: then the whole word is read as Cyrillic

    return _WORD.sub(word, text)


def _catalogue_title(product: catalog.Product | None, text: str) -> Label | None:
    """A source text that opens with the product's Russian or Uzbek Cyrillic catalogue name whose transliteration is
    not the Uzbek name («Пшеница 3 класс» would read «Pshenitsa»): the Uzbek catalogue name leads and the rest of the
    text follows, transliterated: «Bug‘doy · 3 klass». No word is translated beyond the catalogue's own name; a name
    that transliterates to the Uzbek one («Портландцемент», «Карбамид») is left as it was."""
    if product is None:
        return None
    for name in (product.ru, product.uz_cyr):
        head = text[: len(name)]
        if (
            not name
            or head.casefold() != name.casefold()
            or (len(text) > len(name) and text[len(name)].isalpha())
        ):
            continue
        if transliterate(typeset_apostrophes(name)).strip().casefold() == product.uz.casefold():
            return None
        rest = transliterate(typeset_apostrophes(text[len(name) :])).strip(" ,-–—:;")
        return (
            Label(f"{product.uz} · {rest}", "transliteration", text)
            if rest
            else Label(product.uz, "catalogue", text)
        )
    return None


def display_label(product_id: str | None, source_text: str | None) -> Label:
    """The Latin label of one source text; with no text, the product's catalogue name."""
    text = (source_text or "").strip()
    product = catalog.BY_ID.get(product_id) if product_id else None
    if not text:
        return Label(product.uz if product else "", "catalogue", "")
    if text in CATALOGUE:
        return Label(CATALOGUE[text], "catalogue", text)
    if _CYR.search(text):
        titled = _catalogue_title(product, text)
        if titled is not None:
            return titled
        # apostrophes first, so that the ’ a transliterated ъ gives is not read as one
        latin = transliterate(typeset_apostrophes(text)).strip()
        if not latin:
            return Label(product.uz if product else "", "catalogue", text)
        if product and latin.casefold() == product.uz.casefold():
            return Label(product.uz, "catalogue", text)
        return Label(latin, "transliteration", text)
    latin = typeset_apostrophes(text)
    if product and latin.casefold() == product.uz.casefold():
        return Label(product.uz, "catalogue", text)
    return Label(latin, "source", text)
