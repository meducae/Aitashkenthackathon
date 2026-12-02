"""The analyst run loop: one turn of a research session, from the question to validated blocks.

  question -> model request (streamed) -> complete tool_use blocks only -> strict input model -> permission ->
  service call with a timeout (worker thread) -> results stored (ai.analysis_results, evidence) -> compact summary
  back to the model -> ... -> emit_block calls validated against stored results -> blocks streamed and persisted.

Bounded by the mode's limits (rounds, analytical tool calls, run tokens, wall-clock timeout) and the user's daily
token budget. Cancellation (the cancel endpoint, or the client closing the stream) stops the provider stream at once.
Every event is measured on the server and emitted only for an operation that ran. Deep mode tracks the stage
checklist of contracts/tools.DEEP_STAGES and asks the model once about stages left open before it may finish."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import Engine

from xray.contracts.analyst import (
    BlockEvent,
    ChartSelection,
    Mode,
    RunCancelled,
    RunFailed,
    RunFinished,
    RunStarted,
    SessionState,
    ToolFinished,
    ToolStarted,
    Usage,
)
from xray.contracts.blocks import ChartBlock, EvidenceBlock, LimitationBlock
from xray.contracts.tools import DEEP_STAGES, ToolContext, ToolSpec
from xray.core.errors import ApiError
from xray.core.ids import uuid7
from xray.core.logging import log_event
from xray.core.schemas import OBSERVED_FAMILY
from xray.core.timeutil import tashkent_today, utcnow
from xray.db.schema import ai
from xray.modules.analyst import prompt, results, store
from xray.modules.analyst.config import AnalystConfig, ModeLimits
from xray.modules.analyst.provider import (
    LLMClient,
    ModelTurn,
    ProviderError,
    RetryPolicy,
    TokenUsage,
    build_request,
    estimate_cost,
    pricing_table,
    stream_message,
)
from xray.modules.analyst.tool_schema import ToolDefinition, allocate_strict, define_tool
from xray.modules.analyst.tools import ToolEnv, ToolUnavailable, build_registry
from xray.modules.analyst.validation import BlockRejected, BlockScope, validate_block

log = logging.getLogger("xray.analyst.run")

MAX_BLOCKS = 40
MAX_BLOCK_REJECTIONS = 8
RUN_EVENTS = (RunStarted, ToolStarted, ToolFinished, BlockEvent, RunFinished, RunFailed, RunCancelled)
RunEventModel = RunStarted | ToolStarted | ToolFinished | BlockEvent | RunFinished | RunFailed | RunCancelled

MESSAGES_UZ = {
    "provider_unavailable": "AI xizmati vaqtincha mavjud emas. Birozdan keyin qayta urinib ko‘ring.",
    "provider_rate_limited": "AI xizmati so‘rovlar chegarasiga yetdi. Birozdan keyin qayta urinib ko‘ring.",
    "provider_auth": "AI xizmati kaliti yaroqsiz yoki ruxsat yo‘q: administrator sozlashi kerak.",
    "model_not_found": "Sozlangan model mavjud emas: administrator sozlashi kerak.",
    "timeout": "Tahlil vaqt chegarasidan oshdi va to‘xtatildi.",
    "budget_exceeded": "Tahlil uchun token byudjeti tugadi.",
    "tool_limit_exceeded": "Tahlil vositalari chaqiruvlari chegarasiga yetildi.",
    "validation_failed": "Javob bloklari tekshiruvdan o‘tmadi; tasdiqlanmagan javob ko‘rsatilmaydi.",
    "tool_failed": "Tahlil vositasi ishlamadi.",
    "refusal": "Model bu so‘rovga javob bermadi.",
    "context_window": "Suhbat konteksti chegaradan oshdi. Yangi sessiya boshlang yoki savolni toraytiring.",
    "internal": "Ichki xatolik yuz berdi. Tahlil yakunlanmadi.",
}


def error_category(name: str) -> str:
    """The stored category; categories the schema does not list yet (requested from the lead) map to internal."""
    return name if name in ai.ERROR_CATEGORIES else "internal"


class RunAborted(Exception):
    def __init__(self, category: str, detail: str) -> None:
        super().__init__(detail)
        self.category = category
        self.detail = detail


# ------------------------------------------------------------------------------------------- active runs


@dataclass
class _Active:
    task: asyncio.Task[None]
    reason: str | None = None


_ACTIVE: dict[str, _Active] = {}


def cancel_active(run_id: str, reason: str) -> bool:
    """Cancel a run executing in this process; the database status is set by the caller."""
    active = _ACTIVE.get(run_id)
    if active is None or active.task.done():
        return False
    active.reason = reason
    active.task.cancel()
    return True


# ------------------------------------------------------------------------------------------- run input


@dataclass
class RunInput:
    owner_id: str
    owner_ref: str  # pseudonymous id for the provider's metadata.user_id
    permissions: frozenset[str]
    session_id: str
    run_id: str
    assistant_turn_id: str
    question: str
    mode: Mode
    selection: ChartSelection | None
    state: SessionState
    history_text: str
    snapshot_id: str | None
    snapshot_path: str | None
    snapshot_info: dict[str, Any]
    session_run_ids: list[str]
    request_id: str | None = None
    used_tokens_today: int = 0


@dataclass
class _Stages:
    keys: list[str]
    labels: dict[str, str]
    state: dict[str, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def for_mode(cls, mode: str) -> _Stages:
        if mode != "deep":
            return cls([], {})
        stages = cls([k for k, _ in DEEP_STAGES], dict(DEEP_STAGES))
        stages.state = {k: {"label": v, "status": "pending", "evidence": []} for k, v in DEEP_STAGES}
        return stages

    def mark(self, key: str | None, evidence: str) -> bool:
        if not key or key not in self.state:
            return False
        entry = self.state[key]
        changed = entry["status"] != "done"
        entry["status"] = "done"
        if evidence not in entry["evidence"]:
            entry["evidence"].append(evidence)
        return changed

    def open(self) -> list[str]:
        return [k for k in self.keys if self.state[k]["status"] != "done"]

    def close_open(self) -> None:
        for key in self.open():
            self.state[key]["status"] = "not_addressed"


# ------------------------------------------------------------------------------------------- the run


class AnalystRun:
    def __init__(
        self,
        inp: RunInput,
        *,
        cfg: AnalystConfig,
        engine: Engine,
        client: LLMClient,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.inp = inp
        self.cfg = cfg
        self.engine = engine
        self.client = client
        self.clock = clock
        self.limits: ModeLimits = cfg.limits("deep" if inp.mode == "deep" else "standard")
        self.prices = pricing_table(cfg)
        self.policy = RetryPolicy.from_config(cfg)
        self.queue: asyncio.Queue[RunEventModel | None] = asyncio.Queue()
        self.event_seq = 0
        self.usage = TokenUsage()
        self.cost = 0.0
        self.tool_calls = 0  # analytical tool executions (emit_block not counted)
        self.tool_seq = 0
        self.block_seq = 0
        self.rejections = 0
        self.started_mono = clock()
        self.first_output_mono: float | None = None
        self.stored: list[results.Stored] = []
        self.tool_params: list[tuple[str, dict[str, Any]]] = []
        self.stages = _Stages.for_mode(inp.mode)
        self.env = ToolEnv(inp.snapshot_id, inp.snapshot_path, engine)
        self.new_run_usage = True
        self.cancel_reason: str | None = None

    # ----------------------------------------------------------------------------------------- public

    async def events(self) -> AsyncIterator[RunEventModel]:
        """Run the turn and yield its events. Closing the iterator cancels the run (client went away)."""
        task = asyncio.create_task(self._drive())
        active = _Active(task)
        _ACTIVE[self.inp.run_id] = active
        try:
            while True:
                event = await self.queue.get()
                if event is None:
                    break
                yield event
        finally:
            if not task.done():
                active.reason = active.reason or "client_disconnected"
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
            _ACTIVE.pop(self.inp.run_id, None)

    # ----------------------------------------------------------------------------------------- driver

    def _emit(self, event: RunEventModel) -> None:
        self.queue.put_nowait(event)

    async def _db(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        def work() -> Any:
            with self.engine.begin() as conn:
                return fn(conn, *args, **kwargs)

        return await asyncio.to_thread(work)

    async def _drive(self) -> None:
        inp = self.inp
        self._emit(
            RunStarted(
                run_id=inp.run_id,
                turn_id=inp.assistant_turn_id,
                mode=inp.mode,
                model=self.limits.model,
                started_at=utcnow(),
            )
        )
        log_event(
            log,
            logging.INFO,
            "analyst.run.started",
            run_id=inp.run_id,
            mode=inp.mode,
            model=self.limits.model,
        )
        try:
            async with asyncio.timeout(self.limits.timeout_s):
                await self._loop()
        except asyncio.CancelledError:
            active = _ACTIVE.get(inp.run_id)
            reason = (active.reason if active else None) or self.cancel_reason or "cancelled"
            await self._shielded(self._finish_cancelled(reason))
            raise
        except TimeoutError:
            await self._shielded(
                self._finish_failed("timeout", f"run exceeded {self.limits.timeout_s:.0f} s")
            )
        except RunAborted as exc:
            await self._shielded(self._finish_failed(exc.category, exc.detail))
        except ProviderError as exc:
            await self._shielded(self._finish_failed(exc.category, exc.failure.message))
        except Exception as exc:  # noqa: BLE001 - every failure ends the run with a category, never a hang
            log.exception("analyst run failed")
            await self._shielded(self._finish_failed("internal", type(exc).__name__))
        else:
            await self._shielded(self._finish_succeeded())
        finally:
            self.env.interrupt()
            self.env.close()
            self.queue.put_nowait(None)

    async def _shielded(self, coro: Any) -> None:
        task = asyncio.ensure_future(coro)
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            with contextlib.suppress(Exception):
                await task

    # ----------------------------------------------------------------------------------------- loop

    async def _loop(self) -> None:
        inp = self.inp
        ctx = ToolContext(
            user_id=inp.owner_id,
            permissions=inp.permissions,
            snapshot_id=inp.snapshot_id,
            session_state=inp.state.model_dump(mode="json"),
            request_id=inp.request_id,
            extras={"env": self.env},
        )
        self.ctx = ctx
        specs = await asyncio.to_thread(build_registry, ctx)
        self.specs = {s.name: s for s in specs}
        definitions: list[ToolDefinition] = [define_tool(s.name, s.purpose, s.input_model) for s in specs]
        definitions = allocate_strict(definitions, enabled=self.cfg.strict_tools)
        definitions.append(prompt.emit_block_definition())
        system = prompt.system_prompt(inp.mode)
        messages: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": prompt.user_content(
                    inp.question,
                    state=inp.state,
                    selection=inp.selection,
                    history_text=inp.history_text,
                    snapshot={**inp.snapshot_info, "tools": [s.name for s in specs]},
                ),
            }
        ]
        deadline = self.clock() + self.limits.timeout_s
        nudged = False
        for _round in range(self.limits.max_rounds):
            await self._check_cancelled()
            await self._check_budgets()
            params = build_request(
                limits=self.limits,
                system=system,
                tools=definitions,
                messages=messages,
                cache_ttl=self.cfg.cache_ttl,
                user=inp.owner_ref,
            )
            turn = await stream_message(self.client, params, policy=self.policy, deadline=deadline)
            await self._account(turn)
            messages.append({"role": "assistant", "content": turn.content})
            stop = turn.stop_reason
            if stop == "tool_use":
                messages.append({"role": "user", "content": await self._run_tools(turn)})
                continue
            if stop == "pause_turn":
                continue
            if stop == "refusal":
                raise RunAborted("refusal", "the model declined the request (stop_reason refusal)")
            if stop == "model_context_window_exceeded":
                raise RunAborted("context_window", "the context window was exceeded")
            if stop == "max_tokens":
                if turn.tool_uses:
                    raise RunAborted("internal", "the response hit max_tokens inside a tool call")
                raise RunAborted("internal", "the response hit max_tokens before the answer was complete")
            # end_turn / stop_sequence: the model is done
            if self.stages.keys and self.stages.open() and not nudged:
                nudged = True
                messages.append({"role": "user", "content": [{"type": "text", "text": self._nudge_text()}]})
                continue
            if self.block_seq == 0:
                raise RunAborted(
                    "validation_failed",
                    "the model finished without a validated block (text outside emit_block)",
                )
            return
        raise RunAborted("tool_limit_exceeded", f"no answer within {self.limits.max_rounds} model rounds")

    def _nudge_text(self) -> str:
        open_stages = ", ".join(f"{k} ({self.stages.labels[k]})" for k in self.stages.open())
        return (
            "Deep analysis checklist: these stages are still open: "
            f"{open_stages}. Address each with the available tools, or emit a limitation block that names the "
            "missing prerequisite. Then finish the answer."
        )

    async def _check_cancelled(self) -> None:
        status = await self._db(store.run_status, self.inp.run_id)
        if status == "cancelled":
            self.cancel_reason = "user"
            raise asyncio.CancelledError

    async def _check_budgets(self) -> None:
        if self.usage.budget_tokens >= self.limits.max_run_tokens:
            raise RunAborted("budget_exceeded", f"run token budget {self.limits.max_run_tokens} reached")
        if self.cfg.daily_token_budget:
            # Re-read before every model request: the user's other runs spend from the same day (this run's own
            # requests are already recorded there by _account).
            used = await self._db(store.used_tokens, self.inp.owner_id, tashkent_today())
            if used >= self.cfg.daily_token_budget:
                raise RunAborted("budget_exceeded", "daily token budget reached")

    async def _account(self, turn: ModelTurn) -> None:
        self.usage = self.usage + turn.usage
        cost = estimate_cost(turn.model or self.limits.model, turn.usage, self.prices) or 0.0
        self.cost += cost
        new_run, self.new_run_usage = self.new_run_usage, False
        await self._db(
            store.record_model_usage,
            owner_id=self.inp.owner_id,
            run_id=self.inp.run_id,
            day=tashkent_today(),
            input_tokens=turn.usage.input_tokens,
            output_tokens=turn.usage.output_tokens,
            cache_read=turn.usage.cache_read_tokens,
            cache_write=turn.usage.cache_write_tokens,
            cost=cost,
            new_run=new_run,
        )
        log_event(
            log,
            logging.INFO,
            "analyst.model.request",
            run_id=self.inp.run_id,
            model=turn.model,
            stop_reason=turn.stop_reason,
            input_tokens=turn.usage.input_tokens,
            output_tokens=turn.usage.output_tokens,
            cache_read=turn.usage.cache_read_tokens,
            cache_write=turn.usage.cache_write_tokens,
            ttft_ms=turn.ttft_ms,
            duration_ms=turn.duration_ms,
            attempts=turn.attempts,
            provider_request_id=turn.request_id,
        )

    # ----------------------------------------------------------------------------------------- tools

    async def _run_tools(self, turn: ModelTurn) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for use in turn.tool_uses:
            if not use.complete or use.input is None:
                out.append(_tool_result(use.id, prompt.error_text(use.error or "incomplete tool call"), True))
                continue
            if use.name == prompt.EMIT_BLOCK:
                text, is_error = await self._emit_block(use.input)
            else:
                text, is_error = await self._call_tool(use.id, use.name, use.input)
            out.append(_tool_result(use.id, text, is_error))
        return out

    async def _call_tool(self, provider_id: str, name: str, raw: dict[str, Any]) -> tuple[str, bool]:
        self.tool_seq += 1
        seq = self.tool_seq
        call_id = str(uuid7())
        spec = self.specs.get(name)
        label = spec.label_uz if spec else "Noma’lum vosita"
        started_at = utcnow()
        started = self.clock()
        self._emit(
            ToolStarted(
                run_id=self.inp.run_id,
                call_id=call_id,
                seq=seq,
                tool=name,
                label_uz=label,
                started_at=started_at,
            )
        )
        args: dict[str, Any] = {}
        status = "succeeded"
        message: str | None = None
        reasons: list[str] = []
        stored: list[results.Stored] = []
        try:
            if spec is None:
                raise _Rejected(f"tool '{name}' is not available to this user in this snapshot")
            if self.tool_calls >= self.limits.max_tool_calls:
                raise _Rejected(
                    f"the limit of {self.limits.max_tool_calls} tool calls for this turn is reached; answer with "
                    "the results you have and state what is missing"
                )
            if spec.permission not in self.inp.permissions:
                raise _Rejected("permission denied for this tool")
            try:
                model: BaseModel = spec.input_model.model_validate(raw)
            except ValidationError as exc:
                reasons = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:8]]
                raise _Rejected("invalid tool input") from None
            args = model.model_dump(mode="json")
            self.tool_calls += 1
            try:
                output = await asyncio.wait_for(
                    asyncio.to_thread(spec.run, self.ctx, model), timeout=spec.timeout_s
                )
            except TimeoutError:
                self.env.interrupt()
                status, message = "timeout", f"the service did not answer within {spec.timeout_s:.0f} s"
            else:
                outputs = output if isinstance(output, list) else [output]
                stored = await self._db(self._store_outputs, spec, call_id, outputs)
        except _Rejected as exc:
            status, message = "rejected", str(exc)
        except ApiError as exc:
            status, message = "failed", exc.detail
        except ToolUnavailable as exc:
            status, message = "failed", str(exc)
        except asyncio.CancelledError:
            await self._shielded(
                self._db(
                    store.insert_tool_call,
                    owner_id=self.inp.owner_id,
                    run_id=self.inp.run_id,
                    seq=seq,
                    tool=name,
                    provider_tool_use_id=provider_id,
                    args=args,
                    status="cancelled",
                    started_at=started_at,
                    finished_at=utcnow(),
                    result_id=None,
                    error="cancelled",
                    call_id=call_id,
                )
            )
            raise
        except Exception as exc:  # noqa: BLE001 - a service bug is reported to the model, not raised
            log.exception("analyst tool %s failed", name)
            status, message = "failed", f"the service failed ({type(exc).__name__})"
        finished_at = utcnow()
        duration = round((self.clock() - started) * 1000)
        await self._db(
            store.insert_tool_call,
            owner_id=self.inp.owner_id,
            run_id=self.inp.run_id,
            seq=seq,
            tool=name,
            provider_tool_use_id=provider_id,
            args=args or _safe_args(raw),
            status=status,
            started_at=started_at,
            finished_at=finished_at,
            result_id=stored[0].result_id if stored else None,
            error=message,
            call_id=call_id,
            result_ids=[s.result_id for s in stored],
        )
        log_event(
            log,
            logging.INFO,
            "analyst.tool",
            run_id=self.inp.run_id,
            tool=name,
            status=status,
            duration_ms=duration,
            results=len(stored),
        )
        self._emit(
            ToolFinished(
                run_id=self.inp.run_id,
                call_id=call_id,
                seq=seq,
                tool=name,
                status=status,  # type: ignore[arg-type]
                finished_at=finished_at,
                duration_ms=duration,
                result_ids=[s.result_id for s in stored],
                row_count=sum(s.row_count for s in stored) if stored else None,
                message_uz=_message_uz(status, message),
            )
        )
        if status != "succeeded":
            return prompt.error_text(message or status, reasons), True
        self.stored.extend(stored)
        self.tool_params.append((name, args))
        if spec is not None and self._mark_tool_stages(spec, args):
            await self._db(store.set_stages, self.inp.run_id, json.loads(json.dumps(self.stages.state)))
        return prompt.tool_result_text(stored), False

    def _store_outputs(
        self, conn: Any, spec: ToolSpec[Any], call_id: str, outputs: list[Any]
    ) -> list[results.Stored]:
        stored = results.store_results(
            conn,
            owner_id=self.inp.owner_id,
            run_id=self.inp.run_id,
            tool=spec.name,
            tool_call_id=None,  # linked when the tool_calls row is written (store.insert_tool_call)
            results=outputs,
            row_cap=spec.row_cap,
        )
        for item in stored:
            for ref in item.source_refs:
                conn.execute(
                    ai.evidence_refs.insert().values(
                        id=uuid7(),
                        owner_id=uuid.UUID(self.inp.owner_id),
                        run_id=uuid.UUID(self.inp.run_id),
                        result_id=uuid.UUID(item.result_id),
                        ref=ref.model_dump(mode="json"),
                    )
                )
        return stored

    def _mark_tool_stages(self, spec: ToolSpec[Any], args: dict[str, Any]) -> bool:
        if not self.stages.keys:
            return False
        changed = self.stages.mark(spec.deep_stage, spec.name)
        # sensitivity: the same calculation repeated with different parameters
        same = [a for n, a in self.tool_params if n == spec.name]
        if len(same) >= 2 and any(a != args for a in same[:-1]):
            changed |= self.stages.mark("sensitivity", spec.name)
        # cross-source: observed-family results from two or more datasets
        datasets = {
            s.dataset_id
            for s in self.stored
            if s.provenance in OBSERVED_FAMILY and not s.dataset_id.startswith("catalog:")
        }
        if len(datasets) >= 2:
            changed |= self.stages.mark("cross_source", ", ".join(sorted(datasets)))
        return changed

    # ----------------------------------------------------------------------------------------- blocks

    async def _emit_block(self, raw: dict[str, Any]) -> tuple[str, bool]:
        if self.block_seq >= MAX_BLOCKS:
            return prompt.error_text(f"at most {MAX_BLOCKS} blocks per answer"), True
        scope = BlockScope(run_id=self.inp.run_id, lookup=self._lookup, run_results=list(self.stored))
        try:
            block = await asyncio.to_thread(validate_block, raw.get("block", raw), scope)
        except BlockRejected as exc:
            self.rejections += 1
            log_event(
                log, logging.INFO, "analyst.block.rejected", run_id=self.inp.run_id, reasons=exc.reasons[:5]
            )
            if self.rejections > MAX_BLOCK_REJECTIONS:
                raise RunAborted("validation_failed", f"{self.rejections} blocks rejected") from None
            return prompt.error_text("block rejected", exc.reasons), True
        self.block_seq += 1
        payload = block.model_dump(mode="json")
        now = utcnow()
        first = self.first_output_mono is None
        if first:
            self.first_output_mono = self.clock()
        await self._db(self._persist_block, block, payload, now, first)
        self._emit(BlockEvent(run_id=self.inp.run_id, seq=self.block_seq, block=block))
        if isinstance(block, LimitationBlock):
            self.stages.mark("limitations", f"block {self.block_seq}")
        if block.type in ("economic_context", "alternative_explanation"):
            self.stages.mark("alternatives_context", f"block {self.block_seq}")
        reply: dict[str, Any] = {"status": "shown", "block": self.block_seq}
        if block.type == "key_metric":
            reply["value"] = payload.get("value")
            reply["comparison_value"] = payload.get("comparison_value")
        return json.dumps(reply, ensure_ascii=False, default=str), False

    def _persist_block(
        self, conn: Any, block: Any, payload: dict[str, Any], now: datetime, first: bool
    ) -> None:
        store.append_block(conn, self.inp.assistant_turn_id, payload)
        if first:
            store.set_first_output(conn, self.inp.run_id, now)
        if isinstance(block, ChartBlock):
            conn.execute(
                ai.chart_descriptors.insert().values(
                    id=uuid.UUID(str(block.chart.chart_id)),
                    owner_id=uuid.UUID(self.inp.owner_id),
                    run_id=uuid.UUID(self.inp.run_id),
                    result_id=uuid.UUID(block.chart.query_result_id),
                    protocol_version=block.chart.protocol_version,
                    descriptor=payload["chart"],
                )
            )
        if isinstance(block, EvidenceBlock):
            pass  # evidence of every stored result is already in ai.evidence_refs

    def _lookup(self, result_ids: Any) -> dict[str, results.Stored]:
        allowed = set(self.inp.session_run_ids) | {self.inp.run_id}
        with self.engine.connect() as conn:
            found = results.load_results(conn, self.inp.owner_id, result_ids)
        return {k: v for k, v in found.items() if v.run_id in allowed}

    # ----------------------------------------------------------------------------------------- finishing

    def _usage_model(self) -> Usage:
        return Usage(
            input_tokens=self.usage.input_tokens,
            output_tokens=self.usage.output_tokens,
            cache_read_tokens=self.usage.cache_read_tokens,
            cache_write_tokens=self.usage.cache_write_tokens,
            estimated_cost_usd=round(self.cost, 6),
        )

    def _final_stages(self) -> dict[str, Any]:
        if not self.stages.keys:
            return {}
        self.stages.close_open()
        return json.loads(json.dumps(self.stages.state))

    async def _finish_succeeded(self) -> None:
        stages = self._final_stages()
        await self._db(self._write_success, stages)
        now = utcnow()
        duration = round((self.clock() - self.started_mono) * 1000)
        ttfo = round((self.first_output_mono - self.started_mono) * 1000) if self.first_output_mono else None
        log_event(
            log,
            logging.INFO,
            "analyst.run.finished",
            run_id=self.inp.run_id,
            duration_ms=duration,
            ttfo_ms=ttfo,
            tool_calls=self.tool_calls,
            blocks=self.block_seq,
            cost_usd=round(self.cost, 6),
        )
        self._emit(
            RunFinished(
                run_id=self.inp.run_id,
                finished_at=now,
                duration_ms=duration,
                time_to_first_output_ms=ttfo,
                tool_call_count=self.tool_calls,
                usage=self._usage_model(),
            )
        )

    def _write_success(self, conn: Any, stages: dict[str, Any]) -> None:
        if stages:
            store.set_stages(conn, self.inp.run_id, stages)
        store.finish_run(conn, self.inp.run_id, status="succeeded")
        state = derive_state(self.inp.state, self.tool_params)
        if state != self.inp.state:
            store.update_session_state(conn, self.inp.owner_id, self.inp.session_id, state)

    async def _finish_failed(self, category: str, detail: str) -> None:
        stored_category = error_category(category)
        stages = self._final_stages()

        def write(conn: Any) -> None:
            if stages:
                store.set_stages(conn, self.inp.run_id, stages)
            store.finish_run(
                conn, self.inp.run_id, status="failed", error_category=stored_category, error_detail=detail
            )

        await self._db(write)
        log_event(
            log,
            logging.WARNING,
            "analyst.run.failed",
            run_id=self.inp.run_id,
            category=category,
            detail=detail,
        )
        self._emit(
            RunFailed(
                run_id=self.inp.run_id,
                error_category=category,
                message_uz=MESSAGES_UZ.get(category, MESSAGES_UZ["internal"]),
                finished_at=utcnow(),
            )
        )

    async def _finish_cancelled(self, reason: str) -> None:
        stages = self._final_stages()

        def write(conn: Any) -> None:
            if stages:
                store.set_stages(conn, self.inp.run_id, stages)
            store.finish_run(
                conn, self.inp.run_id, status="cancelled", error_category="cancelled", cancel_reason=reason
            )

        await self._db(write)
        log_event(log, logging.INFO, "analyst.run.cancelled", run_id=self.inp.run_id, reason=reason)
        self._emit(RunCancelled(run_id=self.inp.run_id, reason=reason, finished_at=utcnow()))


class _Rejected(Exception):
    pass


def _tool_result(tool_use_id: str, text: str, is_error: bool) -> dict[str, Any]:
    result: dict[str, Any] = {"type": "tool_result", "tool_use_id": tool_use_id, "content": text}
    if is_error:
        result["is_error"] = True
    return result


def _safe_args(raw: dict[str, Any]) -> dict[str, Any]:
    """Arguments of a rejected call, bounded for the audit row."""
    text = json.dumps(raw, ensure_ascii=False, default=str)
    return raw if len(text) <= 4000 else {"truncated": text[:4000]}


def _message_uz(status: str, message: str | None) -> str | None:
    if status == "succeeded":
        return None
    prefix = {
        "failed": "Vosita xato bilan tugadi",
        "rejected": "Chaqiruv rad etildi",
        "timeout": "Vosita vaqt chegarasida javob bermadi",
        "cancelled": "Bekor qilindi",
    }.get(status, "Xatolik")
    return f"{prefix}: {message}" if message else prefix


def derive_state(state: SessionState, calls: list[tuple[str, dict[str, Any]]]) -> SessionState:
    """The scope a follow-up question inherits: dataset, products and period of the last successful data call."""
    update: dict[str, Any] = {}
    for _name, args in reversed(calls):
        dataset = args.get("dataset_id")
        if not dataset or str(dataset).startswith("catalog:"):
            continue
        update["dataset_id"] = dataset
        keys = args.get("product_key")
        if isinstance(keys, str) and keys:
            update["product_keys"] = [keys]
        elif isinstance(keys, list) and keys:
            update["product_keys"] = keys[:10]
        if args.get("date_from"):
            update["period_start"] = args["date_from"]
        if args.get("date_to"):
            update["period_end"] = args["date_to"]
        break
    if not update:
        return state
    return SessionState.model_validate({**state.model_dump(mode="json"), **update})


async def sse_lines(events: AsyncIterator[RunEventModel], heartbeat_s: float = 15.0) -> AsyncIterator[str]:
    """Server-sent events: `id`, `event` and `data` lines per event; a comment line keeps idle streams open."""
    seq = 0
    iterator = events.__aiter__()
    pending: asyncio.Task[Any] | None = None
    try:
        while True:
            if pending is None:
                pending = asyncio.ensure_future(iterator.__anext__())
            done, _ = await asyncio.wait({pending}, timeout=heartbeat_s)
            if not done:
                yield ": ping\n\n"
                continue
            try:
                event = pending.result()
            except StopAsyncIteration:
                break
            pending = None
            seq += 1
            data = event.model_dump_json()
            yield f"id: {seq}\nevent: {event.type}\ndata: {data}\n\n"
    finally:
        if pending is not None and not pending.done():
            pending.cancel()
            with contextlib.suppress(asyncio.CancelledError, StopAsyncIteration, Exception):
                await pending
        aclose = getattr(iterator, "aclose", None)
        if aclose is not None:
            with contextlib.suppress(Exception):
                await aclose()
