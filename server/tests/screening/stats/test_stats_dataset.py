"""The statistical services on a real snapshot of the organizer registry (marker `dataset`).

The snapshot is found through XRAY_SNAPSHOT_PATH, else the newest var/analytics/*.duckdb that holds
uzex_registry_sample. The tests skip when none exists (the builder lives in the sources module)."""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest

from xray.contracts.analytics import AnomalyRequest, StructuralChangeRequest
from xray.core.schemas import Provenance
from xray.modules.screening.stats.common import REGISTRY_SAMPLE, REGISTRY_SAMPLE_LABEL
from xray.modules.screening.stats.service import detect_anomalies, detect_structural_changes
from xray.settings import REPO_ROOT
from xray.warehouse.access import AnalyticsContextImpl, fixture_context

pytestmark = pytest.mark.dataset


def _has_registry(path: Path) -> bool:
    try:
        con = duckdb.connect(str(path), read_only=True)
        try:
            row = con.execute(
                "SELECT count(*) FROM meta.datasets WHERE dataset_id = ?", [REGISTRY_SAMPLE]
            ).fetchone()
        finally:
            con.close()
    except duckdb.Error:
        return False
    return bool(row and row[0])


def _find_snapshot() -> Path | None:
    explicit = os.environ.get("XRAY_SNAPSHOT_PATH")
    if explicit:
        return Path(explicit) if Path(explicit).exists() else None
    candidates = sorted((REPO_ROOT / "var" / "analytics").glob("*.duckdb"), key=lambda p: p.stat().st_mtime)
    return next((p for p in reversed(candidates) if _has_registry(p)), None)


@pytest.fixture(scope="module")
def real_ctx() -> Iterator[AnalyticsContextImpl]:
    path = _find_snapshot()
    if path is None:
        pytest.skip("no real snapshot with uzex_registry_sample (set XRAY_SNAPSHOT_PATH or build one)")
    context = fixture_context(str(path), snapshot_id="snp_real")
    yield context
    context.close()


@pytest.fixture(scope="module")
def top_product(real_ctx: AnalyticsContextImpl) -> str:
    row = (
        real_ctx.duck()
        .execute(
            "SELECT product_key FROM norm.product_keys WHERE dataset_id = ? ORDER BY n_deals DESC, product_key LIMIT 1",
            [REGISTRY_SAMPLE],
        )
        .fetchone()
    )
    assert row is not None
    return str(row[0])


def test_anomalies_on_the_registry(real_ctx, top_product, wire_clean) -> None:  # type: ignore[no-untyped-def]
    started = time.perf_counter()
    result = detect_anomalies(real_ctx, AnomalyRequest(product_key=[top_product]))
    assert time.perf_counter() - started < 5.0
    wire_clean(result)
    assert result.context.dataset_label == REGISTRY_SAMPLE_LABEL
    assert result.context.provenance == Provenance.organizer_fictional
    assert result.eligibility.eligible
    assert any("o‘ylab topilgan" in text for text in result.quality.limitations)


def test_structural_changes_on_the_registry(real_ctx, top_product, wire_clean) -> None:  # type: ignore[no-untyped-def]
    for method in ("pelt", "cusum"):
        started = time.perf_counter()
        result = detect_structural_changes(
            real_ctx, StructuralChangeRequest(product_key=[top_product], method=method)
        )
        assert time.perf_counter() - started < 5.0
        wire_clean(result)
        assert result.eligibility.eligible
        periods = result.table("diagnostics").rows[0][1]
        assert result.fact("change_points").value <= periods // 8
