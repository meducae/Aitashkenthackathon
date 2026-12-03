"""The benchmark at a tiny size: every stage measured, each detector timed per variant and replicate, the JSON
written as it goes. It checks the harness, not the speed."""

from __future__ import annotations

import json
from pathlib import Path

from xray.modules.simulation import benchmark


def test_benchmark_records_every_stage_and_detector(tmp_path: Path) -> None:
    out = tmp_path / "bench.json"
    result = benchmark.run(30, 3, 60, 2, benchmark.FAST_FIRST, out)
    assert result["complete"] and json.loads(out.read_text())["complete"]
    stages = result["stages"]
    assert {"plan_population", "plan_compile", "artefact_setup", "replicates", "store"} <= set(stages)
    assert len(stages["replicates"]["per_replicate"]) == 2
    for variant in result["variants"]:
        timed = stages[f"detectors_{variant}"]
        assert timed["replicates"] and timed["seconds"] >= 0
        screened = set(timed["replicates"][0]["detectors"]) | set(timed["skipped"])
        assert screened == set(benchmark.FAST_FIRST)
    assert all(a["bytes"] > 0 and len(a["sha256"]) == 64 for a in result["artefacts"].values())


def test_the_surveillance_skip_is_one_rule_with_an_uzbek_reason() -> None:
    from xray.modules.simulation.evaluation.detect import SURVEILLANCE_MAX_SERIES, surveillance_skip_reason

    assert surveillance_skip_reason(SURVEILLANCE_MAX_SERIES) is None
    reason = surveillance_skip_reason(SURVEILLANCE_MAX_SERIES + 1)
    assert reason is not None and reason.startswith(f"{SURVEILLANCE_MAX_SERIES + 1} ta seriya > ")
    assert reason.endswith("kunlik kuzatuv hisob ichida tekshirilmadi")
