"""Reversible name normalisation for entity matching.

Ported unchanged from the organizer's validated engine, `~/Desktop/UZEX(saralash)/uzex_engine/ingest/names.py`.

Company names occur in Cyrillic and Latin, with and without quotes and with different legal suffixes, and some
distinct companies differ only by an apostrophe (TOHER GROUP, TO‘HER GROUP). Matching therefore works in tiers:

  strict   script-folded to Latin, apostrophes preserved, legal suffix preserved
  base     as strict, legal suffix removed
  loose    as base, apostrophes removed
  phonetic as loose, with confusable letters merged (x/h, q/k, ...)

A looser tier may only be trusted when it identifies exactly one entity.
"""

from __future__ import annotations

import re
import unicodedata

# Uzbek Cyrillic to Latin. Digraphs match the official Uzbek Latin alphabet.
_CYR_TO_LAT = {
    "А": "A",
    "Б": "B",
    "В": "V",
    "Г": "G",
    "Д": "D",
    "Е": "E",
    "Ё": "YO",
    "Ж": "J",
    "З": "Z",
    "И": "I",
    "Й": "Y",
    "К": "K",
    "Л": "L",
    "М": "M",
    "Н": "N",
    "О": "O",
    "П": "P",
    "Р": "R",
    "С": "S",
    "Т": "T",
    "У": "U",
    "Ф": "F",
    "Х": "X",
    "Ц": "S",
    "Ч": "CH",
    "Ш": "SH",
    "Щ": "SH",
    "Ъ": "'",
    "Ы": "I",
    "Ь": "",
    "Э": "E",
    "Ю": "YU",
    "Я": "YA",
    "Ў": "O'",
    "Қ": "Q",
    "Ғ": "G'",
    "Ҳ": "H",
}

APOSTROPHES = "‘’ʻʼ`´'′"
_APOSTROPHE_RE = re.compile(f"[{re.escape(APOSTROPHES)}]")

# Legal forms in every spelling present in the data. Longest first so the multi-word form wins.
_LEGAL_SUFFIXES = [
    "MAS'ULIYATI CHEKLANGAN JAMIYATI",
    "MAS'ULIYATI CHEKLANGAN JAMIYAT",
    "MCHJ",
    "MChJ",
    "AJ",
    "QK",
    "XK",
    "OK",
    "ООО",
    "МЧЖ",
    "АЖ",
    "ҚК",
    "ХК",
    "ОК",
    "OOO",
    "AO",
    "АО",
]
_LEGAL_CANON = {
    "MAS'ULIYATI CHEKLANGAN JAMIYATI": "MCHJ",
    "MAS'ULIYATI CHEKLANGAN JAMIYAT": "MCHJ",
    "MCHJ": "MCHJ",
    "OOO": "MCHJ",
    "AJ": "AJ",
    "AO": "AJ",
    "QK": "QK",
    "XK": "XK",
    "OK": "OK",
}


def fold_script(text: str) -> str:
    """Upper-case and transliterate Cyrillic to Latin, unify apostrophes, collapse whitespace."""
    text = unicodedata.normalize("NFC", text).upper()
    text = _APOSTROPHE_RE.sub("'", text)
    out = "".join(_CYR_TO_LAT.get(ch, ch) for ch in text)
    return re.sub(r"\s+", " ", out).strip()


def _drop_quotes(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace('"', " ").replace("«", " ").replace("»", " ")).strip()


_SUFFIXES_FOLDED = sorted({fold_script(s) for s in _LEGAL_SUFFIXES}, key=len, reverse=True)


def _split_suffix(folded: str) -> tuple[str, str | None]:
    for suffix in _SUFFIXES_FOLDED:
        if folded == suffix:
            return "", _LEGAL_CANON.get(suffix, suffix)
        if folded.endswith(" " + suffix):
            return folded[: -(len(suffix) + 1)].strip(), _LEGAL_CANON.get(suffix, suffix)
    return folded, None


def strict_key(name: str) -> str:
    base, suffix = _split_suffix(_drop_quotes(fold_script(name)))
    return f"{base} {suffix}".strip() if suffix else base


def base_key(name: str) -> str:
    return _split_suffix(_drop_quotes(fold_script(name)))[0]


def loose_key(name: str) -> str:
    return re.sub(r"\s+", " ", base_key(name).replace("'", "")).strip()


def phonetic_key(name: str) -> str:
    key = loose_key(name)
    key = key.replace("KH", "H").replace("X", "H").replace("Q", "K").replace("SH", "S").replace("CH", "S")
    key = key.replace("YO", "O").replace("YE", "E").replace("YU", "U").replace("YA", "A")
    return re.sub(r"(.)\1+", r"\1", key)


def legal_form(name: str) -> str | None:
    return _split_suffix(_drop_quotes(fold_script(name)))[1]
