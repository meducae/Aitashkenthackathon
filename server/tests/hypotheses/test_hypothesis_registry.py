"""The registry is versioned data: every hypothesis H01-H14 once, hashed definitions, consistent references."""

from __future__ import annotations

import json
import shutil
import typing
from pathlib import Path

import pytest

from xray.contracts.hypotheses import EventType
from xray.db.schema.ana import SIGNAL_KINDS
from xray.modules.hypotheses import engine
from xray.modules.hypotheses.registry import DEFINITIONS_DIR, EVALUATION_ORDER, load_from, load_registry


def test_every_hypothesis_once_with_one_active_version() -> None:
    registry = load_registry()
    assert registry.ids() == [f"H{i:02d}" for i in range(1, 15)]
    assert sorted(EVALUATION_ORDER) == registry.ids()
    for hid in registry.ids():
        version = registry.active(hid)
        assert version.hypothesis_id == hid
        assert len(version.content_sha256) == 64
        assert version.evidence_request_templates, hid  # every hypothesis can ask for what it lacks


def test_gates_are_data() -> None:
    registry = load_registry()
    assert registry.active("H07").gates == ["H01", "H02", "H05", "H10", "H11"]
    assert registry.active("H14").gates == ["H10", "H11"]


def test_changed_definition_changes_its_hash(tmp_path: Path) -> None:
    for path in DEFINITIONS_DIR.glob("H*.json"):
        shutil.copy(path, tmp_path / path.name)
    before = load_from(tmp_path).active("H12").content_sha256
    raw = json.loads((tmp_path / "H12.json").read_text(encoding="utf-8"))
    raw["versions"][0]["supporting_conditions_uz"].append("o‘zgartirilgan")
    (tmp_path / "H12.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    assert load_from(tmp_path).active("H12").content_sha256 != before


def superseding(directory: Path, hypothesis_id: str, version: str) -> dict[str, typing.Any]:
    """Copy the definitions into `directory` and add `version` of `hypothesis_id` as a copy of its active entry,
    the published entries left byte-identical. Returns the published active entry."""
    for path in DEFINITIONS_DIR.glob("H*.json"):
        shutil.copy(path, directory / path.name)
    raw = json.loads((directory / f"{hypothesis_id}.json").read_text(encoding="utf-8"))
    current = load_registry().active(hypothesis_id).version
    base = next(v for v in raw["versions"] if v["version"] == current)
    raw["versions"].insert(0, {**base, "version": version})
    (directory / f"{hypothesis_id}.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return dict(base)


def test_a_newer_version_supersedes_the_published_one_with_its_hash_unchanged(tmp_path: Path) -> None:
    """Final round: retiring by supersession keeps the published hash (the stored identity and old runs'
    definition_sha256); exactly one version stays active."""
    published = load_registry().active("H14")
    superseding(tmp_path, "H14", "9.0.0")
    registry = load_from(tmp_path)
    assert registry.active("H14").version == "9.0.0"
    retired = registry.version("H14", published.version)
    assert retired.status == "retired" and retired.content_sha256 == published.content_sha256
    assert [v.status for v in registry.get("H14").versions].count("active") == 1


def test_unknown_reference_is_refused(tmp_path: Path) -> None:
    for path in DEFINITIONS_DIR.glob("H*.json"):
        shutil.copy(path, tmp_path / path.name)
    raw = json.loads((tmp_path / "H01.json").read_text(encoding="utf-8"))
    raw["versions"][0]["alternative_hypothesis_ids"].append("H99")
    (tmp_path / "H01.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="H99"):
        load_from(tmp_path)


def test_signal_kinds_map_to_event_types() -> None:
    mapping = json.loads((DEFINITIONS_DIR.parent / "event_types.json").read_text(encoding="utf-8"))["kinds"]
    assert set(mapping) == set(SIGNAL_KINDS)
    allowed = set(typing.get_args(EventType))
    for kind, rule in mapping.items():
        targets = list(rule.get("by_direction", {}).values()) or [rule["event_type"]]
        for target in targets:
            assert target is None or target in allowed, kind
            if target is None:
                assert rule["reason_uz"], kind


def test_every_active_method_has_its_code_version() -> None:
    assert engine.method_mismatches(load_registry()) == []


def test_a_method_version_the_code_does_not_have_is_reported(tmp_path: Path) -> None:
    for source in DEFINITIONS_DIR.glob("H*.json"):
        shutil.copy(source, tmp_path / source.name)
    path = tmp_path / "H08.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for version in data["versions"]:
        version["method_version"] = "9.9.9"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert engine.method_mismatches(load_from(tmp_path)) == [
        "H08 1.0.0: ownership.within_between registry 9.9.9, code 1.0.0"
    ]
