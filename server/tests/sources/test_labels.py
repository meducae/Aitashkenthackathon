"""Display labels in Uzbek Latin (sources/labels.py): the source's text stays verbatim beside them."""

from __future__ import annotations

import re

import pytest

from xray.modules.sources.adapters.public import NARXSTAT_PRODUCTS, NARXTAHLIL_PRODUCTS
from xray.modules.sources.labels import display_label, transliterate, typeset_apostrophes


@pytest.mark.parametrize(
    ("product_id", "text", "label", "basis"),
    [
        # our catalogue: the same flour grade has one name whatever the source writes
        ("flour", "Ун (1-нав)", "Bug‘doy uni (1-nav)", "catalogue"),  # narxtahlil column header
        ("flour", "Birinchi navli bug'doy uni", "Bug‘doy uni (1-nav)", "catalogue"),  # narx.stat.uz
        ("flour", "1-navli bug'doy uni", "Bug‘doy uni (1-nav)", "catalogue"),  # SIAT
        ("flour", "Oliy navli bug'doy uni", "Bug‘doy uni (oliy nav)", "catalogue"),
        ("sugar", "Шакар", "Shakar", "catalogue"),  # transliterated, and it is the catalogue's name
        ("beef", "Mol go'shti", "Mol go‘shti", "catalogue"),
        ("sugar", None, "Shakar", "catalogue"),  # no text: the product's name
        # the source's own Latin, apostrophes typeset
        ("bread", "1-navli bug'doy unidan non", "1-navli bug‘doy unidan non", "source"),
        ("sugar", "Shakar (TS-2 toifali)", "Shakar (TS-2 toifali)", "source"),
        # Cyrillic converted letter by letter; a Latin letter is never changed (42,5H stays H)
        ("cement", "Портландцемент PS II/A-O 42,5H (qoplarda)", "Portlandsement PS II/A-O 42,5H (qoplarda)",
         "transliteration"),
        ("rebar", "Арматура 12mm A400", "Armatura 12mm A400", "transliteration"),
        # a Russian catalogue name at the start reads as the Uzbek catalogue name; the rest is transliterated after it
        ("wheat", "Пшеница 3 класс Саттор Эшчон ф/х", "Bug‘doy · 3 klass Sattor Eshchon f/x", "transliteration"),
        ("ammonium_nitrate", "Аммиачная селитра марки «Б», в мешках", "Ammiak selitrasi · marki «B», v meshkax",
         "transliteration"),
        ("lpg", "Сжиженный газ", "Suyultirilgan gaz", "catalogue"),
        # a name that already transliterates to the Uzbek one is left as it was
        ("urea", "Карбамид Б маркали", "Karbamid B markali", "transliteration"),
        # not at the start: no catalogue title is guessed
        ("wheat", "Твердая пшеница", "Tverdaya pshenitsa", "transliteration"),
        ("poultry", "Товуқ гўшти", "Tovuq go‘shti", "transliteration"),
        # a Cyrillic look-alike inside a Latin word becomes the Latin letter it looks like
        ("gasoline", "Аvtobenzin А-92 K5", "Avtobenzin A-92 K5", "transliteration"),
        ("flour", "Bug‘doy uni 1 nаv", "Bug‘doy uni 1 nav", "transliteration"),
        ("diesel", "Dizel yoqilg'isi EVRO EKO К-4 (litr)", "Dizel yoqilg‘isi EVRO EKO K-4 (litr)", "transliteration"),
    ],
)  # fmt: skip
def test_display_label(product_id: str, text: str | None, label: str, basis: str) -> None:
    out = display_label(product_id, text)
    assert (out.text, out.basis) == (label, basis)
    assert out.source_text == (text or "")  # verbatim


@pytest.mark.parametrize(
    ("cyrillic", "latin"),
    [
        ("Ўзбекистон", "O‘zbekiston"), ("Ғалла", "G‘alla"), ("Ҳудуд", "Hudud"), ("Кунгабоқар ёғи", "Kungaboqar yog‘i"),
        ("Евро", "Yevro"), ("поезд", "poyezd"), ("цемент", "sement"), ("Самарқанд ҳокимияти", "Samarqand hokimiyati"),
        ("ШАКАР", "SHAKAR"), ("Шакар", "Shakar"), ("съезд", "s’yezd"), ("Юк", "Yuk"), ("ЧЕК", "CHEK"),
    ],
)  # fmt: skip
def test_uzbek_cyrillic_to_latin(cyrillic: str, latin: str) -> None:
    assert transliterate(cyrillic) == latin


@pytest.mark.parametrize(
    ("text", "typeset"),
    [
        ("Sariyog' va qo'y go'shti", "Sariyog‘ va qo‘y go‘shti"), ("ma'lumot, sur'at", "ma’lumot, sur’at"),
        ("o'g'it", "o‘g‘it"), ("oʼzbek", "o‘zbek"), ("Bug‘doy", "Bug‘doy"), ("ma’lumot", "ma’lumot"),
        ("'Zero' sort", "'Zero' sort"), ("go' shti", "go' shti"), ("12'5", "12'5"),  # quotes, not letters
    ],
)  # fmt: skip
def test_apostrophes(text: str, typeset: str) -> None:
    assert typeset_apostrophes(text) == typeset


def test_mixed_words_and_empty_texts() -> None:
    # a Cyrillic letter with no Latin twin in an otherwise Latin word: the whole word is read as Cyrillic
    assert transliterate("Shакар") == "Shakar"
    assert transliterate("съезд") == "s’yezd"  # ъ gives ’, and it stays ’
    # a text that transliterates to nothing falls back to the catalogue name
    assert (display_label("sugar", "ь").text, display_label("sugar", "ь").basis) == ("Shakar", "catalogue")


def test_every_known_source_name_gets_a_latin_label() -> None:
    names = [(pid, col) for col, (pid, _) in NARXTAHLIL_PRODUCTS.items()]
    names += [(pid, name) for pid, name in NARXSTAT_PRODUCTS.values()]
    for product_id, name in names:
        label = display_label(product_id, name)
        assert label.text and not re.search(r"[Ѐ-ӿ]", label.text), (name, label)
        assert "'" not in label.text, (name, label)
