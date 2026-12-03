"""The action planner: evidence requests from unmet requirements (and, for open results, the document templates that
would distinguish them), ranked deterministically. A rank, never a probability; the system contacts no enterprise and
decides nothing (directive 07)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from xray.contracts.hypotheses import DateRange, EvidenceRequestTemplate, HypothesisVersionOut
from xray.modules.hypotheses.canonical import request_uuid, short_id
from xray.modules.hypotheses.evaluators.base import EvalContext, Outcome

OPEN_ASSESSMENTS = {"INCONCLUSIVE", "MIXED_EVIDENCE", "CONSISTENT_WITH_AVAILABLE_DATA"}


@dataclass
class RequestDraft:
    request_id: str
    request_key: str
    template: EvidenceRequestTemplate
    hypothesis_ids: list[str]
    availability: str
    required_period: DateRange
    required_product_specification: dict[str, Any]
    relevant_enterprise_ids: list[str]
    priority_rank: int
    priority_reason_uz: str
    priority_components: dict[str, int]


def _open(outcome: Outcome) -> bool:
    return outcome.status == "INSUFFICIENT_DATA" or (
        outcome.status == "EVALUATED" and outcome.assessment in OPEN_ASSESSMENTS
    )


def plan_requests(
    ctx: EvalContext,
    chosen: list[str],
    versions: dict[str, HypothesisVersionOut],
    outcomes: dict[str, Outcome],
) -> list[RequestDraft]:
    e = ctx.event
    open_ids = {h for h in chosen if _open(outcomes[h])}
    found: dict[str, tuple[EvidenceRequestTemplate, list[str], str]] = {}
    for hid in chosen:
        out = outcomes[hid]
        if out.status not in ("INSUFFICIENT_DATA", "EVALUATED"):
            continue
        version = versions[hid]
        unmet = {r.requirement_id: r.availability for r in out.requirements if not r.met}
        kinds = {
            s.requirement_id: s.kind
            for s in [*version.required_observations, *version.minimum_data_requirements]
        }
        for template in version.evidence_request_templates:
            wanted = template.requirement_id in unmet
            if not wanted and _open(out) and kinds.get(template.requirement_id) == "document":
                wanted = True
            if not wanted:
                continue
            availability: str = unmet.get(template.requirement_id, template.default_availability)
            if availability == "available_in_snapshot":
                continue
            if template.template_id in found:
                found[template.template_id][1].append(hid)
            else:
                found[template.template_id] = (template, [hid], availability)
    ranked = []
    for template_id, (template, hids, availability) in found.items():
        distinguishing = len(set(template.distinguishes) & open_ids)
        ranked.append(
            (
                (
                    -distinguishing,
                    -template.operational_relevance,
                    -template.practical_availability,
                    template_id,
                ),
                template,
                hids,
                availability,
                distinguishing,
            )
        )
    ranked.sort(key=lambda r: r[0])
    spec = {
        "product_key": e.product_key,
        "product_label": e.product_label,
        "unit": e.unit,
        "price_unit_label": e.price_unit_label,
        **e.product_specification,
    }
    drafts: list[RequestDraft] = []
    for rank, (_, template, hids, availability, distinguishing) in enumerate(ranked, start=1):
        components = {
            "distinguishing": distinguishing,
            "operational": template.operational_relevance,
            "availability": template.practical_availability,
        }
        drafts.append(
            RequestDraft(
                request_id=request_uuid(short_id("rk", e.event_id, template.template_id)),
                request_key=short_id("rk", e.event_id, template.template_id),
                template=template,
                hypothesis_ids=hids,
                availability=availability,
                required_period=DateRange(start=e.baseline_period.start, end=e.observation_end),
                required_product_specification=spec,
                relevant_enterprise_ids=list(e.enterprise_ids),
                priority_rank=rank,
                priority_reason_uz=(
                    f"{distinguishing} ta ochiq gipotezani ajratadi; amaliy ahamiyati "
                    f"{template.operational_relevance}/3; olish imkoni {template.practical_availability}/3."
                ),
                priority_components=components,
            )
        )
    return drafts
