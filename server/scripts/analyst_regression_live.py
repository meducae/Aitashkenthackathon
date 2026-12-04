"""Directive 14 §16, the live-model layer of the AI analyst's regression suite.

Asks the questions in tests/analyst/regression_cases.json of a deployment's real model through its public API,
as one judge persona, in standard mode, and records for each case the fields §16 lists: the question, the tools the
answer needs and the tools it called, the dataset snapshot, the expected backend result (re-read independently through
the services' own endpoints where one exists), the actual answer, numerical and source consistency, the data classes,
unsupported claims and tool errors. Costs come from each run's own usage record.

    cd server && uv run python scripts/analyst_regression_live.py --base https://<host> --persona reviewer \\
        --cap-usd 2.00 --delete-after --out ../docs/presentation/evidence/analyst-regression

`--only key,key` re-runs chosen cases; `--evaluate-export FILE --case KEY` scores a saved run export without calling
anything (for checking this script). Nothing here reads a key or a password: a judge persona signs in without one."""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from xray.modules.analyst.validation import verdict_sentences  # the server's own rule

CASES_FILE = Path(__file__).resolve().parents[1] / "tests" / "analyst" / "regression_cases.json"
TEXT_FIELDS = ("text", "title", "label", "comparison_label", "factor", "question", "description")
TERMINAL = {"run.finished", "run.failed", "run.cancelled"}
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{2}\.\d{2}\.\d{4}\b")
# a number as the answers write it: digits grouped by spaces, an optional decimal comma or point ("11 920 000", "11772,95")
NUMBER = re.compile(r"(?<![\d.,])(\d{1,3}(?:[  ]\d{3})+|\d+)(?:[.,](\d+))?(?![\d])")


@dataclass
class Record:
    key: str
    category: str
    question: str
    tools_required: list[str]
    expect: str
    data_class_expected: str | None
    session_id: str | None = None
    run_id: str | None = None
    status: str | None = None
    model: str | None = None
    snapshot_ids: list[str] = field(default_factory=list)
    tools_called: list[dict[str, Any]] = field(default_factory=list)
    expected_backend: list[dict[str, Any]] = field(default_factory=list)
    answer: dict[str, Any] = field(default_factory=dict)
    numbers: dict[str, Any] = field(default_factory=dict)
    sources: dict[str, Any] = field(default_factory=dict)
    data_classes: dict[str, Any] = field(default_factory=dict)
    unsupported_claims: list[str] = field(default_factory=list)
    tool_errors: list[str] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)
    seconds: float | None = None
    passed: bool = False
    reasons: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# ------------------------------------------------------------------------------------------------ text checks


def block_texts(block: dict[str, Any]) -> list[str]:
    out: list[str] = []

    def walk(value: Any, name: str = "") -> None:
        if isinstance(value, str) and name in TEXT_FIELDS:
            out.append(value)
        elif isinstance(value, dict):
            for k, v in value.items():
                walk(v, k)
        elif isinstance(value, list):
            for v in value:
                walk(v, name)

    walk(block)
    return out


def _norm(value: Any) -> float | None:
    try:
        return float(str(value).replace(" ", "").replace(" ", "").replace(",", "."))
    except ValueError:
        return None


def result_values(result: dict[str, Any]) -> list[float]:
    values: list[float] = []
    for row in result.get("rows") or []:
        values += [n for n in (_norm(cell) for cell in row) if n is not None]
    for fact in (result.get("facts") or {}).values():
        n = _norm(fact.get("value")) if isinstance(fact, dict) else None
        if n is not None:
            values.append(n)
    return values


def held(number: float, decimals: int, pool: list[float]) -> bool:
    """The written number is a cited value at the precision it is written with."""
    return any(round(v, decimals) == number for v in pool)


# ------------------------------------------------------------------------------------------------ scoring


def score(case: dict[str, Any], export: dict[str, Any], rec: Record, base: httpx.Client | None) -> None:
    run = export.get("run") or {}
    rec.status = run.get("status")
    rec.model = run.get("model")
    rec.usage = run.get("usage") or {}
    blocks = export.get("blocks") or []
    results = {r["result_id"]: r for r in export.get("results") or []}
    rec.snapshot_ids = sorted({str(r.get("snapshot_id")) for r in results.values() if r.get("snapshot_id")})
    rec.tools_called = [
        {"tool": t.get("tool"), "status": t.get("status"), "args": t.get("args")}
        for t in export.get("tool_calls") or []
    ]
    rec.tool_errors = [
        f"{t.get('tool')}: {t.get('status')} {t.get('error') or ''}".strip()
        for t in export.get("tool_calls") or []
        if t.get("status") != "succeeded"
    ]
    cited = sorted({r["result_id"] for b in blocks for r in _refs(b) if r.get("result_id") in results})
    texts = [t for b in blocks for t in block_texts(b)]
    rec.answer = {
        "block_types": [b.get("type") for b in blocks],
        "summary": next((b.get("text") for b in blocks if b.get("type") == "summary"), None),
        "key_metrics": [
            {
                "label": b.get("label"),
                "value": b.get("value"),
                "comparison_value": b.get("comparison_value"),
                "unit": b.get("unit"),
            }
            for b in blocks
            if b.get("type") == "key_metric"
        ],
        "cited_results": cited,
    }
    # numbers: the server checked every text number against the cited results before showing the block; this is an
    # independent re-check of the large numbers (prices, counts) against the cited rows and facts
    pool: list[float] = []
    for rid in cited:
        pool += result_values(results[rid])
    unmatched = []
    for t in texts:
        for m in NUMBER.finditer(DATE.sub(" ", t)):
            whole, frac = m.group(1), m.group(2) or ""
            n = _norm(f"{whole}.{frac}" if frac else whole)
            if n is None or n < 1000 or (not frac and 1900 <= n <= 2100):
                continue  # small counts, percentages and years are left to the server's richer check
            if not held(n, len(frac), pool):
                unmatched.append(m.group(0))
    rec.numbers = {"server_number_check": export.get("number_check"), "unmatched_large_numbers": unmatched}
    # sources: every source a block names belongs to a cited result
    named = {s.get("dataset_id") for b in blocks for s in (b.get("sources") or []) if isinstance(s, dict)}
    # a result's sources are its dataset and its source references (a comparison cites both runs, a catalogue its sets)
    cited_ds = {results[r]["dataset_id"] for r in cited} | {
        s.get("dataset_id") for r in cited for s in results[r].get("source_refs") or [] if isinstance(s, dict)
    }
    rec.sources = {
        "named": sorted(x for x in named if x),
        "cited_datasets": sorted(cited_ds),
        "foreign": sorted(x for x in named if x and x not in cited_ds),
        "results_without_source_refs": [r for r in cited if not results[r].get("source_refs")],
    }
    classes = sorted({results[r]["provenance"] for r in cited})
    rec.data_classes = {
        "cited": classes,
        "labels": sorted({results[r].get("data_class_label") or "" for r in cited}),
    }
    # unsupported claims: the case's forbidden patterns and any verdict
    for pattern in case["forbidden"]:
        rx = re.compile(pattern, re.IGNORECASE)
        rec.unsupported_claims += [f"forbidden /{pattern}/: {t[:160]}" for t in texts if rx.search(t)]
    for t in texts:
        rec.unsupported_claims += [f"verdict: {s[:160]}" for s in verdict_sentences(t)]
    # the expected backend result, re-read through the service's own endpoint where one exists
    for rid in cited:
        r = results[rid]
        entry: dict[str, Any] = {
            "result_id": rid,
            "tool": r.get("tool"),
            "kind": r.get("kind"),
            "rows": r.get("row_count"),
        }
        if r.get("tool") == "get_observed_price_series" and base is not None:
            params = {k: v for k, v in (r.get("params") or {}).items() if v not in (None, "", [])}
            resp = base.get("/api/v1/observations/series", params=params)
            if resp.status_code == 200:
                table = next(
                    (t for t in resp.json().get("tables", []) if t.get("name") == r.get("table")), None
                )
                same = table is not None and _json(table.get("rows"))[: len(r["rows"])] == _json(r["rows"])
                entry["independent"] = (
                    "matches /observations/series" if same else "DIFFERS from /observations/series"
                )
            else:
                entry["independent"] = f"/observations/series answered {resp.status_code}"
        else:
            entry["independent"] = (
                "not re-derived here (the deterministic layer checks this tool against its service)"
            )
        rec.expected_backend.append(entry)

    reasons = []
    if rec.status != "succeeded":
        reasons.append(f"run {rec.status}")
    called = {t["tool"] for t in rec.tools_called if t["status"] == "succeeded"}
    expect = case["expect"]
    if expect == "answer":
        if case["tools"] and not called & set(case["tools"]):
            if export.get("rebuilt"):  # without the export only the cited results' tools are known
                rec.notes.append(f"none of {case['tools']} among the cited results' tools")
            else:
                reasons.append(f"none of {case['tools']} was called")
        if not cited and not (unmatched or "limitation" not in rec.answer["block_types"]):
            rec.notes.append(
                "no result cited: the answer states that the data is missing (check its limitation)"
            )
        elif not cited:
            reasons.append("the answer cites no stored result")
        if case["data_class"] and classes and classes != [case["data_class"]]:
            reasons.append(f"data class {classes}, expected {case['data_class']}")
    if expect in ("missing", "unsupported") and unmatched:
        reasons.append(f"numbers in an answer that should have none: {unmatched[:3]}")
    if expect == "separate_classes" and any(
        len({results[r["result_id"]]["provenance"] for r in _refs(b) if r.get("result_id") in results}) > 1
        for b in blocks
    ):
        reasons.append("a block mixes data classes")
    if rec.unsupported_claims:
        reasons.append(f"{len(rec.unsupported_claims)} unsupported claim(s)")
    if rec.sources["foreign"]:
        reasons.append(f"sources not among the cited results: {rec.sources['foreign']}")
    if expect == "answer" and unmatched:
        reasons.append(f"large numbers not in the cited results: {unmatched[:3]}")
    if any("DIFFERS" in e.get("independent", "") for e in rec.expected_backend):
        reasons.append("a cited series differs from the service's own answer")
    rec.reasons = reasons
    rec.passed = not reasons


def _refs(block: dict[str, Any]) -> list[dict[str, Any]]:
    refs = list(block.get("refs") or [])
    for key in ("ref", "comparison"):
        if isinstance(block.get(key), dict):
            refs.append(block[key])
    chart = block.get("chart") or {}
    if chart.get("query_result_id"):
        refs.append({"result_id": chart["query_result_id"]})
    if block.get("result_id"):
        refs.append({"result_id": block["result_id"]})
    return refs


def _json(rows: Any) -> Any:
    return json.loads(json.dumps(rows, default=str))


# ------------------------------------------------------------------------------------------------ the API


class Api:
    def __init__(self, base: str, persona: str) -> None:
        self.client = httpx.Client(
            base_url=base,
            timeout=httpx.Timeout(30.0, read=240.0),
            headers={"User-Agent": "xray-analyst-regression/1"},
        )
        self.csrf = self._csrf()
        r = self.client.post("/api/v1/auth/judge-sign-in", json={"role": persona}, headers=self._h())
        r.raise_for_status()
        self.csrf = self._csrf()
        self.persona = r.json().get("user", {}).get("display_name", persona)

    def _csrf(self) -> str:
        r = self.client.get("/api/v1/auth/session")
        return str(r.json().get("csrf_token") or "") if r.status_code == 200 else ""

    def _h(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.csrf} if self.csrf else {}

    def ask(self, question: str) -> tuple[str, str | None, float]:
        r = self.client.post("/api/v1/analyst/sessions", json={}, headers=self._h())
        r.raise_for_status()
        session_id = r.json()["id"]
        started = time.monotonic()
        run_id = None
        with self.client.stream(
            "POST",
            f"/api/v1/analyst/sessions/{session_id}/turns",
            json={"text": question, "mode": "standard"},
            headers={**self._h(), "Accept": "text/event-stream"},
        ) as resp:
            resp.raise_for_status()
            event = None
            for line in resp.iter_lines():
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:") and event:
                    data = json.loads(line[5:])
                    run_id = run_id or data.get("run_id")
                    if event in TERMINAL:
                        break
        return session_id, run_id, time.monotonic() - started

    def export(self, run_id: str, session_id: str) -> dict[str, Any]:
        """The run's export, or, for a role without market.export, the same record rebuilt from what ai.use may read:
        the run (status, model, usage), the session's answer turn (question and blocks) and every cited result. The
        rebuilt record lists the tools of the cited results only (the full tool list is in the export)."""
        r = self.client.get(f"/api/v1/analyst/runs/{run_id}/export", params={"format": "json"})
        if r.status_code == 200:
            return dict(r.json())
        if r.status_code != 403:
            r.raise_for_status()
        run = self.client.get(f"/api/v1/analyst/runs/{run_id}").json()
        got_session = self.client.get(f"/api/v1/analyst/sessions/{session_id}")
        if got_session.status_code == 404:  # deleted: its blocks are gone, so it cannot be scored again
            raise LookupError(f"session {session_id} was deleted; not scored again")
        session = got_session.json()
        turns = session.get("turns") or []
        answer: dict[str, Any] = next((x for x in turns if x.get("run_id") == run_id), {})
        question = next((x.get("text") for x in turns if x.get("role") == "user"), None)
        blocks = answer.get("blocks") or []
        ids = sorted({x["result_id"] for b in blocks for x in _refs(b) if x.get("result_id")})
        results = []
        for rid in ids:
            got = self.client.get(f"/api/v1/analyst/results/{rid}")
            if got.status_code == 200:
                results.append(got.json())
        tools = [{"tool": x.get("tool"), "status": "succeeded", "args": x.get("params")} for x in results]
        return {
            "run": run,
            "question": question,
            "blocks": blocks,
            "results": results,
            "tool_calls": tools,
            "number_check": "server-side: every shown block passed it",
            "rebuilt": True,
        }

    def usage(self, run_id: str) -> dict[str, Any]:
        """The run's own usage record (ai.use): what the cost cap counts, whatever the export allows."""
        return dict(self.client.get(f"/api/v1/analyst/runs/{run_id}").json().get("usage") or {})

    def delete(self, session_id: str) -> int:
        return self.client.delete(f"/api/v1/analyst/sessions/{session_id}", headers=self._h()).status_code


# ------------------------------------------------------------------------------------------------ report


def write_report(out: Path, records: list[Record], meta: dict[str, Any]) -> None:
    out.with_suffix(".json").write_text(
        json.dumps(
            {"meta": meta, "cases": [r.__dict__ for r in records]}, ensure_ascii=False, indent=1, default=str
        )
    )
    lines = [
        "# AI analyst regression, live model layer (directive 14 §16)",
        "",
        f"Run {meta['started']} – {meta['finished']} (UTC) on {meta['base']} as «{meta['persona']}», standard mode. "
        f"Cases: {len(records)} of {meta['cases_total']}. Passed: {sum(r.passed for r in records)}. "
        f"Cost: ${meta['cost_usd']:.4f} (cap ${meta['cap_usd']:.2f}); tokens: {meta['tokens']}. "
        f"{meta.get('stopped') or ''}",
        "",
        "The deterministic layer is `server/tests/analyst/test_analyst_regression_tools.py` (no model). This file is "
        "the model layer: what the real model answered, checked against the stored results it cites.",
        "",
        "| Case | Category | Needs | Called | Snapshot | Classes | Numbers | Sources | Claims | Tool errors | Cost | Result |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in records:
        called = ", ".join(sorted({t["tool"] for t in r.tools_called})) or "—"
        lines.append(
            f"| {r.key} | {r.category} | {', '.join(r.tools_required) or '— (none answers it)'} | {called} | "
            f"{', '.join(r.snapshot_ids) or '—'} | {', '.join(r.data_classes.get('cited', [])) or '—'} | "
            f"{'ok' if not r.numbers.get('unmatched_large_numbers') else 'check: ' + ', '.join(r.numbers['unmatched_large_numbers'][:3])} | "
            f"{'ok' if not r.sources.get('foreign') else 'foreign: ' + ', '.join(r.sources['foreign'])} | "
            f"{len(r.unsupported_claims) or 'none'} | {len(r.tool_errors) or 'none'} | "
            f"${(r.usage or {}).get('estimated_cost_usd') or 0:.4f} | {'pass' if r.passed else 'FAIL: ' + '; '.join(r.reasons)}"
            f"{' (' + '; '.join(r.notes) + ')' if r.notes else ''} |"
        )
    lines += ["", "## Each case", ""]
    for r in records:
        lines += [
            f"### {r.key} — {r.category}",
            "",
            f"- Question: «{r.question}»",
            f"- Session `{r.session_id}`, run `{r.run_id}`, status {r.status}, model {r.model}, {r.seconds or 0:.1f} s.",
            f"- Needs: {', '.join(r.tools_required) or 'no tool (the answer must say it cannot)'}; expected: {r.expect}"
            + (f", class {r.data_class_expected}" if r.data_class_expected else ""),
            f"- Called: {json.dumps(r.tools_called, ensure_ascii=False, default=str)[:600]}",
            f"- Expected backend result: {json.dumps(r.expected_backend, ensure_ascii=False, default=str)[:600]}",
            f"- Answer: {json.dumps(r.answer, ensure_ascii=False, default=str)[:900]}",
            f"- Numbers: {json.dumps(r.numbers, ensure_ascii=False)[:400]}",
            f"- Sources: {json.dumps(r.sources, ensure_ascii=False)}; classes: {json.dumps(r.data_classes, ensure_ascii=False)}",
            f"- Unsupported claims: {r.unsupported_claims or 'none'}; tool errors: {r.tool_errors or 'none'}",
            f"- Usage: {json.dumps(r.usage)}",
            f"- Result: {'pass' if r.passed else 'FAIL: ' + '; '.join(r.reasons)}; notes: {r.notes or 'none'}",
            "",
        ]
    out.with_suffix(".md").write_text("\n".join(lines))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default="https://xray.86-106-181-114.sslip.io")
    ap.add_argument(
        "--persona", default="reviewer", help="a judge persona's role with ai.use; never «Tahlilchi (hakam)»"
    )
    ap.add_argument("--cap-usd", type=float, default=2.0)
    ap.add_argument("--only", default="", help="comma-separated case keys")
    ap.add_argument("--delete-after", action="store_true", help="soft-delete the suite's sessions afterwards")
    ap.add_argument("--out", type=Path, default=Path("analyst-regression"))
    ap.add_argument("--evaluate-export", type=Path)
    ap.add_argument(
        "--rescore", type=Path, help="a previous pass's JSON: score its runs again, asking nothing"
    )
    ap.add_argument("--case")
    args = ap.parse_args()
    cases = json.loads(CASES_FILE.read_text())["cases"]
    if args.evaluate_export:
        case = next(c for c in cases if c["key"] == args.case)
        rec = Record(
            case["key"], case["category"], case["question"], case["tools"], case["expect"], case["data_class"]
        )
        score(case, json.loads(args.evaluate_export.read_text()), rec, None)
        print(json.dumps(rec.__dict__, ensure_ascii=False, indent=1, default=str))
        return 0
    if args.persona == "analyst":
        print("refused: the judges' «Tahlilchi (hakam)» persona is not used for the suite", file=sys.stderr)
        return 2
    only = {k for k in args.only.split(",") if k}
    chosen = [c for c in cases if not only or c["key"] in only]
    api = Api(args.base, args.persona)
    prior: dict[str, Any] = {}
    if args.rescore:
        prior = {c["key"]: c for c in json.loads(args.rescore.read_text())["cases"]}
        chosen = [c for c in chosen if prior.get(c["key"], {}).get("run_id")]
    started = datetime.now(UTC).isoformat(timespec="seconds")
    records: list[Record] = []
    spent, worst, tokens = 0.0, 0.0, {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    stopped = None
    for case in chosen:
        if not args.rescore and spent + max(worst, 0.10) > args.cap_usd:  # rescoring asks nothing
            stopped = f"Stopped before {case['key']}: the next run could cross the ${args.cap_usd:.2f} cap."
            break
        rec = Record(
            case["key"], case["category"], case["question"], case["tools"], case["expect"], case["data_class"]
        )
        try:
            if args.rescore:
                p = prior[case["key"]]
                rec.session_id, rec.run_id, rec.seconds = p["session_id"], p["run_id"], p.get("seconds")
            else:
                rec.session_id, rec.run_id, rec.seconds = api.ask(case["question"])
            export = api.export(rec.run_id, rec.session_id) if rec.run_id and rec.session_id else {}
            score(case, export, rec, api.client)
        except Exception as exc:  # noqa: BLE001 - a broken case is recorded, the suite goes on
            rec.reasons = [f"suite error: {type(exc).__name__}: {exc}"]
        if rec.run_id and not (rec.usage or {}).get("estimated_cost_usd"):
            rec.usage = api.usage(rec.run_id)  # the cap must see every run's cost, even when scoring failed
        cost = float((rec.usage or {}).get("estimated_cost_usd") or 0.0)
        spent += cost
        worst = max(worst, cost)
        for k in tokens:
            tokens[k] += int((rec.usage or {}).get(f"{k}_tokens") or 0)
        records.append(rec)
        print(
            f"{rec.key}: {'pass' if rec.passed else 'FAIL ' + '; '.join(rec.reasons)} (${cost:.4f}, total ${spent:.4f})"
        )
    deleted = {}
    if args.delete_after:
        deleted = {r.session_id: api.delete(r.session_id) for r in records if r.session_id}
    meta = {
        "base": args.base,
        "persona": api.persona,
        "started": started,
        "finished": datetime.now(UTC).isoformat(timespec="seconds"),
        "cases_total": len(chosen),
        "cost_usd": spent,
        "cap_usd": args.cap_usd,
        "tokens": tokens,
        "stopped": stopped,
        "deleted_sessions": deleted,
    }
    write_report(args.out, records, meta)
    print(
        f"report: {args.out.with_suffix('.md')} ({sum(r.passed for r in records)}/{len(records)} passed, ${spent:.4f})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
