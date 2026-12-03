"""Surveillance routes against PostgreSQL: current-snapshot resolution, permissions, validation (422), the run job and
its stored episodes and signals, the Excel export, upload verification and the latency of a matrix page."""

from __future__ import annotations

import io
import json
import statistics
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from openpyxl import load_workbook
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from surveillance_helpers import DAYS
from test_surveillance_upload import sample_csv

from xray.db.schema import ana, reg
from xray.modules.ops.jobs import claim, run_one
from xray.modules.surveillance import service, store
from xray.warehouse.access import invalidate_cache
from xray.warehouse.testing import TRUTH, build_fixture_snapshot

SNAPSHOT_ID = "snp_surveillance_api"
BASE = "/api/v1/surveillance"
DS = TRUTH.daily_dataset
WINDOW = {"dataset_id": DS, "date_from": DAYS[0].isoformat(), "date_to": DAYS[-1].isoformat()}
RATE_ID = uuid.UUID("00000000-0000-7000-8000-00000000716a")


@pytest.fixture(scope="module")
def current_snapshot(engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:  # type: ignore[no-untyped-def]
    """Its own fixture file registered as the current ready snapshot, and a test base rate of 5 % (test data only)."""
    path = tmp_path_factory.mktemp("surveillance_api") / "fixture.duckdb"
    build_fixture_snapshot(path)
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        stmt = insert(ana.snapshots).values(
            id=SNAPSHOT_ID,
            status="ready",
            code_version="test",
            inputs={"fixture": True},
            path=str(path),
            is_current=True,
        )
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=[ana.snapshots.c.id],
                set_={"status": "ready", "path": str(path), "is_current": True},
            )
        )
        conn.execute(
            reg.reference_rates.insert().values(
                id=RATE_ID,
                rate_id="cbu_base_rate",
                value=5.0,
                effective_from=date(2024, 1, 1),
                source_url="test://surveillance-api",
                retrieved_at=datetime(2026, 12, 2, tzinfo=UTC),
            )
        )
    invalidate_cache()
    service.clear_cache()
    yield SNAPSHOT_ID
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == SNAPSHOT_ID).values(is_current=False))
        conn.execute(delete(reg.reference_rates).where(reg.reference_rates.c.id == RATE_ID))
    invalidate_cache()


def test_authentication_is_required(client, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    client.headers.pop("X-CSRF-Token", None)
    client.cookies.clear()
    assert client.get(f"{BASE}/datasets").status_code == 401
    assert client.get(f"{BASE}/uzex/matrix", params=WINDOW).status_code == 401


def test_datasets_and_rules(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(f"{BASE}/datasets")
    assert resp.status_code == 200, resp.text
    daily = next(d for d in resp.json() if d["dataset_id"] == DS)
    assert daily["price_types"][0] == {"price_type": "range_min", "label_uz": "minimal narx", "primary": True}
    assert daily["data_class"] == "synthetic_evaluation" and daily["series_count"] == 8
    rules = client.get(f"{BASE}/rules")
    assert rules.status_code == 200
    assert {r["rule_id"] for r in rules.json()} >= {"sharp_price_swing", "price_episode", "insufficient_data"}


def test_matrix_page(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(f"{BASE}/uzex/matrix", params={**WINDOW, "limit": 2, "sort": "cumulative_desc"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (
        body["context"]["snapshot_id"] == current_snapshot
        and body["context"]["provenance"] == "synthetic_evaluation"
    )
    assert body["total_rows"] == 4 and [r["entity_id"] for r in body["rows"]] == ["E2", "E1"]
    assert {i["flag"] for i in body["legend"] if i["tone"] == "flag"} == {
        "consecutive_increase",
        "sudden_increase",
        "sharp_price_swing",
    }
    cell = body["rows"][0]["cells"][body["dates"].index(DAYS[60].isoformat())]
    assert cell["price"] == "13392000.0000" and "sudden_increase" in cell["flags"]  # exact money as a string
    swing = next(i for i in body["legend"] if i["flag"] == "sharp_price_swing")
    assert "hisoblanmadi" not in swing["condition"]  # the stored test base rate is used
    assert any("716" in x and "kuzatilgan emas" in x for x in body["limitations"])  # synthetic: not evaluated


def test_matrix_page_states_what_it_applied(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    """Contract v3 and review M5: the applied mode and floor, the row's region, and cells only for the page's rows."""
    users.login(client, ["analyst"])
    body = client.get(f"{BASE}/uzex/matrix", params={**WINDOW, "limit": 1}).json()
    assert body["mode"] == "strict" and body["min_move_pct"] == 0.01  # the active rule's floor
    [row] = body["rows"]
    # the fixture's norm.regions has no name for this region, so the region as recorded is the label
    assert row["region_id"] == "toshkent_viloyati" and row["region_label"] == "toshkent_viloyati"
    assert row["series_key"].endswith("|toshkent_viloyati|-") and len(row["cells"]) == len(body["dates"])
    raw = client.get(f"{BASE}/uzex/matrix", params={**WINDOW, "limit": 1, "min_move_pct": 0}).json()
    assert raw["min_move_pct"] == 0
    below = next(i for i in raw["legend"] if i["flag"] == "below_min_move")
    assert "chegara 0" in below["condition"] and "< 0 %" not in below["condition"]  # review L7


def test_episode_status_is_as_of_the_coverage_end(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    """Review L4: a date_to past the data does not make old episodes current; the response says as of when."""
    users.login(client, ["analyst"])
    params = {
        "dataset_id": DS,
        "date_from": DAYS[-30].isoformat(),
        "date_to": (DAYS[-1] + timedelta(days=200)).isoformat(),
    }
    body = client.get(f"{BASE}/uzex/matrix", params=params).json()
    assert any(f"{DAYS[-1].isoformat()} holatiga ko‘ra" in x for x in body["limitations"])


def test_matrix_validation_is_422(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    url = f"{BASE}/uzex/matrix"
    unknown = client.get(url, params={"dataset_id": "no_such_dataset"})
    assert unknown.status_code == 422 and unknown.json()["code"] == "unknown_dataset"
    for bad in (
        {"unexpected": "x"},
        {"limit": 0},
        {"mode": "loose"},
        {"min_move_pct": -1},
        {"sort": "price"},
    ):
        assert client.get(url, params={**WINDOW, **bad}).status_code == 422, bad
    wrong_type = client.get(url, params={**WINDOW, "price_type": "executed"})
    assert wrong_type.status_code == 422 and wrong_type.json()["code"] == "unknown_price_type"
    reversed_window = client.get(
        url, params={**WINDOW, "date_from": DAYS[-1].isoformat(), "date_to": DAYS[0].isoformat()}
    )
    assert reversed_window.status_code == 422 and reversed_window.json()["code"] == "invalid_window"
    too_long = client.get(url, params={**WINDOW, "date_from": (DAYS[-1] - timedelta(days=400)).isoformat()})
    assert too_long.status_code == 422 and too_long.json()["code"] == "window_too_long"  # review M5
    assert too_long.json()["max_window_days"] == 400
    exactly = client.get(url, params={**WINDOW, "date_from": (DAYS[-1] - timedelta(days=399)).isoformat()})
    assert exactly.status_code == 200, exactly.text


def test_matrix_export(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["admin"])  # market.read without market.export
    assert client.get(f"{BASE}/uzex/matrix.xlsx", params=WINDOW).status_code == 403
    users.login(client, ["analyst"])
    resp = client.get(f"{BASE}/uzex/matrix.xlsx", params={**WINDOW, "mode": "non_decreasing"})
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "attachment" in resp.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(resp.content))
    assert wb.sheetnames == ["Matritsa", "Belgilar", "Izoh"]
    ws = wb["Matritsa"]
    head = {ws.cell(r, 1).value: ws.cell(r, 2).value for r in range(1, 20)}
    assert head["Ma’lumot sinfi"] == "Sintetik baholash (synthetic_evaluation)"
    assert head["Ma’lumotlar to‘plami"] == f"Sun’iy sinov ma’lumoti ({DS})"
    assert head["mode"] == "non_decreasing" and head["date_from"] == DAYS[0].isoformat()
    assert head["date_to"] == DAYS[-1].isoformat() and head["min_move_pct"] == "0.01 — qoida"
    defaulted = client.get(
        f"{BASE}/uzex/matrix.xlsx", params={"dataset_id": DS, "date_to": DAYS[-1].isoformat()}
    )
    ws2 = load_workbook(io.BytesIO(defaulted.content))["Matritsa"]
    head2 = {ws2.cell(r, 1).value: ws2.cell(r, 2).value for r in range(1, 20)}
    # review L10: the applied window, not the first and last displayed dates
    assert (
        head2["date_from"]
        == f"{(DAYS[-1] - timedelta(days=service.DEFAULT_WINDOW_DAYS - 1)).isoformat()} — standart oyna"
    )
    assert head["price_type"] == "range_min (minimal narx) — standart"
    cells = [c for row in wb.worksheets for line in row.iter_rows() for c in line if c.value is not None]
    assert all(c.data_type != "f" for c in cells)
    red = [c for line in ws.iter_rows() for c in line if c.fill.fgColor.rgb in ("00F4C7C3", "FFF4C7C3")]
    assert red and all(c.comment is not None and c.comment.text for c in red)
    assert wb["Belgilar"].max_row == len(red) + 1


def test_enterprise_series_api(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(f"{BASE}/uzex/enterprises/E1", params={"dataset_id": DS, "price_type": "range_max"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["series_key"].endswith("|E1|sugar~fx000003|range_max|t|exchange|spot|toshkent_viloyati|-")
    assert body["price_unit_label"] == "so‘m/t" and body["spec_label"] == "Shakar TS-2, 50 kg (sinov)"
    assert [e["increases"] for e in body["episodes"]] == [5]
    missing = client.get(f"{BASE}/uzex/enterprises/E9", params={"dataset_id": DS})
    assert missing.status_code == 422 and missing.json()["code"] == "unknown_series"


def _drain(engine) -> list[str]:  # type: ignore[no-untyped-def]
    import xray.modules.surveillance.jobs  # noqa: F401  (registers the handler)

    outcomes = []
    while (row := claim(engine, ["surveillance.run"])) is not None:
        outcomes.append(run_one(engine, row))
    return outcomes


def test_run_job_stores_episodes_and_signals(client, users, engine, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])  # no screening.run
    assert client.post(f"{BASE}/runs", json={"dataset_id": DS}).status_code == 403
    users.login(client, ["data_operator"])
    before = len(client.get(f"{BASE}/runs", params={"dataset_id": DS}).json())
    bad = client.post(f"{BASE}/runs", json={"dataset_id": "no_such_dataset"})
    assert bad.status_code == 422 and bad.json()["code"] == "unknown_dataset"
    assert client.post(f"{BASE}/runs", json={"dataset_id": DS, "extra": 1}).status_code == 422
    first = client.post(f"{BASE}/runs", json={"dataset_id": DS})
    assert first.status_code == 202, first.text
    again = client.post(f"{BASE}/runs", json={"dataset_id": DS})
    assert again.json()["job_id"] == first.json()["job_id"]  # a queued run is not duplicated
    assert _drain(engine) == ["succeeded"]
    runs = client.get(f"{BASE}/runs", params={"dataset_id": DS}).json()
    assert len(runs) == before + 1
    assert runs[0]["status"] == "succeeded" and runs[0]["snapshot_id"] == current_snapshot
    assert len(runs[0]["rule_versions"]) == 11 and runs[0]["counts"]["episodes"] == 4

    users.login(client, ["analyst"])
    eps = client.get(f"{BASE}/price-episodes", params={"dataset_id": DS}).json()
    assert eps["total"] == 4 and all(uuid.UUID(e["id"]) for e in eps["items"])
    assert eps["items"][0]["start_date"] == DAYS[60].isoformat()  # newest first
    e1 = client.get(f"{BASE}/price-episodes", params={"dataset_id": DS, "entity_id": "E1"}).json()
    assert e1["total"] == 2 and {e["observed_days"] for e in e1["items"]} == {5}
    big = client.get(f"{BASE}/price-episodes", params={"dataset_id": DS, "min_cumulative_pct": 6}).json()
    assert {e["entity_id"] for e in big["items"]} == {"E2"}

    sig = client.get(f"{BASE}/signals", params={"dataset_id": DS, "limit": 500}).json()
    assert sig["total"] == runs[0]["counts"]["signals"] and sig["items"][0]["priority_tier"] == "medium"
    # synthetic data: the 716 rule is not evaluated even with a stored base rate (review H1)
    swings = client.get(f"{BASE}/signals", params={"dataset_id": DS, "kind": "sharp_price_swing"}).json()
    assert swings["total"] == 0
    only_e1 = client.get(
        f"{BASE}/signals", params={"dataset_id": DS, "entity_id": "E1", "tier": "medium"}
    ).json()
    expected = [x["id"] for x in sig["items"] if x["entity_id"] == "E1" and x["priority_tier"] == "medium"]
    # persistent and deviation, for range_min and range_max
    assert only_e1["total"] == len(expected) == 4 and [x["id"] for x in only_e1["items"]] == expected
    one = sig["items"][0]
    detail = client.get(f"{BASE}/signals/{one['id']}")
    assert detail.status_code == 200 and detail.json() == one
    assert detail.json()["evidence_observation_ids"]
    assert client.get(f"{BASE}/signals/{uuid.uuid4()}").status_code == 404
    assert client.get(f"{BASE}/signals/not-a-uuid").status_code == 404
    assert client.get(f"{BASE}/signals", params={"dataset_id": DS, "tier": "urgent"}).status_code == 422

    series = client.get(f"{BASE}/uzex/enterprises/E1", params={"dataset_id": DS}).json()
    stored = {e["id"] for e in e1["items"]}
    assert {e["id"] for e in series["episodes"]} <= stored  # the live series links to the stored records
    assert series["signals"] and {s["id"] for s in series["signals"]} <= {s["id"] for s in sig["items"]}

    # Episode.signal_ids: the stored signals on the episode's series inside its period, the same live and stored
    by_id = {x["id"]: x for x in sig["items"]}
    all_eps = client.get(f"{BASE}/price-episodes", params={"dataset_id": DS, "limit": 500}).json()["items"]
    for e in all_eps:
        for i in e["signal_ids"]:
            x = by_id[i]
            assert x["series_key"] == e["series_key"]
            assert e["start_date"] <= x["start_date"] and x["end_date"] <= e["end_date"]
    persistent = [x for x in sig["items"] if x["kind"] == "persistent_price_increase"]
    assert persistent and all(
        sum(x["id"] in e["signal_ids"] for e in all_eps) == 1 for x in persistent
    )  # a persistent increase is exactly one episode
    stored_links = {e["id"]: e["signal_ids"] for e in all_eps}
    assert all(e["signal_ids"] == stored_links[e["id"]] for e in series["episodes"])

    users.login(client, ["admin"])  # no signals.read
    assert client.get(f"{BASE}/signals", params={"dataset_id": DS}).status_code == 403


def test_overview_counts_the_latest_run_by_class(client, users, engine, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    """The command center's counts (directive 08): one entry per data class over the latest run, by tier and state."""
    users.login(client, ["data_operator"])
    assert client.post(f"{BASE}/runs", json={"dataset_id": DS}).status_code == 202
    assert _drain(engine) == ["succeeded"]
    users.login(client, ["analyst"])
    run = client.get(f"{BASE}/runs", params={"dataset_id": DS}).json()[0]
    signals = client.get(f"{BASE}/signals", params={"dataset_id": DS, "limit": 500}).json()["items"]
    body = client.get(f"{BASE}/overview")
    assert body.status_code == 200, body.text
    out = body.json()
    assert out["snapshot_id"] == current_snapshot and DS not in out["datasets_without_run"]
    assert len({c["data_class"] for c in out["classes"]}) == len(
        out["classes"]
    )  # one entry per class, never mixed
    [mine] = [c for c in out["classes"] if DS in c["dataset_ids"]]
    assert {s["data_class"] for s in signals} == {mine["data_class"]}
    assert mine["total"] == run["counts"]["signals"] == len(signals) > 0
    assert mine["computed_at"] is not None
    for tier in ("high", "medium", "low", "info"):
        assert mine[tier] == sum(s["priority_tier"] == tier for s in signals)
    assert mine["untriaged"] + mine["reviewing"] + mine["escalated"] + mine["dismissed"] == mine["total"]
    # a surveillance signal takes its state through an investigation case (linking sets "reviewing"); take one that
    # no other test has put in a case, so it is still untriaged
    from xray.db.schema import inv

    with engine.connect() as conn:
        cased = set(conn.execute(select(inv.case_signals.c.signal_key)).scalars())
    fresh = next(s for s in signals if s["signal_key"] not in cased)
    opened = client.post(
        "/api/v1/cases",
        json={"title": "Kuzatuv signali", "summary": "Hisoblagich testi.", "signal_ids": [fresh["id"]]},
    )
    assert opened.status_code == 201, opened.text
    after = next(c for c in client.get(f"{BASE}/overview").json()["classes"] if DS in c["dataset_ids"])
    assert (after["reviewing"], after["untriaged"]) == (mine["reviewing"] + 1, mine["untriaged"] - 1)
    users.login(client, ["admin"])  # no signals.read
    assert client.get(f"{BASE}/overview").status_code == 403


def test_episode_context_is_resolved_and_opens_a_case(client, users, engine, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    """Directive 09 §7: an episode's context in one call, from the matrix's own computation; its case draft opens a
    case as it is, and the context then names that case to a member, never to an outsider."""
    from xray.db.schema import inv

    users.login(client, ["data_operator"])
    assert client.post(f"{BASE}/runs", json={"dataset_id": DS}).status_code == 202
    assert _drain(engine) == ["succeeded"]
    with engine.connect() as conn:  # signal keys another test already put in an open case
        taken = set(
            conn.execute(
                select(inv.case_signals.c.signal_key)
                .join(inv.cases, inv.cases.c.id == inv.case_signals.c.case_id)
                .where(inv.cases.c.status.in_(["open", "in_review", "awaiting_evidence", "escalated"]))
            ).scalars()
        )
    users.login(client, ["analyst"])
    signals = {
        x["id"]: x
        for x in client.get(f"{BASE}/signals", params={"dataset_id": DS, "limit": 500}).json()["items"]
    }
    episodes = client.get(f"{BASE}/price-episodes", params={"dataset_id": DS, "limit": 500}).json()["items"]
    e = next(
        x
        for x in episodes
        if x["signal_ids"] and not {signals[i]["signal_key"] for i in x["signal_ids"]} & taken
    )
    params = {
        k: e[k] for k in ("dataset_id", "entity_id", "episode_key", "product_key", "price_type", "series_key")
    }
    got = client.get(f"{BASE}/episode-context", params=params)
    assert got.status_code == 200, got.text
    c = got.json()
    assert (
        c["episode"]["id"] == e["id"] and c["episode"]["signal_ids"] == e["signal_ids"]
    )  # the stored records
    assert c["context"]["snapshot_id"] == current_snapshot and c["context"]["provenance"] == e["data_class"]
    dates = [x["date"] for x in c["cells"]]
    assert dates[0] == e["before_date"] and dates[-1] == e["end_date"] and dates == sorted(dates)
    in_cells = [i for x in c["cells"] for i in x["observation_ids"]]
    assert set(e["observation_ids"]) <= set(in_cells)
    assert [x["observation_id"] for x in c["sources"]] == list(dict.fromkeys(in_cells))
    b = c["benchmark"]
    assert b["subject_pct"] == e["cumulative_pct"] and b["members"] == len(b["series_keys"])
    if b["median_pct"] is not None:
        assert abs(b["deviation_pp"] - (e["cumulative_pct"] - b["median_pct"])) < 1e-9
    assert {x["id"] for x in c["signals"]} == set(e["signal_ids"])
    assert all(e["start_date"] <= x["start_date"] and x["end_date"] <= e["end_date"] for x in c["signals"])
    draft = c["case_draft"]
    assert draft["signal_ids"] == e["signal_ids"] and draft["entity_ids"] == [e["entity_id"]]
    assert (draft["dataset_id"], draft["product_key"], draft["data_class"]) == (
        DS,
        e["product_key"],
        e["data_class"],
    )
    assert (draft["period_start"], draft["period_end"]) == (e["start_date"], e["end_date"])
    assert c["open_case"] is None and any("yo‘llanma" in x for x in c["limitations"])
    opened = client.post("/api/v1/cases", json=draft)  # the draft is accepted as it is
    assert opened.status_code == 201, opened.text
    again = client.get(f"{BASE}/episode-context", params=params).json()
    assert again["open_case"]["number"] == opened.json()["number"]
    users.login(client, ["analyst"])  # another analyst: not a member, so the case is not named
    assert client.get(f"{BASE}/episode-context", params=params).json()["open_case"] is None
    missing = client.get(f"{BASE}/episode-context", params={**params, "episode_key": "no-such-episode"})
    assert missing.status_code == 404 and missing.json()["code"] == "episode_not_found"
    users.login(client, ["admin"])  # no signals.read
    assert client.get(f"{BASE}/episode-context", params=params).status_code == 403


def test_post_without_csrf_is_rejected(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["data_operator"])
    token = client.headers.pop("X-CSRF-Token")
    try:
        resp = client.post(f"{BASE}/runs", json={"dataset_id": DS})
        assert resp.status_code == 403 and resp.json()["code"] == "csrf_failed"
    finally:
        client.headers["X-CSRF-Token"] = token


def test_verify_upload_api(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    raw, _ = sample_csv()
    url = f"{BASE}/verify-upload"
    ok = client.post(
        url, files={"file": ("narxlar.csv", raw, "text/csv")}, data={"data_class": "observed_public"}
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["rows_accepted"] == 36 and body["episodes"][0]["observation_ids"][0] == "line:8"  # header = 1
    assert {s["kind"] for s in body["signals"]} == {"persistent_price_increase", "abnormal_market_deviation"}
    bad_class = client.post(url, files={"file": ("x.csv", raw, "text/csv")}, data={"data_class": "retail"})
    assert bad_class.status_code == 422 and bad_class.json()["code"] == "invalid_data_class"
    bad_header = client.post(
        url, files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")}, data={"data_class": "observed_public"}
    )
    assert bad_header.status_code == 422 and bad_header.json()["code"] == "csv_header"
    assert client.post(url, data={"data_class": "observed_public"}).status_code == 422  # no file


def test_synthetic_fixture_verifies_completely_over_http(client, users, engine) -> None:  # type: ignore[no-untyped-def]
    """The hand-made test fixture (not data) through the endpoint: every row accepted, its 10 hand-computed episodes."""
    from surveillance_helpers import synthetic_fixture_bytes

    users.login(client, ["analyst"])
    body = client.post(
        f"{BASE}/verify-upload",
        files={"file": ("synthetic_sugar_v1.csv", synthetic_fixture_bytes(), "text/csv")},
        data={"data_class": "observed_public"},
    ).json()
    assert body["data_class"] == "observed_public"
    assert (body["rows_read"], body["rows_accepted"], body["rejected_total"]) == (68, 68, 0)
    assert (
        body["series"] == 4 and body["episodes_total"] == len(body["episodes"]) == 9
    )  # see test_surveillance_recompute (B-1: the rise across the 3-day gap is in no episode)
    # Registry B as the next build copies it: sugar outside the basket is a limitation, never a rejection
    from xray.modules.regulatory.service import monitored_products

    with engine.connect() as conn:
        basket = {r[4] for r in monitored_products(conn) if r[0] == "essential_goods"}
    outside = [x for x in body["limitations"] if x.startswith("716 savati tashqarisida")]
    assert bool(outside) == ("sugar" not in basket)


def test_upload_sample_is_withdrawn(client, users) -> None:  # type: ignore[no-untyped-def]
    """README decision 13: no reference file is served; the route answers 404 with the reason and reads no file."""
    users.login(client, ["analyst"])
    resp = client.get(f"{BASE}/upload-sample")
    assert resp.status_code == 404 and resp.json()["code"] == "upload_sample_unavailable"
    assert "uzex" not in resp.text.lower()


def test_upload_templates_download(client, users) -> None:  # type: ignore[no-untyped-def]
    assert client.get(f"{BASE}/upload-template.csv").status_code == 401
    users.login(client, ["analyst"])
    for suffix, media in (("csv", "text/csv"), ("xlsx", "application/vnd.openxmlformats")):
        got = client.get(f"{BASE}/upload-template.{suffix}")
        assert got.status_code == 200 and got.headers["content-type"].startswith(media)
        assert f'filename="narx-kuzatuv-shablon-v1.{suffix}"' in got.headers["content-disposition"]
        assert got.content


def test_upload_sample_requires_login(client) -> None:  # type: ignore[no-untyped-def]
    client.cookies.clear()
    assert client.get(f"{BASE}/upload-sample").status_code == 401


def test_verify_upload_is_rate_limited_per_user(client, users) -> None:  # type: ignore[no-untyped-def]
    from xray.modules.surveillance import upload

    users.login(client, ["analyst"])
    raw, _ = sample_csv()
    url = f"{BASE}/verify-upload"
    for _ in range(upload.RATE_LIMIT_PER_MINUTE):
        ok = client.post(
            url, files={"file": ("x.csv", raw, "text/csv")}, data={"data_class": "observed_public"}
        )
        assert ok.status_code == 200, ok.text
    limited = client.post(
        url, files={"file": ("x.csv", raw, "text/csv")}, data={"data_class": "observed_public"}
    )
    assert limited.status_code == 429 and limited.json()["code"] == "upload_rate_limited"
    users.login(client, ["analyst"])  # another user has their own budget
    other = client.post(
        url, files={"file": ("x.csv", raw, "text/csv")}, data={"data_class": "observed_public"}
    )
    assert other.status_code == 200, other.text


def test_matrix_page_latency(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    """Measured, not tuned: one cold request (series computed and cached) and 30 page requests on the fixture."""
    users.login(client, ["analyst"])
    service.clear_cache()
    params = {**WINDOW, "limit": 2}
    t0 = time.perf_counter()
    assert client.get(f"{BASE}/uzex/matrix", params=params).status_code == 200
    cold = time.perf_counter() - t0
    warm = []
    for i in range(30):
        t0 = time.perf_counter()
        resp = client.get(f"{BASE}/uzex/matrix", params={**params, "offset": i % 4, "sort": "entity"})
        warm.append(time.perf_counter() - t0)
        assert resp.status_code == 200
    p50 = statistics.median(warm)
    p95 = sorted(warm)[int(0.95 * len(warm)) - 1]
    print(
        f"\nmatrix page latency (fixture, 4 series x 120 trading days): cold {cold * 1000:.0f} ms, "
        f"warm p50 {p50 * 1000:.0f} ms, p95 {p95 * 1000:.0f} ms"
    )
    assert p95 < 1.0 and cold < 5.0


# ---------------------------------------------------------------------------------------------------------- CLI


def _cli(capsys, *argv: str) -> tuple[int, dict, str]:  # type: ignore[no-untyped-def]
    from xray.cli import main

    capsys.readouterr()
    code = main(["surveillance", "run", *argv])
    out = capsys.readouterr()
    return code, (json.loads(out.out) if out.out.strip() else {}), out.err


def test_cli_run_wait_one_dataset(engine, current_snapshot: str, capsys) -> None:  # type: ignore[no-untyped-def]
    code, out, err = _cli(capsys, "--dataset", DS, "--wait")
    assert code == 0, err
    [job] = out["jobs"]
    assert job["status"] == "succeeded" and job["dataset_id"] == DS
    result = job["result"]
    assert result["snapshot_id"] == current_snapshot and result["scope"] == "datasets"
    assert result["rule_versions"]["price_episode"] == "3" and len(result["rule_versions"]) == 11
    [run] = result["runs"]
    assert run["dataset_id"] == DS and run["status"] == "succeeded" and run["counts"]["episodes"] == 4
    with engine.connect() as conn:
        stored = store.list_runs(conn, DS)[0]
    assert stored.id == run["run_id"] and stored.rule_versions == result["rule_versions"]


def test_cli_run_wait_every_daily_dataset(engine, current_snapshot: str, capsys) -> None:  # type: ignore[no-untyped-def]
    code, out, err = _cli(capsys, "--wait")
    assert code == 0, err
    [job] = out["jobs"]
    assert job["dataset_id"] == "all_daily" and job["status"] == "succeeded"
    result = job["result"]
    assert result["scope"] == "all_daily" and result["skipped_datasets"] == []
    assert sorted(r["dataset_id"] for r in result["runs"]) == sorted([TRUTH.daily_dataset, TRUTH.dataset_id])
    assert all(r["status"] == "succeeded" for r in result["runs"])
    with engine.connect() as conn:
        for r in result["runs"]:
            stored = store.list_runs(conn, r["dataset_id"])[0]
            assert stored.id == r["run_id"] and stored.snapshot_id == current_snapshot
            assert stored.rule_versions == result["rule_versions"]  # one rule set for the whole job


def test_cli_run_queues_and_reuses_covering_jobs(engine, current_snapshot: str, capsys) -> None:  # type: ignore[no-untyped-def]
    code, out, _ = _cli(capsys, "--dataset", DS)
    assert code == 0
    [first] = out["jobs"]
    assert first["status"] == "queued" and first["reused"] is False
    _, again, _ = _cli(capsys, "--dataset", DS)
    assert again["jobs"][0]["job_id"] == first["job_id"] and again["jobs"][0]["reused"] is True
    _, every, _ = _cli(capsys)
    assert every["jobs"][0]["dataset_id"] == "all_daily" and every["jobs"][0]["reused"] is False
    # a queued all-daily job covers a single dataset that has no job of its own
    _, registry, _ = _cli(capsys, "--dataset", TRUTH.dataset_id)
    assert (
        registry["jobs"][0]["job_id"] == every["jobs"][0]["job_id"] and registry["jobs"][0]["reused"] is True
    )
    assert _drain(engine) == ["succeeded", "succeeded"]


def test_cli_run_rejects_an_unknown_dataset(engine, current_snapshot: str, capsys) -> None:  # type: ignore[no-untyped-def]
    code, out, err = _cli(capsys, "--dataset", "no_such_dataset", "--wait")
    assert code == 2 and out == {} and "unknown_dataset" in err
    assert _drain(engine) == []  # nothing was queued


# ---------------------------------------------------------------------------------------------------------- review L8


def test_run_requests_dedupe_through_the_job_key(engine, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    from xray.db.schema.ops import jobs as jobs_table
    from xray.modules.surveillance import runner

    assert _drain(engine) is not None  # nothing of earlier tests left queued
    with engine.begin() as conn:
        first, _, created = runner.enqueue_run(conn, DS, created_by=None)
        again, _, created_again = runner.enqueue_run(conn, DS, created_by=None)
    assert created and not created_again and again == first
    assert _drain(engine) == ["succeeded"]
    with engine.begin() as conn:
        later, status, created_later = runner.enqueue_run(conn, DS, created_by=None)
        keys = dict(
            conn.execute(
                select(jobs_table.c.id, jobs_table.c.idempotency_key).where(
                    jobs_table.c.id.in_([first, later])
                )
            ).all()
        )
    assert created_later and status == "queued" and later != first
    assert keys == {first: None, later: f"surveillance.run|{DS}"}  # a finished job released its key
    assert _drain(engine) == ["succeeded"]


def test_a_run_follows_its_job(engine, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    """A run left 'running' by a job that failed reports the job's status, and a new attempt closes it."""
    from xray.db.schema.ops import jobs as jobs_table
    from xray.modules.ops import jobs
    from xray.modules.surveillance.rules import default_rules

    dataset = "l8_orphan_run"
    with engine.begin() as conn:
        job_id = jobs.enqueue(conn, "test.surveillance_orphan", {}, max_attempts=1)
        conn.execute(update(jobs_table).where(jobs_table.c.id == job_id).values(status="failed"))
        store.create_run(
            conn,
            snapshot_id=current_snapshot,
            dataset_id=dataset,
            rules=default_rules(),
            job_id=job_id,
            triggered_by=None,
        )
    try:
        with engine.begin() as conn:
            [run] = store.list_runs(conn, dataset)
            assert run.status == "failed"
            assert store.fail_leftover_runs(conn, job_id) == 1
            stored = conn.execute(
                select(ana.screening_runs.c.status).where(ana.screening_runs.c.dataset_id == dataset)
            ).scalar_one()
            assert stored == "failed"
    finally:
        with engine.begin() as conn:
            conn.execute(delete(ana.screening_runs).where(ana.screening_runs.c.dataset_id == dataset))
            conn.execute(delete(jobs_table).where(jobs_table.c.id == job_id))


def test_replay_serves_the_stored_days_of_a_product(client, users) -> None:  # type: ignore[no-untyped-def]
    """Decision 46: GET /surveillance/replay over the stored snapshot; every value carries its observations."""
    users.login(client, ["analyst"])
    [e] = client.get(f"{BASE}/price-episodes", params={"dataset_id": DS, "limit": 1}).json()["items"]
    params = {
        "dataset_id": DS,
        "product_key": e["product_key"],
        "price_type": e["price_type"],
        "date_to": e["end_date"],
    }
    out = client.get(f"{BASE}/replay", params=params)
    assert out.status_code == 200, out.text
    body = out.json()
    assert (
        body["context"]["dataset_id"] == DS and body["date_to"] == e["end_date"] and body["series_total"] >= 1
    )
    assert body["frames"][-1]["date"] == e["end_date"]
    assert all(v["observation_ids"] for f in body["frames"] for v in f["values"])
    assert any(x["episode_key"] == e["episode_key"] for f in body["frames"] for x in f["episodes"])
    users.login(client, ["admin"])  # no signals.read
    assert client.get(f"{BASE}/replay", params=params).status_code == 403


def test_market_watch_counts_are_the_runs_open_leads_per_row(engine, current_snapshot) -> None:  # type: ignore[no-untyped-def]
    """Decision 66: surveillance's market-watch cells are the latest run's ongoing episodes and open signals of the
    row's product and price type (a range pair counts both bounds); data-quality signals and dismissed ones are left
    out; a weekly, regional or run-less row gets no cell (not a zero)."""
    from dataclasses import dataclass as dc

    from xray.modules.surveillance import market
    from xray.modules.surveillance.runner import run_datasets

    @dc(frozen=True)
    class Row:
        row_id: str
        dataset_id: str
        product_key: str
        price_type: str
        freq: str = "day"
        geography: str | None = "national"

    service.clear_cache()
    assert run_datasets(engine, [DS])["runs"][0]["status"] == "succeeded"
    with engine.begin() as conn:
        run_id = store.latest_run_id(conn, DS, current_snapshot)
        signals = conn.execute(
            select(
                ana.signals.c.product_key,
                ana.signals.c.metrics["price_type"].astext,
                ana.signals.c.signal_key,
            )
            .where(ana.signals.c.run_id == run_id, ana.signals.c.kind != "insufficient_data")
            .order_by(ana.signals.c.priority_rank)
        ).all()
        product, price_type = signals[0][0], signals[0][1]
        e = ana.price_episodes.c
        # test data: the fixture's episodes have all closed; one of this series' kind is made ongoing
        picked = conn.execute(
            select(e.id)
            .where(e.run_id == run_id, e.product_key == product, e.price_type == price_type)
            .limit(1)
        ).scalar_one()
        conn.execute(update(ana.price_episodes).where(e.id == picked).values(status="ongoing"))
        ongoing = conn.execute(
            select(e.product_key, e.price_type, e.episode_key).where(
                e.run_id == run_id, e.status == "ongoing"
            )
        ).all()
    rows = [
        Row("one", DS, product, price_type),
        Row("pair", DS, product, "range"),
        Row("weekly", DS, product, price_type, freq="week"),
        Row("regional", DS, product, price_type, geography="region"),
        Row("no-run", "no_such_dataset", product, price_type),
    ]
    with engine.connect() as conn:
        cells, without_run = market.counts_for_rows(conn, current_snapshot, rows)
    assert set(cells) == {"one", "pair"} and without_run == ["no_such_dataset"]
    episodes, opened = cells["one"]
    mine = sorted(k for p, t, k in ongoing if (p, t) == (product, price_type))
    assert episodes.count == len(mine) and {k.removeprefix("episode:") for k in episodes.event_keys} <= set(
        mine
    )
    expected = [k for p, t, k in signals if (p, t) == (product, price_type)]
    assert opened.count == len(expected) and len(opened.event_keys) == min(10, len(expected))
    both = [k for p, t, k in signals if p == product and t in ("range_min", "range_max")]
    assert cells["pair"][1].count == len(both)
    # a dismissed signal is no longer an open lead
    with engine.begin() as conn:
        conn.execute(
            insert(ana.signal_states)
            .values(signal_key=expected[0], status="dismissed", reason="test", updated_by=None)
            .on_conflict_do_update(
                index_elements=[ana.signal_states.c.signal_key], set_={"status": "dismissed"}
            )
        )
    with engine.connect() as conn:
        cells, _ = market.counts_for_rows(conn, current_snapshot, rows)
    assert cells["one"][1].count == len(expected) - 1


def test_market_watch_shows_the_counts_through_datas_registry(engine, current_snapshot, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """The provider as data's registry calls it: its cells reach data's own rows, and only its two fields."""
    from xray.modules.observations import market_watch as mw
    from xray.modules.surveillance import market
    from xray.modules.surveillance.runner import run_datasets
    from xray.warehouse.access import context_for

    service.clear_cache()
    assert run_datasets(engine, [DS])["runs"][0]["status"] == "succeeded"
    provider = mw.Provider(
        "surveillance.counts", "surveillance", "xray.modules.surveillance.market:market_watch_counts",
        fields=("episodes", "signals"),
    )  # fmt: skip
    monkeypatch.setattr(mw, "PROVIDERS", (provider,))
    ctx = context_for(None, current_snapshot)
    out = mw.market_watch(
        ctx.duck(), current_snapshot, mw.MarketWatchRequest(dataset_id=DS, origin="synthetic")
    )
    rows = [r for g in out.groups for r in g.rows]
    assert rows and [(p.provider_id, p.status) for p in out.providers] == [("surveillance.counts", "ok")]
    with engine.connect() as conn:
        expected, _ = market.counts_for_rows(conn, current_snapshot, rows)
    assert expected and out.providers[0].cells_filled == 2 * len(expected)
    for r in rows:
        assert (r.episodes, r.signals) == expected.get(r.row_id, (None, None))


def _fresh_run(engine) -> None:  # type: ignore[no-untyped-def]
    from xray.modules.surveillance.runner import run_datasets

    service.clear_cache()
    assert run_datasets(engine, [DS])["runs"][0]["status"] == "succeeded"


def test_summary_states_its_scope_and_counts_with_units(client, users, engine, current_snapshot) -> None:  # type: ignore[no-untyped-def]
    """Directive 12 §5.1: every count says its scope and whether it counts events or rows; data limits are counted
    apart from rule signals, so the old unfiltered total is never read as leads."""
    _fresh_run(engine)
    users.login(client, ["analyst"])
    out = client.get(f"{BASE}/summary", params={"dataset_id": DS})
    assert out.status_code == 200, out.text
    body = out.json()
    assert (body["scope"], body["scope_label"]) == ("all", "Barcha birja shartnomalari") and body[
        "scope_basis"
    ]
    assert (
        body["run_id"]
        and body["as_of"] == DAYS[-1].isoformat()
        and body["series"] == 8
        and body["products"] == 1
    )
    counts = {c["key"]: c for c in body["counts"]}
    assert {k: c["unit"] for k, c in counts.items()} == {
        "events_open": "event",
        "signals_open": "row",
        "events_ongoing": "event",
        "episodes_ongoing": "row",
        "data_limits": "row",
    }
    signals = client.get(f"{BASE}/signals", params={"dataset_id": DS, "limit": 500}).json()["items"]
    rule = [s for s in signals if s["kind"] != "insufficient_data"]
    assert counts["signals_open"]["value"] + counts["data_limits"]["value"] <= len(signals)
    assert counts["signals_open"]["value"] <= len(rule)
    ongoing = client.get(f"{BASE}/price-episodes", params={"dataset_id": DS, "status": "ongoing"}).json()[
        "total"
    ]
    assert counts["episodes_ongoing"]["value"] == ongoing
    # sugar is in registry B: the social basket holds the same rows, under its own label and basis
    basket = client.get(f"{BASE}/summary", params={"dataset_id": DS, "scope": "social_basket"}).json()
    assert (basket["scope_label"], basket["series"]) == ("Ijtimoiy savat", 8) and "VMQ-716" in basket[
        "scope_basis"
    ]
    assert [c["value"] for c in basket["counts"]] == [c["value"] for c in body["counts"]]
    # a product family narrows it; a product without series counts nothing (never the dataset's total)
    sugar = client.get(f"{BASE}/summary", params={"dataset_id": DS, "product_id": "sugar"}).json()
    assert sugar["products"] == 1 and sugar["product_id"] == "sugar"
    cement = client.get(f"{BASE}/summary", params={"dataset_id": DS, "product_id": "cement"}).json()
    assert (cement["products"], cement["series"], cement["as_of"]) == (0, 0, None)
    assert all(c["value"] == 0 for c in cement["counts"])
    assert client.get(f"{BASE}/summary", params={"dataset_id": DS, "scope": "everything"}).status_code == 422
    users.login(client, ["admin"])  # no signals.read
    assert client.get(f"{BASE}/summary", params={"dataset_id": DS}).status_code == 403


def test_events_keep_min_and_max_of_one_contract_and_every_signal(
    client, users, engine, current_snapshot
) -> None:  # type: ignore[no-untyped-def]
    """Directive 12 §5.1: one contract's min and max episodes over one window are one event, and every rule signal of
    the run is kept in exactly one event, with its rule id and version."""
    _fresh_run(engine)
    users.login(client, ["analyst"])
    page = client.get(f"{BASE}/events", params={"dataset_id": DS, "limit": 200})
    assert page.status_code == 200, page.text
    items = page.json()["items"]
    assert page.json()["total"] == len(items) > 0
    signals = client.get(f"{BASE}/signals", params={"dataset_id": DS, "limit": 500}).json()["items"]
    rule_keys = sorted(s["signal_key"] for s in signals if s["kind"] != "insufficient_data")
    kept = sorted(s["signal_key"] for e in items for s in e["signals"] if s["kind"] != "insufficient_data")
    assert kept == rule_keys  # each exactly once
    assert all(s["rule_id"] and s["rule_version"] and s["kind_label"] for e in items for s in e["signals"])
    episodes = client.get(f"{BASE}/price-episodes", params={"dataset_id": DS, "limit": 500}).json()["items"]
    assert sorted(m["episode_key"] for e in items for m in e["members"]) == sorted(
        x["episode_key"] for x in episodes
    )
    paired = [e for e in items if {m["price_type"] for m in e["members"]} == {"range_min", "range_max"}]
    assert paired, "the fixture's persistent rise moves both bounds"
    for e in paired:
        assert (
            len({m["series_key"].replace("range_min", "*").replace("range_max", "*") for m in e["members"]})
            == 1
        )
        rule = [s for s in e["signals"] if s["kind"] != "insufficient_data"]
        assert e["start_date"] == min(x["start_date"] for x in e["members"] + rule)
        assert (
            e["unit_label"] == "so‘m/t"
            and e["product_label"]
            and e["entity_label"].startswith("Sinov korxona")
        )
        assert e["source_pages"] == [] and e["contract_ids"] == []  # the fixture stores no page URL
    tiers = ["high", "medium", "low", "info", "none"]
    assert [tiers.index(e["priority_tier"]) for e in items] == sorted(
        tiers.index(e["priority_tier"]) for e in items
    )
    open_page = client.get(f"{BASE}/events", params={"dataset_id": DS, "status": "open"}).json()
    assert all(e["open"] for e in open_page["items"])
    ongoing = client.get(f"{BASE}/events", params={"dataset_id": DS, "status": "ongoing"}).json()
    assert all(e["status"] == "ongoing" for e in ongoing["items"])
    none = client.get(f"{BASE}/events", params={"dataset_id": DS, "product_id": "cement"}).json()
    assert (none["items"], none["total"]) == ([], 0)


def test_signals_and_episodes_take_a_scope(client, users, engine, current_snapshot) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    for path in ("signals", "price-episodes"):
        everything = client.get(f"{BASE}/{path}", params={"dataset_id": DS, "limit": 1}).json()["total"]
        basket = client.get(f"{BASE}/{path}", params={"dataset_id": DS, "limit": 1, "scope": "social_basket"})
        assert basket.status_code == 200 and basket.json()["total"] == everything  # sugar is registry B


def test_movers_rank_one_comparable_window(client, users, engine, current_snapshot) -> None:  # type: ignore[no-untyped-def]
    """Directive 12 §5.2: every ranked change spans the dataset's last two observed days, stated once; series observed
    on one of them only are counted as left out; each row names the seller, contract, price type and unit."""
    users.login(client, ["analyst"])
    out = client.get(f"{BASE}/movers", params={"dataset_id": DS, "limit": 3})
    assert out.status_code == 200, out.text
    body = out.json()
    window = body["window"]
    assert (window["from_date"], window["to_date"]) == (DAYS[-2].isoformat(), DAYS[-1].isoformat())
    assert window["basis"] and body["scope_label"] == "Barcha birja shartnomalari"
    assert body["ranked"] + body["left_out"] + body["guarded"] == 8
    rows = body["rises"] + body["falls"]
    assert len(body["rises"]) <= 3 and len(body["falls"]) <= 3
    for r in rows:
        assert (r["from_date"], r["to_date"]) == (window["from_date"], window["to_date"])
        assert r["entity_label"] and r["unit_label"] == "so‘m/t" and r["price_type_label"]
        assert r["pct"] == pytest.approx(100 * (float(r["to_price"]) / float(r["from_price"]) - 1), abs=1e-3)
    assert [r["pct"] for r in body["rises"]] == sorted((r["pct"] for r in body["rises"]), reverse=True)
    empty = client.get(f"{BASE}/movers", params={"dataset_id": DS, "product_id": "cement"}).json()
    assert (empty["rises"], empty["falls"], empty["ranked"]) == ([], [], 0)
    assert empty["window"]["basis"] and empty["window"]["from_date"] is None  # stated, never computed
