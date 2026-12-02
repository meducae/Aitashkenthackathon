"""The 14 regions of Uzbekistan.

Ported from the organizer's validated engine, `~/Desktop/UZEX(saralash)/uzex_engine/semantic/regions.py` (region ids,
Uzbek Latin spellings used in deals.csv and participants.csv, Russian spellings used in contracts.csv, Uzbek Cyrillic
names). ISO 3166-2 codes added from the ISO standard's subdivision list for UZ.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Region:
    id: str
    uz: str  # exact value in the registry's deals.csv and participants.csv
    ru: str  # exact value in the registry's contracts.csv
    uz_cyr: str
    iso: str
    stems: tuple[str, ...]  # lower-case stems for free-text matching


REGIONS: tuple[Region, ...] = (
    Region(
        "toshkent_shahri",
        "Toshkent shahri",
        "г. Ташкент",
        "Тошкент шаҳри",
        "UZ-TK",
        (
            "toshkent shahr",
            "toshkent sh.",
            "тошкент шаҳр",
            "тошкент шахр",
            "г. ташкент",
            "г.ташкент",
            "город ташкент",
            "tashkent city",
            "ташкент шахр",
        ),
    ),
    Region(
        "toshkent_viloyati",
        "Toshkent viloyati",
        "Ташкентская область",
        "Тошкент вилояти",
        "UZ-TO",
        ("toshkent viloyat", "тошкент вилоят", "ташкентск", "tashkent region"),
    ),
    Region(
        "andijon",
        "Andijon viloyati",
        "Андижанская область",
        "Андижон вилояти",
        "UZ-AN",
        ("andijon", "андижан", "андижон"),
    ),
    Region(
        "buxoro",
        "Buxoro viloyati",
        "Бухарская область",
        "Бухоро вилояти",
        "UZ-BU",
        ("buxoro", "бухар", "бухоро"),
    ),
    Region(
        "fargona",
        "Farg‘ona viloyati",
        "Ферганская область",
        "Фарғона вилояти",
        "UZ-FA",
        ("farg'ona", "fargona", "ферган", "фарғона", "фаргона"),
    ),
    Region(
        "jizzax",
        "Jizzax viloyati",
        "Джизакская область",
        "Жиззах вилояти",
        "UZ-JI",
        ("jizzax", "джизак", "жиззах"),
    ),
    Region(
        "namangan",
        "Namangan viloyati",
        "Наманганская область",
        "Наманган вилояти",
        "UZ-NG",
        ("namangan", "наманган"),
    ),
    Region(
        "navoiy",
        "Navoiy viloyati",
        "Навоийская область",
        "Навоий вилояти",
        "UZ-NW",
        ("navoiy", "навои", "навоий"),
    ),
    Region(
        "qashqadaryo",
        "Qashqadaryo viloyati",
        "Кашкадарьинская область",
        "Қашқадарё вилояти",
        "UZ-QA",
        ("qashqadaryo", "кашкадарь", "қашқадарё", "кашкадарё"),
    ),
    Region(
        "samarqand",
        "Samarqand viloyati",
        "Самаркандская область",
        "Самарқанд вилояти",
        "UZ-SA",
        ("samarqand", "самарканд", "самарқанд"),
    ),
    Region(
        "sirdaryo",
        "Sirdaryo viloyati",
        "Сырдарьинская область",
        "Сирдарё вилояти",
        "UZ-SI",
        ("sirdaryo", "сырдарь", "сирдарё"),
    ),
    Region(
        "surxondaryo",
        "Surxondaryo viloyati",
        "Сурхандарьинская область",
        "Сурхондарё вилояти",
        "UZ-SU",
        ("surxondaryo", "сурхандарь", "сурхондарё"),
    ),
    Region(
        "xorazm",
        "Xorazm viloyati",
        "Хорезмская область",
        "Хоразм вилояти",
        "UZ-XO",
        ("xorazm", "хорезм", "хоразм"),
    ),
    Region(
        "qoraqalpogiston",
        "Qoraqalpog‘iston Respublikasi",
        "Республика Каракалпакстан",
        "Қорақалпоғистон Республикаси",
        "UZ-QR",
        ("qoraqalpog'iston", "qoraqalpogiston", "каракалпак", "қорақалпоғистон", "коракалпогистон"),
    ),
)

BY_UZ = {r.uz: r for r in REGIONS}
BY_RU = {r.ru: r for r in REGIONS}
BY_ID = {r.id: r for r in REGIONS}
_APOSTROPHES = re.compile("[‘’ʻʼ`´']")


def resolve(text: str | None) -> str | None:
    """Region id for an id, an exact spelling in any language, or an unambiguous stem; None when unknown."""
    if not text or not text.strip():
        return None
    value = text.strip()
    if value in BY_ID:
        return value
    for r in REGIONS:
        if value in (r.uz, r.ru, r.uz_cyr, r.iso):
            return r.id
    lowered = _APOSTROPHES.sub("'", value.lower())
    hits = {r.id for r in REGIONS for stem in r.stems if stem in lowered}
    return hits.pop() if len(hits) == 1 else None
