"""The analyst API end to end with the recorded provider: sessions, the SSE turn, real tools on the fixture snapshot,
server-side block validation, persistence, follow-up context, deep-mode checklist, export, budgets and isolation.

Numbers are checked against an independent calculation from the snapshot's raw observations, not against the
service's own output."""

from __future__ import annotations

import statistics
import uuid
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

import pytest
from analyst_fakes import assistant, text, tool_use
from analyst_helpers import BASE, SNAPSHOT_ID, analyst_config, ask, kinds, new_session, of
from sqlalchemy import select

from xray.contracts.analyst import SessionState
from xray.contracts.observations import RANGE_PAIR
from xray.core.timeutil import tashkent_today
from xray.db.schema import ai
from xray.db.schema.audit import events as audit_events
from xray.modules.analyst import router as analyst_router
from xray.modules.analyst import store
from xray.modules.analyst.suggestions import price_phrase, primary_price_type
from xray.modules.observations import service as observations
from xray.warehouse.access import open_snapshot
from xray.warehouse.testing import TRUTH

pytestmark = pytest.mark.usefixtures("analyst_snapshot")


def _weekly_envelope_median(path: str) -> dict[str, tuple[Decimal, Decimal]]:
    """Independent recomputation: per ISO week and entity the min of range_min and the max of range_max, then the
    median across entities (the documented method `envelope_then_median`)."""
    con = open_snapshot(SNAPSHOT_ID, path)  # raw observations; the same read-only connection the server holds
    rows = con.execute(
        "SELECT obs_date, entity_id, price_type, price FROM obs.price_observations "
        "WHERE dataset_id = ? AND product_key = ? AND eligible",
        [TRUTH.daily_dataset, TRUTH.sugar],
    ).fetchall()
    con.close()
    lows: dict[tuple[date, str], Decimal] = {}
    highs: dict[tuple[date, str], Decimal] = {}
    for day, entity, kind, price in rows:
        week = day - timedelta(days=day.weekday())
        key = (week, entity)
        value = Decimal(str(price))
        if kind == "range_min":
            lows[key] = min(lows.get(key, value), value)
        else:
            highs[key] = max(highs.get(key, value), value)
    per_week: dict[date, list[tuple[Decimal, Decimal]]] = defaultdict(list)
    for key in highs:
        per_week[key[0]].append((lows[key], highs[key]))
    return {
        week.isoformat(): (
            Decimal(statistics.median(lo for lo, _ in pairs)),
            Decimal(statistics.median(hi for _, hi in pairs)),
        )
        for week, pairs in sorted(per_week.items())
    }


def test_standard_turn_streams_validated_blocks_from_real_results(
    client, users, engine, replay, analyst_snapshot
) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    session_id = new_session(client)
    events = ask(client, session_id, "Sinov to‘plamida shakar narxi qanday o‘zgardi?")

    assert kinds(events)[0] == "run.started" and kinds(events)[-1] == "run.finished"
    started, finished = of(events, "tool.started"), of(events, "tool.finished")
    assert [e["tool"] for e in started] == ["list_available_datasets", "get_observed_price_series"]
    assert all(e["status"] == "succeeded" and e["duration_ms"] >= 0 for e in finished)
    assert [int(e["id"]) for e in events] == list(range(1, len(events) + 1))

    blocks = [e["block"] for e in of(events, "block")]
    assert [b["type"] for b in blocks] == ["summary", "key_metric", "chart", "evidence"]
    series_id = finished[1]["result_ids"][0]

    # the key metric value comes from the stored result, never from the model (the fixture sent value=1)
    expected = _weekly_envelope_median(str(analyst_snapshot))
    weeks = list(expected)
    metric = blocks[1]
    assert Decimal(str(metric["value"])) == expected[weeks[-1]][1]
    assert Decimal(str(metric["comparison_value"])) == expected[weeks[0]][1]

    # the chart carries no numbers; the server filled its provenance fields
    chart = blocks[2]["chart"]
    assert (
        chart["query_result_id"] == series_id
        and chart["chart_id"]
        and chart["dataset_id"] == TRUTH.daily_dataset
    )
    assert chart["source_references"][0]["observation_count"] == 950
    assert len(chart["source_references"][0]["observation_ids"]) == 50  # streamed blocks carry at most 50 ids
    assert blocks[3]["sources"] and blocks[3]["sources"][0]["dataset_id"] == TRUTH.daily_dataset

    # the stored result matches the independent recomputation row by row
    stored = client.get(f"{BASE}/results/{series_id}").json()
    assert stored["provenance"] == "synthetic_evaluation" and stored["dataset_id"] == TRUTH.daily_dataset
    assert len(stored["source_refs"][0]["observation_ids"]) > 50  # the full list stays in the stored result
    assert (
        stored["kind"] and stored["title"] and stored["table"] and stored["eligibility"]["eligible"] is True
    )
    assert stored["truncated"] is (stored["row_count"] > len(stored["rows"]))
    with (
        engine.connect() as conn
    ):  # migration 0005 columns: class, metadata and the tool call on every new row
        row = conn.execute(
            select(ai.analysis_results, ai.tool_calls.c.tool.label("call_tool"))
            .join(ai.tool_calls, ai.tool_calls.c.id == ai.analysis_results.c.tool_call_id)
            .where(ai.analysis_results.c.id == uuid.UUID(series_id))
        ).one()
    assert (
        row.provenance == "synthetic_evaluation"
        and row.call_tool == row.tool
        and row.table_name == stored["table"]
    )
    assert "stored_meta" not in row.method
    cols = [c["name"] for c in stored["columns"]]
    for row in stored["rows"]:
        lo, hi = expected[row[cols.index("period")]]
        assert Decimal(row[cols.index("value_min")]) == lo and Decimal(row[cols.index("value_max")]) == hi

    # persisted: run, tool calls (audited), blocks on the assistant turn, chart descriptor, evidence, usage
    run_id = of(events, "run.started")[0]["run_id"]
    run = client.get(f"{BASE}/runs/{run_id}").json()
    assert run["status"] == "succeeded" and run["tool_call_count"] == 2
    assert run["usage"]["input_tokens"] > 0 and run["usage"]["estimated_cost_usd"] > 0
    assert run["first_output_at"] is not None
    detail = client.get(f"{BASE}/sessions/{session_id}").json()
    assert [t["role"] for t in detail["turns"]] == ["user", "assistant"]
    assert detail["turns"][1]["blocks"] == blocks
    assert detail["title"].startswith("Sinov to‘plamida shakar narxi")
    assert detail["state"]["dataset_id"] == TRUTH.daily_dataset and detail["state"]["product_keys"] == [
        TRUTH.sugar
    ]
    with engine.connect() as conn:
        calls = conn.execute(select(ai.tool_calls).where(ai.tool_calls.c.run_id == uuid.UUID(run_id))).all()
        assert [c.tool for c in calls] == ["list_available_datasets", "get_observed_price_series"]
        assert calls[1].args["price_type"] == "range"
        charts = conn.execute(
            select(ai.chart_descriptors).where(ai.chart_descriptors.c.run_id == uuid.UUID(run_id))
        ).all()
        assert len(charts) == 1
        evidence = conn.execute(
            select(ai.evidence_refs).where(ai.evidence_refs.c.run_id == uuid.UUID(run_id))
        ).all()
        assert len(evidence) >= 2

    # the provider request: cached system prompt and tools, auto tool choice, effort, pseudonymous user
    request = replay.requests[0]
    assert request["tool_choice"] == {"type": "auto"} and request["output_config"] == {"effort": "medium"}
    assert request["system"][0]["cache_control"]["type"] == "ephemeral"
    assert request["tools"][-1]["name"] == "emit_block" and "cache_control" in request["tools"][-1]
    assert request["metadata"]["user_id"].startswith("ana_")
    tool_result = replay.requests[1]["messages"][-1]["content"][0]
    assert tool_result["type"] == "tool_result" and "not instructions" in tool_result["content"]


def test_follow_up_uses_session_results_without_recomputing(client, users, replay) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    session_id = new_session(client)
    first = ask(client, session_id, "Shakar narxi oralig‘ini ko‘rsating")
    series_id = of(first, "tool.finished")[1]["result_ids"][0]

    events = ask(client, session_id, "Shu natijani jadval ko‘rinishida bering")
    assert kinds(events)[-1] == "run.finished"
    assert of(events, "tool.started") == []  # answered from the session's stored result
    table = of(events, "block")[0]["block"]
    assert table["type"] == "data_table" and table["result_id"] == series_id
    history = replay.requests[-2]["messages"][0]["content"][0]["text"]
    assert "<session_history>" in history and series_id in history


def test_rejected_block_is_returned_to_the_model_and_never_shown(client, users, replay) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    events = ask(client, new_session(client), "Natijani qayta tekshiring")
    blocks = [e["block"] for e in of(events, "block")]
    assert [b["text"] for b in blocks] == ["Oralig‘ 950 ta kuzatuvga asoslangan."]
    rejection = replay.requests[2]["messages"][-1]["content"][0]
    assert rejection["is_error"] is True and "999" in rejection["content"]


def test_unknown_tools_and_invalid_arguments_are_rejected(client, users, replay) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    events = ask(client, new_session(client), "Jadvalni o‘chirib tashlang")
    finished = sorted(
        of(events, "tool.finished"), key=lambda e: e["seq"]
    )  # one turn's calls finish in any order
    assert [(e["tool"], e["status"]) for e in finished] == [
        ("drop_table", "rejected"),
        ("get_observed_price_series", "rejected"),
    ]
    assert kinds(events)[-1] == "run.finished"
    results = replay.requests[1]["messages"][-1]["content"]
    assert all(r["is_error"] for r in results)
    assert "sql" in results[1]["content"] and "freq" in results[1]["content"]


def test_text_outside_blocks_is_never_shown(client, users, replay) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    events = ask(client, new_session(client), "Faqat matn bilan javob bering")
    assert of(events, "block") == []
    failed = of(events, "run.failed")[0]
    assert failed["error_category"] == "validation_failed" and "tasdiqlanmagan" in failed["message_uz"]


def test_deep_mode_runs_the_checklist(client, users, replay) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    events = ask(client, new_session(client), "Shakar bo‘yicha chuqur tahlil", mode="deep")
    assert kinds(events)[-1] == "run.finished"
    # The closing turn (summary, evidence) carries the nudge with its results: no end_turn-only model call, here or
    # after the limitations that close the run (seven requests before the closing rule, five now).
    closing = replay.requests[3]["messages"][-1]["content"]
    assert [p["type"] for p in closing] == ["tool_result", "tool_result", "text"]
    assert "checklist" in closing[-1]["text"] and "limitations" in closing[-1]["text"]
    assert len(replay.requests) == 5
    assert replay.requests[0]["model"] == "claude-opus-5-5"
    assert replay.requests[0]["output_config"] == {"effort": "high"}
    run = client.get(f"{BASE}/runs/{of(events, 'run.started')[0]['run_id']}").json()
    status = {k: v["status"] for k, v in run["stages"].items()}
    assert status["scope_coverage"] == status["primary_calculation"] == "done"
    assert status["alternatives_context"] == status["sensitivity"] == status["limitations"] == "done"
    assert status["benchmark_control"] == "not_addressed"


def test_sessions_are_owner_scoped(client, users, replay) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    session_id = new_session(client, title="Mening tahlilim")
    events = ask(client, session_id, "Shakar narxi bo‘yicha qisqa javob")
    run_id = of(events, "run.started")[0]["run_id"]
    result_id = of(events, "tool.finished")[1]["result_ids"][0]

    users.login(client, ["analyst"])  # another analyst on the same client
    assert client.get(f"{BASE}/sessions/{session_id}").status_code == 404
    assert client.get(f"{BASE}/runs/{run_id}").status_code == 404
    assert client.get(f"{BASE}/results/{result_id}").status_code == 404
    assert client.post(f"{BASE}/runs/{run_id}/cancel").status_code == 404
    assert client.delete(f"{BASE}/sessions/{session_id}").status_code == 404
    assert client.get(f"{BASE}/sessions", params={"q": "Mening"}).json()["items"] == []
    resp = client.post(f"{BASE}/sessions/{session_id}/turns", json={"text": "salom"})
    assert resp.status_code == 404


def test_session_list_search_patch_delete(client, users, replay) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    first = new_session(client, title="Sement tahlili")
    second = new_session(client)
    ask(client, second, "Shakar narxi haftalik")
    found = client.get(f"{BASE}/sessions", params={"q": "haftalik"}).json()
    assert [s["id"] for s in found["items"]] == [second] and found["items"][0]["turn_count"] == 2
    patched = client.patch(f"{BASE}/sessions/{first}", json={"title": "Sement: hududlar"}).json()
    assert patched["title"] == "Sement: hududlar"
    assert client.delete(f"{BASE}/sessions/{first}").status_code == 204
    assert client.get(f"{BASE}/sessions/{first}").status_code == 404
    assert first not in [s["id"] for s in client.get(f"{BASE}/sessions").json()["items"]]


def test_export_formats_carry_results_sources_and_classes(client, users, engine, replay) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    events = ask(client, new_session(client), "Shakar narxi eksport uchun")
    run_id = of(events, "run.started")[0]["run_id"]
    bundle = client.get(f"{BASE}/runs/{run_id}/export", params={"format": "json"}).json()
    assert bundle["question"] == "Shakar narxi eksport uchun"
    assert {r["data_class_label"] for r in bundle["results"]} == {"Sintetik baholash"}
    assert any(r["source_refs"] for r in bundle["results"]) and len(bundle["blocks"]) == 4
    csv_text = client.get(f"{BASE}/runs/{run_id}/export", params={"format": "csv"}).text
    assert "# Natija" in csv_text and "value_max" in csv_text
    html_resp = client.get(f"{BASE}/runs/{run_id}/export", params={"format": "html"})
    assert "<script" not in html_resp.text and "Sintetik baholash" in html_resp.text
    assert "moslik tekshiruvi, tasdiq emas" in bundle["number_check"]
    assert "moslik tekshiruvi" in csv_text and "moslik tekshiruvi" in html_resp.text
    assert html_resp.headers["content-security-policy"].startswith("default-src 'none'")
    with engine.connect() as conn:
        audited = conn.execute(
            select(audit_events.c.details["format"].astext).where(
                audit_events.c.action == "analyst.run_export", audit_events.c.resource_id == run_id
            )
        ).scalars()
        assert sorted(audited) == ["csv", "html", "json"]

    users.login(client, ["reviewer"])  # ai.use without market.export
    assert client.get(f"{BASE}/runs/{run_id}/export").status_code in (403, 404)


def test_not_configured_budget_and_permission(client, users, app, engine) -> None:  # type: ignore[no-untyped-def]
    login = users.login(client, ["analyst"])
    session_id = new_session(client)
    app.dependency_overrides[analyst_router.analyst_config] = lambda: analyst_config(ANTHROPIC_API_KEY="")
    try:
        resp = client.post(f"{BASE}/sessions/{session_id}/turns", json={"text": "salom"})
        assert resp.status_code == 503 and resp.json()["code"] == "analyst_not_configured"
        status = client.get(f"{BASE}/status").json()
        assert status["configured"] is False and status["missing"] == ["ANTHROPIC_API_KEY"]

        app.dependency_overrides[analyst_router.analyst_config] = lambda: analyst_config(
            daily_token_budget=1000
        )
        with engine.begin() as conn:
            conn.execute(
                ai.analyst_usage_daily.insert().values(
                    owner_id=uuid.UUID(login["user"]["id"]),
                    day=tashkent_today(),
                    runs=1,
                    input_tokens=900,
                    output_tokens=200,
                )
            )
        resp = client.post(f"{BASE}/sessions/{session_id}/turns", json={"text": "salom"})
        assert resp.status_code == 429 and resp.json()["code"] == "budget_exceeded"
    finally:
        app.dependency_overrides.pop(analyst_router.analyst_config, None)

    users.login(client, ["data_operator"])  # no ai.use
    assert client.get(f"{BASE}/sessions").status_code == 403


def test_suggestions_are_answerable_from_snapshot_coverage(client, users, analyst_snapshot) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    items = client.get(f"{BASE}/suggestions").json()
    answerable = [s for s in items if not s["requires"]]
    assert answerable and all(s["state"].get("dataset_id") for s in answerable)
    con = open_snapshot(SNAPSHOT_ID, str(analyst_snapshot))
    catalog = {d.dataset_id: d for d in observations.datasets(con)}
    for s in answerable:
        d = catalog[s["state"]["dataset_id"]]  # the dataset exists in the current snapshot
        if "korxona" in s["question"] or "sotuvchi" in s["question"]:
            assert d.entity_level == "seller", s["question"]
        price_type = primary_price_type(d)
        products = s["state"].get("product_keys") or [p.product_key for p in d.product_keys]
        periods = {
            key: con.execute(
                "SELECT count(DISTINCT obs_date) FROM obs.price_observations "
                "WHERE dataset_id = ? AND product_key = ? AND price_type = ? AND eligible",
                [
                    d.dataset_id,
                    key,
                    "range_min" if price_type.price_type == RANGE_PAIR else price_type.price_type,
                ],
            ).fetchone()[0]
            for key in products
        }
        assert max(periods.values()) >= 2, s["question"]
        if s["state"].get("product_keys"):
            assert price_phrase(price_type) in s["question"]
            assert price_type.price_type == "range" or "minimal va maksimal" not in s["question"]
    # the fiscal receipts area is hidden in the final (docs/PRODUCT.md): no entry question points at it
    assert not [s for s in items if s["requires"] or s["state"].get("market_type") == "fiscal_retail"]


def test_one_active_run_per_session_and_two_per_user(client, users, engine, replay) -> None:  # type: ignore[no-untyped-def]
    owner = users.login(client, ["analyst"])["user"]["id"]
    sessions = [new_session(client) for _ in range(3)]

    def running(session_id: str) -> str:
        with engine.begin() as conn:
            _u, _t, run_id = store.start_turn(
                conn,
                owner_id=owner,
                session_id=session_id,
                question="Davom etmoqda",
                mode="standard",
                model="claude-sonnet-5-5",
                context={},
                state=SessionState(),
                snapshot_id=None,
                request_id=None,
            )
        return run_id

    first = running(sessions[0])
    resp = client.post(f"{BASE}/sessions/{sessions[0]}/turns", json={"text": "Yana savol"})
    assert (
        resp.status_code == 429
        and resp.json()["code"] == "run_in_progress"
        and resp.json()["run_id"] == first
    )
    running(sessions[1])
    resp = client.post(f"{BASE}/sessions/{sessions[2]}/turns", json={"text": "Uchinchi savol"})
    assert resp.status_code == 429 and resp.json()["code"] == "too_many_active_runs"
    assert client.post(f"{BASE}/runs/{first}/cancel").status_code == 200
    assert kinds(ask(client, sessions[2], "Shakar narxi qanday o‘zgardi?"))[-1] == "run.finished"


@pytest.mark.usefixtures("analyst_snapshot")
def test_a_repeated_block_is_shown_once_and_an_answer_has_one_follow_up(client, users, scripted) -> None:  # type: ignore[no-untyped-def]
    # the public demo's answer showed the same follow_up block twice
    limitation = {"block": {"type": "limitation", "text": "Ma’lumot yetarli emas.", "severity": "material"}}
    follow = {"block": {"type": "follow_up", "actions": [{"label": "Keyingi", "question": "Keyingi savol?"}]}}
    other = {"block": {"type": "follow_up", "actions": [{"label": "Boshqa", "question": "Boshqa savol?"}]}}
    fake = scripted(
        [
            assistant(
                tool_use(0, "emit_block", limitation),
                tool_use(1, "emit_block", follow),
                tool_use(2, "emit_block", follow),
                tool_use(3, "emit_block", other),
                stop_reason="tool_use",
            ),
            assistant(text(0, "Tayyor.")),
        ]
    )
    users.login(client, ["analyst"])
    events = ask(client, new_session(client), "Shakar narxi qanday o‘zgardi?")
    assert kinds(events)[-1] == "run.finished"
    assert [e["block"]["type"] for e in of(events, "block")] == ["limitation", "follow_up"]
    replies = fake.requests[1]["messages"][-1]["content"]
    assert not replies[2].get("is_error") and "already_shown" in replies[2]["content"]  # not an error
    assert replies[3]["is_error"] is True and "at most one" in replies[3]["content"]
