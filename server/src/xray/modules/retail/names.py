"""Catalogue candidates from a retailer's product description (Uzbek Latin, Uzbek Cyrillic or Russian).

Deterministic first: every description is folded to one script (Cyrillic transliterated, look-alike letters fixed,
lower case; `sources.adapters.common.spec_text`), and the catalogue's own names (uz, uz_cyr, ru) plus the retail
terms below are matched as whole-word sets. The longest matching terms decide; when they name more than one
catalogue product ("масло" alone is butter or oil), the description is ambiguous and no candidate is proposed by
rule. Only when no term matches is a similarity candidate offered, with its score, and it is always reviewed. A
candidate is never a match: it is a proposal for the identity engine.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache

from xray.modules.sources.adapters.common import spec_text
from xray.modules.sources.products import PRODUCTS

# Retail spellings the catalogue's own names do not cover, per catalogue product (each folds like a description).
RETAIL_TERMS: dict[str, tuple[str, ...]] = {
    "sugar": ("shakar", "сахар", "сахар песок", "shakar qum", "qand"),
    "flour": ("un", "uni", "мука", "bug‘doy uni", "мука пшеничная"),
    "rice": ("guruch", "рис", "devzira"),
    "sunflower_oil": ("kungaboqar yog‘i", "подсолнечное масло", "масло подсолнечное", "kungaboqar moyi"),
    "cottonseed_oil": ("paxta yog‘i", "хлопковое масло", "масло хлопковое"),
    "butter": ("sariyog‘", "сливочное масло", "масло сливочное"),
    "milk_packaged": ("sut", "молоко", "сут"),
    "eggs": ("tuxum", "яйца", "яйцо", "тухум"),
    "bread": ("non", "хлеб", "нон", "batom", "батон"),
    "poultry": ("tovuq go‘shti", "курица", "мясо курицы", "tovuq"),
    "beef": ("mol go‘shti", "говядина"),
    "mutton": ("qo‘y go‘shti", "баранина"),
    "potatoes": ("kartoshka", "картофель", "картошка"),
    "onions": ("piyoz", "лук"),
}
# A word that names several catalogue products on its own: never a rule candidate by itself.
AMBIGUOUS: dict[str, tuple[str, ...]] = {
    "maslo": ("butter", "sunflower_oil", "cottonseed_oil"),
    "yog'": ("butter", "sunflower_oil", "cottonseed_oil"),
    "go'sht": ("beef", "mutton", "poultry"),
    "myaso": ("beef", "mutton", "poultry"),
}
FUZZY_MIN = 0.8  # token similarity of a fuzzy candidate (difflib ratio); below it nothing is offered
_TOKEN = re.compile(r"[0-9a-z']+")


def fold(text: str) -> str:
    return spec_text(text)


def tokens(text: str) -> frozenset[str]:
    return frozenset(_TOKEN.findall(fold(text)))


def script_of(text: str) -> str:
    latin = len(re.findall(r"[A-Za-z]", text))
    cyrillic = len(re.findall(r"[А-Яа-яЁёЎўҚқҒғҲҳ]", text))
    if latin and cyrillic:
        return "mixed"
    return "latin" if latin else "cyrillic" if cyrillic else "none"


@lru_cache(maxsize=1)
def _terms() -> tuple[tuple[frozenset[str], str], ...]:
    out: set[tuple[frozenset[str], str]] = set()
    for p in PRODUCTS:
        for name in (p.uz, p.uz_cyr, p.ru):
            toks = tokens(re.sub(r"\(.*?\)", " ", name))
            if toks:
                out.add((toks, p.id))
    for pid, terms in RETAIL_TERMS.items():
        for term in terms:
            out.add((tokens(term), pid))
    return tuple(sorted(out, key=lambda t: (-len(t[0]), t[1], sorted(t[0]))))


@dataclass(frozen=True)
class Candidates:
    product_ids: tuple[str, ...]  # one: a rule candidate; several: ambiguous; none: no term matched
    method: str  # attribute_rules | fuzzy_name | none
    matched: tuple[str, ...]  # the terms (folded) that matched
    score: float | None = None  # fuzzy only

    @property
    def single(self) -> str | None:
        return (
            self.product_ids[0] if len(self.product_ids) == 1 and self.method == "attribute_rules" else None
        )


def candidates(description: str, brand: str | None = None) -> Candidates:
    """The catalogue products a description names. The brand is removed first, so a brand word never decides."""
    toks = tokens(description) - (tokens(brand) if brand else frozenset())
    matched = [(t, pid) for t, pid in _terms() if t <= toks]
    if matched:
        longest = len(matched[0][0])
        best = [(t, pid) for t, pid in matched if len(t) == longest]
        pids = tuple(sorted({pid for _, pid in best}))
        return Candidates(pids, "attribute_rules", tuple(sorted(" ".join(sorted(t)) for t, _ in best)))
    ambiguous = sorted({pid for word, pids in AMBIGUOUS.items() if word in toks for pid in pids})
    if ambiguous:
        return Candidates(tuple(ambiguous), "attribute_rules", tuple(w for w in AMBIGUOUS if w in toks))
    best_pid, best_score, best_term = None, 0.0, ""
    for term, pid in _terms():
        for word in term:
            if len(word) < 4:
                continue
            for tok in toks:
                score = SequenceMatcher(None, word, tok).ratio()
                if score > best_score:
                    best_pid, best_score, best_term = pid, score, word
    if best_pid and best_score >= FUZZY_MIN:
        return Candidates((best_pid,), "fuzzy_name", (best_term,), round(best_score, 3))
    return Candidates((), "none", ())
