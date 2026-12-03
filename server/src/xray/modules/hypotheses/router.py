"""Hypotheses REST (/api/v1), per the endpoint table of xray.contracts.hypotheses. Case access is checked by
investigations.api inside the service; the route permission is the first gate."""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import Connection

from xray.contracts.hypotheses import (
    AnalystEvidenceCreate,
    AnalystEvidenceOut,
    AnalystEvidenceWithdraw,
    CounterfactualCompareRequest,
    CounterfactualComparison,
    CounterfactualSpec,
    EvaluateRequest,
    EvaluationReview,
    EvidenceGraph,
    EvidenceRequest,
    EvidenceRequestReview,
    HypothesisDefinitionOut,
    HypothesisEvaluation,
    HypothesisMatrix,
    HypothesisReport,
    HypothesisRunOut,
    HypothesisRunSummary,
    MarketEvent,
    MarketEventSource,
    ObservedExpected,
    RecalculateRequest,
    RecommendedActions,
)
from xray.core.db import DB
from xray.core.errors import NotFound
from xray.core.schemas import JobRef, Page
from xray.modules.hypotheses import counterfactual, observed, service
from xray.modules.iam.deps import client_ip, require
from xray.modules.iam.service import Principal
from xray.modules.investigations.api import Actor, actor_for
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter(tags=["hypotheses"])
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
OptionalId = Annotated[str | None, Query(max_length=64)]


def _actor(principal: Principal, request: Request) -> Actor:
    return actor_for(principal, client_ip(request))


def _case(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as exc:
        raise NotFound("Tekshiruv topilmadi.", code="case_not_found") from exc


@router.get(
    "/hypotheses/registry", response_model=list[HypothesisDefinitionOut], summary="Gipotezalar registri"
)
def get_registry(principal: Principal = Depends(require("market.read"))) -> list[HypothesisDefinitionOut]:
    return service.registry_list()


@router.get(
    "/hypotheses/registry/{hypothesis_id}",
    response_model=HypothesisDefinitionOut,
    summary="Gipoteza versiyalari",
)
def get_registry_item(
    hypothesis_id: str, principal: Principal = Depends(require("market.read"))
) -> HypothesisDefinitionOut:
    return service.registry_get(hypothesis_id)


@router.post("/market-events/normalize", response_model=MarketEvent, summary="Voqeani oldindan ko‘rish")
def post_normalize(
    body: MarketEventSource,
    request: Request,
    principal: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> MarketEvent:
    return service.preview_event(conn, _actor(principal, request), ctx, body)


@router.post(
    "/cases/{case_id}/market-events", response_model=MarketEvent, status_code=201, summary="Voqeani saqlash"
)
def post_event(
    case_id: str,
    body: MarketEventSource,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> MarketEvent:
    return service.create_event(conn, _actor(principal, request), ctx, _case(case_id), body)


@router.get("/cases/{case_id}/market-events", response_model=Page[MarketEvent], summary="Tekshiruv voqealari")
def get_events(
    case_id: str,
    request: Request,
    limit: Limit = 50,
    offset: Offset = 0,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> Page[MarketEvent]:
    return service.list_events(conn, _actor(principal, request), _case(case_id), limit, offset)


@router.get(
    "/cases/{case_id}/market-events/{event_id}/observed-expected",
    response_model=ObservedExpected,
    summary="Kuzatilgan va kutilgan harakat",
)
def get_observed_expected(
    case_id: str,
    event_id: str,
    request: Request,
    run_id: OptionalId = None,
    frame: date | None = Query(None, description="Replay frame: recorded observations dated on or before it"),
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> ObservedExpected:
    return observed.observed_expected(
        conn, _actor(principal, request), _case(case_id), event_id, run_id, frame
    )


@router.post(
    "/cases/{case_id}/hypotheses/evaluate",
    response_model=HypothesisRunOut | JobRef,
    status_code=201,
    summary="Gipotezalarni baholash",
)
def post_evaluate(
    case_id: str,
    body: EvaluateRequest,
    request: Request,
    response: Response,
    principal: Principal = Depends(require("cases.edit")),
    conn: Connection = DB,
) -> HypothesisRunOut | JobRef:
    out = service.evaluate(conn, _actor(principal, request), _case(case_id), body)
    if isinstance(out, JobRef):
        response.status_code = 202
    return out


@router.post(
    "/cases/{case_id}/hypotheses/recalculate",
    response_model=HypothesisRunOut,
    status_code=201,
    summary="Qayta hisoblash",
)
def post_recalculate(
    case_id: str,
    body: RecalculateRequest,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    conn: Connection = DB,
) -> HypothesisRunOut:
    return service.recalculate(conn, _actor(principal, request), _case(case_id), body)


@router.get("/cases/{case_id}/hypotheses", response_model=HypothesisMatrix, summary="Gipotezalar matritsasi")
def get_matrix(
    case_id: str,
    request: Request,
    event_id: OptionalId = None,
    run_id: OptionalId = None,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> HypothesisMatrix:
    return service.matrix(conn, _actor(principal, request), _case(case_id), event_id, run_id)


@router.get(
    "/cases/{case_id}/hypotheses/report", response_model=HypothesisReport, summary="Gipotezalar hisoboti"
)
def get_report(
    case_id: str,
    request: Request,
    run_id: OptionalId = None,
    event_id: OptionalId = None,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> HypothesisReport:
    return service.report(conn, _actor(principal, request), _case(case_id), run_id, event_id)


@router.get(
    "/cases/{case_id}/hypotheses/{hypothesis_id}",
    response_model=Page[HypothesisEvaluation],
    summary="Gipoteza baholari tarixi",
)
def get_history(
    case_id: str,
    hypothesis_id: str,
    request: Request,
    event_id: OptionalId = None,
    limit: Limit = 50,
    offset: Offset = 0,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> Page[HypothesisEvaluation]:
    return service.history(
        conn, _actor(principal, request), _case(case_id), hypothesis_id, event_id, limit, offset
    )


@router.get(
    "/cases/{case_id}/hypothesis-runs", response_model=Page[HypothesisRunSummary], summary="Baholash runlari"
)
def get_runs(
    case_id: str,
    request: Request,
    event_id: OptionalId = None,
    limit: Limit = 50,
    offset: Offset = 0,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> Page[HypothesisRunSummary]:
    return service.list_runs(conn, _actor(principal, request), _case(case_id), event_id, limit, offset)


@router.get(
    "/hypothesis-evaluations/{evaluation_id}", response_model=HypothesisEvaluation, summary="Gipoteza bahosi"
)
def get_evaluation(
    evaluation_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> HypothesisEvaluation:
    return service.get_evaluation(conn, _actor(principal, request), evaluation_id)


@router.get(
    "/hypothesis-evaluations/{evaluation_id}/evidence", response_model=EvidenceGraph, summary="Baho dalillari"
)
def get_evaluation_evidence(
    evaluation_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> EvidenceGraph:
    return service.evaluation_evidence(conn, _actor(principal, request), evaluation_id)


@router.get("/cases/{case_id}/evidence-graph", response_model=EvidenceGraph, summary="Dalillar grafi")
def get_graph(
    case_id: str,
    request: Request,
    run_id: OptionalId = None,
    event_id: OptionalId = None,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> EvidenceGraph:
    return service.evidence_graph(conn, _actor(principal, request), _case(case_id), run_id, event_id)


@router.get(
    "/cases/{case_id}/missing-evidence",
    response_model=list[EvidenceRequest],
    summary="Yetishmayotgan dalillar",
)
def get_missing(
    case_id: str,
    request: Request,
    run_id: OptionalId = None,
    event_id: OptionalId = None,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> list[EvidenceRequest]:
    return service.missing_evidence(conn, _actor(principal, request), _case(case_id), run_id, event_id)


@router.get(
    "/cases/{case_id}/recommended-actions",
    response_model=RecommendedActions,
    summary="Tavsiya etilgan harakatlar",
)
def get_actions(
    case_id: str,
    request: Request,
    run_id: OptionalId = None,
    event_id: OptionalId = None,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> RecommendedActions:
    return service.recommended_actions(conn, _actor(principal, request), _case(case_id), run_id, event_id)


@router.post(
    "/cases/{case_id}/hypothesis-records",
    response_model=AnalystEvidenceOut,
    status_code=201,
    summary="Tahlilchi yozuvi",
)
def post_record(
    case_id: str,
    body: AnalystEvidenceCreate,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    conn: Connection = DB,
) -> AnalystEvidenceOut:
    return service.create_record(conn, _actor(principal, request), _case(case_id), body)


@router.get(
    "/cases/{case_id}/hypothesis-records",
    response_model=Page[AnalystEvidenceOut],
    summary="Tahlilchi yozuvlari",
)
def get_records(
    case_id: str,
    request: Request,
    limit: Limit = 50,
    offset: Offset = 0,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> Page[AnalystEvidenceOut]:
    return service.list_records(conn, _actor(principal, request), _case(case_id), limit, offset)


@router.post(
    "/hypothesis-records/{record_id}/withdraw",
    response_model=AnalystEvidenceOut,
    summary="Yozuvni qaytarib olish",
)
def post_withdraw(
    record_id: str,
    body: AnalystEvidenceWithdraw,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    conn: Connection = DB,
) -> AnalystEvidenceOut:
    return service.withdraw_record(conn, _actor(principal, request), record_id, body)


@router.post(
    "/evidence-requests/{request_id}/review",
    response_model=EvidenceRequest,
    summary="Dalil so‘rovini ko‘rib chiqish",
)
def post_request_review(
    request_id: str,
    body: EvidenceRequestReview,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    conn: Connection = DB,
) -> EvidenceRequest:
    return service.review_request(conn, _actor(principal, request), request_id, body)


@router.post(
    "/hypothesis-evaluations/{evaluation_id}/review",
    response_model=HypothesisEvaluation,
    summary="Bahoga izoh yoki qaror",
)
def post_evaluation_review(
    evaluation_id: str,
    body: EvaluationReview,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    conn: Connection = DB,
) -> HypothesisEvaluation:
    return service.review_evaluation(conn, _actor(principal, request), evaluation_id, body)


@router.post(
    "/hypothesis-evaluations/{evaluation_id}/counterfactual",
    response_model=CounterfactualSpec,
    status_code=201,
    summary="Kontrfaktual senariy",
)
def post_counterfactual(
    evaluation_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    conn: Connection = DB,
) -> CounterfactualSpec:
    return counterfactual.issue_spec(conn, _actor(principal, request), evaluation_id)


@router.post(
    "/hypothesis-evaluations/{evaluation_id}/counterfactual/compare",
    response_model=CounterfactualComparison,
    status_code=201,
    summary="Kontrfaktual taqqoslash",
)
def post_counterfactual_compare(
    evaluation_id: str,
    body: CounterfactualCompareRequest,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    conn: Connection = DB,
) -> CounterfactualComparison:
    return counterfactual.compare_runs(conn, _actor(principal, request), evaluation_id, body)
