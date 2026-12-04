"""What the system prompt tells the model about data it does not have (xray-fiscal, decision 43): the manually
entered receipts are a sample without a tool, and no Soliq or FAIR PRICE connection exists or may be claimed."""

from __future__ import annotations

import json
import re

import pytest

from xray.modules.analyst.prompt import emit_block_definition, system_prompt
from xray.modules.analyst.tool_schema import define_tool
from xray.modules.analyst.tools import all_tools

SAMPLE_LABEL = "«Sintetik baholash — tashkilotchi namunasi»"
# words judges must never read about the organizer sample (the user's order); apostrophe variants are folded first
_NEVER = re.compile(r"invent|fabricat|fiction|fake|to'qi(ma|lgan)|soxta|uydirma", re.IGNORECASE)


def _folded(text: str) -> str:
    return text.translate(str.maketrans(dict.fromkeys("‘’ʻʼ`", "'")))


@pytest.mark.parametrize("mode", ["standard", "deep"])
def test_the_prompt_states_the_fiscal_data_precisely(mode: str) -> None:
    text = " ".join(system_prompt(mode).split())
    assert "small sample that analysts entered by hand from the official receipt check page" in text
    assert "you have no tool over them" in text
    assert "Authorized access to Soliq data and FAIR PRICE or cashback data is not available" in text
    assert "Never claim or imply a connection to Soliq or FAIR PRICE" in text


@pytest.mark.parametrize("mode", ["standard", "deep"])
def test_the_registry_sample_has_its_canonical_label_and_is_never_fabricated(mode: str) -> None:
    # a live answer called the registry's deals "to‘qilgan" from the prompt's "invented"; judges must not see it
    text = " ".join(system_prompt(mode).split())
    assert "invented" not in text
    assert f"In Uzbek call it {SAMPLE_LABEL}" in text
    assert 'never "namuna ma’lumot" (that label belongs to demo: true results)' in text
    assert "never describe it or its deals as to‘qima, to‘qilgan, soxta or uydirma" in text


def test_no_tool_definition_describes_the_sample_as_invented() -> None:
    # the model reads every tool's description and input schema, and the screen shows each tool's label
    definitions = [define_tool(spec.name, spec.purpose, spec.input_model) for spec, _ in all_tools()]
    labels = {spec.name: spec.label_uz for spec, _ in all_tools()}
    assert len(definitions) >= 20
    for definition in [*definitions, emit_block_definition()]:
        sent = _folded(definition.description + json.dumps(definition.input_schema, ensure_ascii=False))
        assert not _NEVER.search(sent), (definition.name, _NEVER.search(sent))
        assert not _NEVER.search(_folded(labels.get(definition.name, ""))), definition.name
        if "synthetic_evaluation" in definition.description:
            assert SAMPLE_LABEL in definition.description, definition.name


@pytest.mark.parametrize("mode", ["standard", "deep"])
def test_no_answer_uses_the_fabrication_words(mode: str) -> None:
    # the live regression pass (factor_explanation) answered «… uni to‘qib chiqarmayman»; judges must never read it
    text = " ".join(system_prompt(mode).split())
    assert "never write to‘qima, to‘qib, to‘qilgan, soxta or uydirma anywhere in an answer" in text
    assert '"taxmin qilmayman"' in text
