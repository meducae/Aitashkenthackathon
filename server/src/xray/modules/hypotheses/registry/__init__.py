"""The hypothesis registry: versioned definitions as data (one JSON file per hypothesis). Each version carries its
methodology version and the sha256 of its canonical definition; a run records the versions it used, so an
assessment is always reproducible against the definition that produced it.

A published file entry never changes: its hash is the stored identity of that version. A newer version supersedes it:
the newest entry a file marks active is the active version, and the older ones are retired in memory with their
published hash unchanged. Seeding records the retirement (hyp.hypothesis_version_retirements)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from xray.contracts.hypotheses import HypothesisDefinitionOut, HypothesisVersionOut
from xray.core.errors import NotFound
from xray.modules.hypotheses.canonical import sha256_of

DEFINITIONS_DIR = Path(__file__).parent / "definitions"
METHODOLOGY_VERSION = "hypotheses/1.0.0"
# Evaluation order: integrity and comparability first (they gate the economic readings), then the explanation
# engine, the screening structure, the exchange-only tests and the record-based hypotheses.
EVALUATION_ORDER = (
    "H14",
    "H07",
    "H01",
    "H02",
    "H03",
    "H05",
    "H08",
    "H10",
    "H11",
    "H04",
    "H13",
    "H06",
    "H09",
    "H12",
)


@dataclass(frozen=True)
class Registry:
    definitions: dict[str, HypothesisDefinitionOut]

    def ids(self) -> list[str]:
        return sorted(self.definitions)

    def active(self, hypothesis_id: str) -> HypothesisVersionOut:
        definition = self.get(hypothesis_id)
        for version in definition.versions:
            if version.status == "active":
                return version
        raise NotFound(f"«{hypothesis_id}» gipotezasining faol versiyasi yo‘q.", code="hypothesis_not_found")

    def version(self, hypothesis_id: str, version: str) -> HypothesisVersionOut:
        for v in self.get(hypothesis_id).versions:
            if v.version == version:
                return v
        raise NotFound(
            f"«{hypothesis_id}» gipotezasining {version} versiyasi yo‘q.", code="hypothesis_not_found"
        )

    def get(self, hypothesis_id: str) -> HypothesisDefinitionOut:
        definition = self.definitions.get(hypothesis_id)
        if definition is None:
            raise NotFound(f"«{hypothesis_id}» gipotezasi reyestrda yo‘q.", code="hypothesis_not_found")
        return definition

    def versions_used(self, ids: list[str]) -> dict[str, str]:
        return {h: self.active(h).version for h in sorted(ids)}


def _version(hypothesis_id: str, family: str, raw: dict[str, Any]) -> HypothesisVersionOut:
    body = {"hypothesis_id": hypothesis_id, "family": family, **raw}
    return HypothesisVersionOut.model_validate({**body, "content_sha256": sha256_of(body)})


def _check(definitions: dict[str, HypothesisDefinitionOut]) -> None:
    known = set(definitions)
    for hid, definition in definitions.items():
        for v in definition.versions:
            requirements = {
                r.requirement_id for r in [*v.required_observations, *v.minimum_data_requirements]
            }
            if len(requirements) != len(v.required_observations) + len(v.minimum_data_requirements):
                raise ValueError(f"{hid} {v.version}: duplicate requirement ids")
            if any(not r.startswith(f"{hid}.") for r in requirements):
                raise ValueError(f"{hid} {v.version}: requirement ids must start with {hid}.")
            templates = [t.template_id for t in v.evidence_request_templates]
            if len(set(templates)) != len(templates) or any(not t.startswith(f"{hid}.") for t in templates):
                raise ValueError(f"{hid} {v.version}: template ids must be unique and start with {hid}.")
            for t in v.evidence_request_templates:
                if t.requirement_id not in requirements:
                    raise ValueError(f"{t.template_id}: unknown requirement {t.requirement_id}")
            refs = {
                *v.alternative_hypothesis_ids,
                *v.gates,
                *(d for t in v.evidence_request_templates for d in t.distinguishes),
            }
            if refs - known:
                raise ValueError(f"{hid} {v.version}: unknown hypotheses {sorted(refs - known)}")
            if v.methodology_version != METHODOLOGY_VERSION and v.status == "active":
                raise ValueError(f"{hid} {v.version}: active version must follow {METHODOLOGY_VERSION}")
        if sum(1 for v in definition.versions if v.status == "active") != 1:
            raise ValueError(f"{hid}: exactly one active version")
    if set(EVALUATION_ORDER) != known:
        raise ValueError("EVALUATION_ORDER must list every hypothesis once")


def load_from(directory: Path) -> Registry:
    definitions: dict[str, HypothesisDefinitionOut] = {}
    for path in sorted(directory.glob("H*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        hid = str(raw["hypothesis_id"])
        if path.stem != hid:
            raise ValueError(f"{path.name}: file name must be the hypothesis id")
        versions = [_version(hid, str(raw["family"]), v) for v in raw["versions"]]
        versions.sort(key=lambda v: tuple(int(x) for x in v.version.split(".")), reverse=True)
        newest = next((v for v in versions if v.status == "active"), None)
        versions = [  # superseded: retired here, the published entry (and its hash) left as it is
            v.model_copy(update={"status": "retired"}) if v.status == "active" and v is not newest else v
            for v in versions
        ]
        active = newest or versions[0]
        definitions[hid] = HypothesisDefinitionOut(
            hypothesis_id=hid,
            family=str(raw["family"]),
            title_uz=active.title_uz,
            current_version=active.version,
            versions=versions,
        )
    _check(definitions)
    return Registry(definitions)


@lru_cache(maxsize=1)
def load_registry() -> Registry:
    return load_from(DEFINITIONS_DIR)
