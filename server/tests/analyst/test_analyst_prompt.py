"""What the system prompt tells the model about data it does not have (xray-fiscal, decision 43): the manually
entered receipts are a sample without a tool, and no Soliq or FAIR PRICE connection exists or may be claimed."""

from __future__ import annotations

import pytest

from xray.modules.analyst.prompt import system_prompt


@pytest.mark.parametrize("mode", ["standard", "deep"])
def test_the_prompt_states_the_fiscal_data_precisely(mode: str) -> None:
    text = " ".join(system_prompt(mode).split())
    assert "small sample that analysts entered by hand from the official receipt check page" in text
    assert "you have no tool over them" in text
    assert "Authorized access to Soliq data and FAIR PRICE or cashback data is not available" in text
    assert "Never claim or imply a connection to Soliq or FAIR PRICE" in text


@pytest.mark.parametrize("mode", ["standard", "deep"])
def test_the_registry_sample_is_named_namuna_and_never_fabricated(mode: str) -> None:
    # a live answer called the registry's deals "to‘qilgan" from the prompt's "invented"; judges must not see it
    text = " ".join(system_prompt(mode).split())
    assert "invented" not in text
    assert "namuna ma’lumot" in text
    assert "never describe it or its deals as to‘qima, to‘qilgan, soxta or uydirma" in text
