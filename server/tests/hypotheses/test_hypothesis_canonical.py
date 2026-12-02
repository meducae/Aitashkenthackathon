"""Canonical form (review N9): floats at 12 significant digits at any scale, tiny magnitudes as zero."""

from __future__ import annotations

from xray.modules.hypotheses.canonical import normalize, sha256_of


def test_canonical_floats_at_significant_digits() -> None:
    assert normalize(13326300.000000002) == normalize(13326300.0)
    assert normalize(0.1 + 0.2) == normalize(0.3)
    assert normalize(1e-15) == 0.0
    assert normalize(-0.0) == 0.0
    assert normalize(123456789012345.67) == 123456789012000.0
    assert normalize(float("nan")) is None
    assert sha256_of({"v": 2.0000000000001}) == sha256_of({"v": 2.0})
    assert sha256_of({"v": 2.001}) != sha256_of({"v": 2.0})
