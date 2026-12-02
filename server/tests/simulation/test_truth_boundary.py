"""The hidden truth table is readable only by the evaluation service; detectors never see it.

Static checks over the source tree (AST and text), so a new module that breaks the boundary fails here:
  - only evaluation/truth_store.py names the table (sim.truth_events / truth_events);
  - only evaluation/service.py imports read_truth;
  - no detector module (screening.*, simulation.evaluation.detect, any other module outside the simulation
    lifecycle) imports the truth store at all.
A runtime check runs the detectors on an artefact while the truth store is booby-trapped."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "xray"
STORE = "xray.modules.simulation.evaluation.truth_store"
TABLE_OWNER = SRC / "modules/simulation/evaluation/truth_store.py"
READERS = {SRC / "modules/simulation/evaluation/service.py"}
WRITERS = {SRC / "modules/simulation/runs.py"}  # record_truth in the transaction that marks a run succeeded
SCHEMA = SRC / "db/schema/sim.py"


def modules() -> list[Path]:
    # the schema module and the lead's migrations define the table; everything else is checked
    return sorted(p for p in SRC.rglob("*.py") if p != SCHEMA and "migrations" not in p.parts)


def names_table(path: Path) -> bool:
    """True when code (not a docstring or comment) refers to the table: attribute access `sim.truth_events`, a
    name, or a string constant such as SQL text."""
    tree = ast.parse(path.read_text(), filename=str(path))
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "truth_events":
            return True
        if isinstance(node, ast.Name) and node.id == "truth_events":
            return True
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and "truth_events" in node.value
            and id(node) not in docstrings
        ):
            return True
    return False


def imports(path: Path) -> list[tuple[str, list[str]]]:
    tree = ast.parse(path.read_text(), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            found.append((node.module, [a.name for a in node.names]))
        elif isinstance(node, ast.Import):
            found.extend((a.name, []) for a in node.names)
    return found


def test_only_the_truth_store_names_the_table() -> None:
    offenders = [str(p.relative_to(SRC)) for p in modules() if p != TABLE_OWNER and names_table(p)]
    assert offenders == []


def test_only_the_evaluation_service_reads_the_truth() -> None:
    offenders = []
    for path in modules():
        for module, names in imports(path):
            touches_store = module == STORE or (
                module == "xray.modules.simulation.evaluation" and "truth_store" in names
            )
            if not touches_store or path == TABLE_OWNER:
                continue
            if path in READERS:
                continue
            if path in WRITERS and set(names) <= {"record_truth"}:
                continue
            offenders.append(f"{path.relative_to(SRC)}: {module} {names}")
    assert offenders == []


def test_detector_modules_never_import_the_store_or_the_service() -> None:
    detector_paths = [
        *sorted((SRC / "modules/screening").rglob("*.py")),
        SRC / "modules/simulation/evaluation/detect.py",
    ]
    offenders = []
    for path in detector_paths:
        for module, names in imports(path):
            if "truth" in module or any("truth" in n for n in names) or module.endswith("evaluation.service"):
                offenders.append(f"{path.relative_to(SRC)}: {module} {names}")
        text = path.read_text()
        if "sim.runs" in text or "read_truth" in text:
            offenders.append(f"{path.relative_to(SRC)}: names run metadata or the truth reader")
    assert offenders == []


def test_detectors_run_with_the_truth_store_disabled(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from sim_helpers import make_plan, make_spec

    from xray.contracts.simulation import CoordinationTest
    from xray.modules.simulation.artifacts import ArtifactWriter
    from xray.modules.simulation.engine import simulate_replicate
    from xray.modules.simulation.evaluation import truth_store
    from xray.modules.simulation.evaluation.detect import read_cards, run_detectors_on_artifact

    def trap(*_args, **_kw):  # type: ignore[no-untyped-def]
        raise AssertionError("a detector touched the truth store")

    monkeypatch.setattr(truth_store, "read_truth", trap)
    monkeypatch.setattr(truth_store, "count_truth", trap)
    spec = make_spec(
        horizon_days=90,
        coordination_tests=[
            CoordinationTest(owners=4, product_key="a", start_day=40, duration_days=7, move_pct=8)
        ],
    )
    plan = make_plan(spec)
    writer = ArtifactWriter(plan, 1, "boundary", tmp_path)
    out = simulate_replicate(plan, 0, trace=True)
    writer.write_replicate(out)
    summary = run_detectors_on_artifact(writer.con)
    assert summary["replicates_screened"] == 1
    cards = read_cards(writer.con)
    assert len(cards) >= 1
    with pytest.raises(AssertionError, match="truth store"):
        truth_store.read_truth(None, None)  # type: ignore[arg-type]


def test_the_static_check_catches_code_but_not_prose(tmp_path) -> None:  # type: ignore[no-untyped-def]
    bad = tmp_path / "bad.py"
    bad.write_text(
        '"""Mentions sim.truth_events in prose only."""\nfrom x import sim\nrows = select(sim.truth_events)\n'
    )
    sql = tmp_path / "sql.py"
    sql.write_text('Q = "SELECT * FROM sim.truth_events"\n')
    prose = tmp_path / "prose.py"
    prose.write_text('"""The truth_events table is read elsewhere."""\n# truth_events\nX = 1\n')
    assert names_table(bad) and names_table(sql) and not names_table(prose)
