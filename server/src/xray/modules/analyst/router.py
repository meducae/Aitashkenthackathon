"""/api/v1/analyst: research sessions, the streamed turn (SSE), runs, stored results, export, status, suggestions.

Every route needs `ai.use`; sessions, runs and results are owner-scoped in the store. The turn endpoint writes the
user turn, the assistant turn and the run in the request transaction (committed before the stream starts) and then
streams the run's events; the run writes its own progress in short transactions."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import Connection

from xray.contracts.analyst import (
    AnalystContext,
    AnalystStatus,
    ResolvedContext,
    RunOut,
    SessionCreate,
    SessionDetail,
    SessionOut,
    SessionPatch,
    SessionSummary,
    StoredResult,
    Suggestion,
    TurnCreate,
)
from xray.core.db import DB, get_engine
from xray.core.errors import Forbidden, NotFound, ServiceUnavailable, TooManyRequests
from xray.core.logging import request_id_var
from xray.core.schemas import Page
from xray.core.timeutil import tashkent_today, utcnow
from xray.modules.analyst import context as contexts
from xray.modules.analyst import export, results, store, suggestions
from xray.modules.analyst.config import AnalystConfig, get_analyst_config
from xray.modules.analyst.prompt import history_text
from xray.modules.analyst.provider import LLMClient, ModelCatalog, client_for, provider_status, user_ref
from xray.modules.analyst.runner import AnalystRun, RunInput, cancel_active, sse_lines
from xray.modules.analyst.tools import all_tools
from xray.modules.audit import service as audit
from xray.modules.iam.deps import client_ip, require
from xray.modules.iam.service import Principal
from xray.settings import get_settings

router = APIRouter(prefix="/analyst", tags=["analyst"])
USE = "ai.use"
_CATALOG = ModelCatalog()


def analyst_config() -> AnalystConfig:
    return get_analyst_config()


def llm_client_factory(cfg: AnalystConfig = Depends(analyst_config)) -> Any:
    """The provider client factory. Outside production `XRAY_ANALYST_REPLAY_DIR` selects the recorded provider
    (no API key); tests override this dependency."""
    if cfg.replaying and cfg.replay_dir:
        from pathlib import Path

        from xray.modules.analyst.replay import ReplayClient, load_dir

        fixtures = load_dir(Path(cfg.replay_dir))
        return lambda _cfg: ReplayClient(fixtures, delay_s=0.02)
    return client_for


def model_catalog() -> ModelCatalog:
    return _CATALOG


# ----------------------------------------------------------------------------------------------------- sessions


@router.post("/sessions", response_model=SessionOut, status_code=201, summary="Yangi tahlil sessiyasi")
def create_session(
    body: SessionCreate, principal: Principal = Depends(require(USE)), conn: Connection = DB
) -> SessionOut:
    return store.create_session(conn, str(principal.user_id), body.title, body.state)


@router.get("/sessions", response_model=Page[SessionSummary], summary="Tahlil sessiyalari (qidiruv bilan)")
def list_sessions(
    q: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    principal: Principal = Depends(require(USE)),
    conn: Connection = DB,
) -> Page[SessionSummary]:
    return store.list_sessions(conn, str(principal.user_id), q, limit, offset)


@router.get("/sessions/{session_id}", response_model=SessionDetail, summary="Sessiya va uning savollari")
def get_session(
    session_id: str, principal: Principal = Depends(require(USE)), conn: Connection = DB
) -> SessionDetail:
    return store.session_detail(conn, str(principal.user_id), session_id)


@router.patch("/sessions/{session_id}", response_model=SessionOut, summary="Sessiya nomi yoki doirasi")
def patch_session(
    session_id: str, body: SessionPatch, principal: Principal = Depends(require(USE)), conn: Connection = DB
) -> SessionOut:
    return store.patch_session(conn, str(principal.user_id), session_id, body.title, body.state)


@router.delete("/sessions/{session_id}", status_code=204, summary="Sessiyani o‘chirish")
def delete_session(
    session_id: str, principal: Principal = Depends(require(USE)), conn: Connection = DB
) -> Response:
    store.delete_session(conn, str(principal.user_id), session_id)
    return Response(status_code=204)


# ----------------------------------------------------------------------------------------------------- turns


def _snapshot() -> tuple[str | None, str | None, dict[str, Any]]:
    from xray.warehouse.access import current_snapshot

    snapshot_id, path = current_snapshot()
    info: dict[str, Any] = {"snapshot_id": snapshot_id, "today": tashkent_today().isoformat()}
    return snapshot_id, path, info


@router.post(
    "/sessions/{session_id}/turns",
    summary="Savol berish: javob SSE oqimi (run.started, tool.*, block, run.finished|failed|cancelled)",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
def ask(
    session_id: str,
    body: TurnCreate,
    principal: Principal = Depends(require(USE)),
    conn: Connection = DB,
    cfg: AnalystConfig = Depends(analyst_config),
    factory: Any = Depends(llm_client_factory),
) -> StreamingResponse:
    owner = str(principal.user_id)
    if not cfg.configured:
        raise ServiceUnavailable(
            "AI tahlilchi sozlanmagan: serverda ANTHROPIC_API_KEY berilmagan.",
            code="analyst_not_configured",
            extra={"missing": cfg.missing()},
        )
    used = store.used_tokens(conn, owner, tashkent_today())
    if cfg.daily_token_budget and used >= cfg.daily_token_budget:
        raise TooManyRequests(
            "Bugungi AI tahlil byudjeti tugagan. Ertaga yoki administrator chegarani oshirgandan keyin urinib ko‘ring.",
            code="budget_exceeded",
            extra={"daily_token_budget": cfg.daily_token_budget, "used_tokens_today": used},
        )
    session = store.get_session(conn, owner, session_id)
    _check_active_runs(conn, cfg, owner, str(session.id))
    state = store.merge_state(session.state, body.state)
    if body.selection is not None and not results.load_results(conn, owner, [body.selection.result_id]):
        raise NotFound("Tanlangan grafik natijasi topilmadi.", code="result_not_found")
    limits = cfg.limits(body.mode)
    snapshot_id, snapshot_path, info = _snapshot()
    resolved = _resolve_context(body.context, snapshot_id, snapshot_path, conn) if body.context else None
    prior = store.history(conn, owner, session_id)
    prior_result_ids = [
        rid for turn in prior for block in (turn.blocks or []) for rid in _block_result_ids(block)
    ]
    known = results.load_results(conn, owner, prior_result_ids[-60:])
    context: dict[str, Any] = {}
    if body.selection is not None:
        context["selection"] = body.selection.model_dump(mode="json", exclude_none=True)
    if body.state is not None:
        context["state_change"] = body.state.model_dump(mode="json", exclude_unset=True)
    if resolved is not None:
        context["analyst_context"] = resolved.model_dump(mode="json", exclude={"questions"})
    _user_turn, assistant_turn, run_id = store.start_turn(
        conn,
        owner_id=owner,
        session_id=session_id,
        question=body.text,
        mode=body.mode,
        model=limits.model,
        context=context,
        state=state,
        snapshot_id=snapshot_id,
        request_id=request_id_var.get(),
    )
    run_ids = store.session_run_ids(conn, owner, session_id)
    inp = RunInput(
        owner_id=owner,
        owner_ref=user_ref(owner, get_settings().require_pseudonym_key()),
        permissions=principal.permissions,
        session_id=session_id,
        run_id=run_id,
        assistant_turn_id=assistant_turn,
        question=body.text,
        mode=body.mode,
        selection=body.selection,
        selected_context=contexts.prompt_view(resolved) if resolved else None,
        state=state,
        history_text=history_text(prior, known),
        snapshot_id=snapshot_id,
        snapshot_path=snapshot_path,
        snapshot_info=info,
        session_run_ids=run_ids,
        request_id=request_id_var.get(),
        used_tokens_today=used,
    )
    client: LLMClient = factory(cfg)
    run = AnalystRun(inp, cfg=cfg, engine=get_engine(), client=client)
    return StreamingResponse(
        sse_lines(run.events()),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no", "X-Run-Id": run_id},
    )


def _resolve_context(
    ctx: AnalystContext, snapshot_id: str | None, snapshot_path: str | None, conn: Connection
) -> ResolvedContext:
    from xray.warehouse.access import open_snapshot

    con = open_snapshot(snapshot_id, snapshot_path) if snapshot_id and snapshot_path else None
    try:
        return contexts.resolve(ctx, con=con, pg=conn)
    finally:
        if con is not None:
            con.close()


@router.get(
    "/context",
    response_model=ResolvedContext,
    summary="Ko‘rinishdan berilgan kontekst: tekshirilgan nomlar, ma’lumot sinfi va taklif qilinadigan savollar",
)
def get_context(
    q: Annotated[AnalystContext, Query()], _: Principal = Depends(require(USE)), conn: Connection = DB
) -> ResolvedContext:
    snapshot_id, snapshot_path, _info = _snapshot()
    return _resolve_context(q, snapshot_id, snapshot_path, conn)


def _check_active_runs(conn: Connection, cfg: AnalystConfig, owner: str, session_id: str) -> None:
    """One run per session and cfg.max_active_runs_per_user per user; the lock holds until this request's
    transaction commits the new run, so parallel requests see each other."""
    store.lock_owner_runs(conn, owner)
    window = max(cfg.limits("standard").timeout_s, cfg.limits("deep").timeout_s) + 120
    active = store.active_runs(conn, owner, utcnow() - timedelta(seconds=window))
    same = [run_id for run_id, sid in active if sid == session_id]
    if same:
        raise TooManyRequests(
            "Bu sessiyada tahlil hali davom etmoqda. U tugashini kuting yoki uni to‘xtating.",
            code="run_in_progress",
            extra={"run_id": same[0]},
        )
    if len(active) >= cfg.max_active_runs_per_user:
        raise TooManyRequests(
            f"Bir vaqtda ko‘pi bilan {cfg.max_active_runs_per_user} ta tahlil bajariladi. Boshqasi tugashini kuting.",
            code="too_many_active_runs",
            extra={"limit": cfg.max_active_runs_per_user, "active": len(active)},
        )


def _block_result_ids(block: dict[str, Any]) -> list[str]:
    ids = [ref.get("result_id") for ref in block.get("refs") or []]
    if block.get("type") == "key_metric":
        ids.append((block.get("ref") or {}).get("result_id"))
    if block.get("type") == "chart":
        ids.append((block.get("chart") or {}).get("query_result_id"))
    if block.get("type") == "data_table":
        ids.append(block.get("result_id"))
    return [str(x) for x in ids if x]


# ----------------------------------------------------------------------------------------------------- runs


@router.post("/runs/{run_id}/cancel", response_model=RunOut, summary="Tahlilni to‘xtatish")
def cancel_run(run_id: str, principal: Principal = Depends(require(USE)), conn: Connection = DB) -> RunOut:
    out = store.request_cancel(conn, str(principal.user_id), run_id, "user")
    cancel_active(run_id, "user")
    return out


@router.get("/runs/{run_id}", response_model=RunOut, summary="Tahlil hisobi: holat, vaqt, tokenlar")
def get_run(run_id: str, principal: Principal = Depends(require(USE)), conn: Connection = DB) -> RunOut:
    return store.get_run(conn, str(principal.user_id), run_id)


@router.get("/runs/{run_id}/export", summary="Tahlil eksporti: bloklar, natija jadvallari va manbalar")
def export_run(
    run_id: str,
    request: Request,
    format: Literal["csv", "json", "html"] = "json",
    principal: Principal = Depends(require(USE)),
    conn: Connection = DB,
) -> Response:
    if "market.export" not in principal.permissions:
        raise Forbidden(
            "Eksport uchun ruxsatingiz yo‘q.", code="permission_denied", extra={"permission": "market.export"}
        )
    response = export.export_run(conn, str(principal.user_id), run_id, format)
    audit.record(
        conn,
        action="analyst.run_export",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="analysis_run",
        resource_id=run_id,
        details={"format": format, "bytes": len(response.body)},
    )
    return response


_TOOL_PERMISSION = {spec.name: spec.permission for spec, _ in all_tools()}


@router.get("/results/{result_id}", response_model=StoredResult, summary="Saqlangan tahlil natijasi")
def get_result(
    result_id: str, principal: Principal = Depends(require(USE)), conn: Connection = DB
) -> StoredResult:
    found = results.load_results(conn, str(principal.user_id), [result_id]).get(result_id)
    if found is None:
        raise NotFound("Natija topilmadi.", code="result_not_found")
    needed = _TOOL_PERMISSION.get(found.tool, "market.read")
    if needed not in principal.permissions:
        raise Forbidden(
            "Bu natija uchun ruxsatingiz yo‘q.", code="permission_denied", extra={"permission": needed}
        )
    return found.to_api()


# ----------------------------------------------------------------------------------------------------- status


@router.get("/status", response_model=AnalystStatus, summary="AI tahlilchi sozlamalari va bugungi sarf")
async def get_status(
    principal: Principal = Depends(require(USE)),
    cfg: AnalystConfig = Depends(analyst_config),
    factory: Any = Depends(llm_client_factory),
    catalog: ModelCatalog = Depends(model_catalog),
) -> AnalystStatus:
    from starlette.concurrency import run_in_threadpool

    def used() -> int:
        with get_engine().connect() as conn:
            return store.used_tokens(conn, str(principal.user_id), tashkent_today())

    return await provider_status(
        cfg, catalog=catalog, client_factory=factory, used_tokens_today=await run_in_threadpool(used)
    )


@router.get("/suggestions", response_model=list[Suggestion], summary="Mavjud ma’lumotga mos savollar")
def get_suggestions(principal: Principal = Depends(require(USE))) -> list[Suggestion]:
    return suggestions.suggestions(principal.permissions)
