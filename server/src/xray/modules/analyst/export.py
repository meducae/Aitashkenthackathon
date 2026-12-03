"""Export of one analysis run: the validated blocks, every result table it produced or cited, their sources,
methods, quality notes and data classes (docs/directives/03, evidence_and_traceability). A reviewer can recompute every
number from the result rows and the source references without the model's text.

Formats: json (everything, machine-readable), csv (one section per result table), html (a standalone, escaped,
printable report; no scripts)."""

from __future__ import annotations

import csv
import html
import io
import json
from typing import Any

from fastapi import Response
from sqlalchemy import Connection, select

from xray.core.schemas import DATA_CLASS_LABELS_UZ
from xray.db.schema import ai
from xray.modules.analyst import results, store


def _bundle(conn: Connection, owner_id: str, run_id: str) -> dict[str, Any]:
    run = store.get_run(conn, owner_id, run_id)
    turn = conn.execute(
        select(ai.analyst_turns).where(
            ai.analyst_turns.c.id == store._uuid(run.turn_id),
            ai.analyst_turns.c.owner_id == store._uuid(owner_id),
        )
    ).first()
    question = conn.execute(
        select(ai.analyst_turns.c.text).where(
            ai.analyst_turns.c.session_id == store._uuid(run.session_id),
            ai.analyst_turns.c.seq == (turn.seq - 1 if turn else -1),
            ai.analyst_turns.c.owner_id == store._uuid(owner_id),
        )
    ).scalar_one_or_none()
    blocks = list(turn.blocks or []) if turn else []
    produced = results.load_run_results(conn, owner_id, [run_id])
    cited_ids = {rid for block in blocks for rid in _ids(block)}
    known = {r.result_id for r in produced}
    cited = results.load_results(conn, owner_id, [i for i in cited_ids if i not in known])
    session_runs = set(store.session_run_ids(conn, owner_id, run.session_id))
    extra = [r for r in cited.values() if r.run_id in session_runs]
    calls = store.tool_calls_of_run(conn, owner_id, run_id)
    return {
        "run": run.model_dump(mode="json"),
        "question": question,
        "number_check": NUMBER_CHECK_NOTE,
        "blocks": blocks,
        "results": [_result_json(r) for r in [*produced, *extra]],
        "tool_calls": [
            {
                "seq": c.seq,
                "tool": c.tool,
                "status": c.status,
                "args": c.args,
                "started_at": c.started_at.isoformat() if c.started_at else None,
                "finished_at": c.finished_at.isoformat() if c.finished_at else None,
                "error": c.error,
            }
            for c in calls
        ],
    }


def _ids(block: dict[str, Any]) -> list[str]:
    ids = [ref.get("result_id") for ref in block.get("refs") or []]
    if block.get("type") == "key_metric":
        ids += [(block.get("ref") or {}).get("result_id"), (block.get("comparison") or {}).get("result_id")]
    if block.get("type") == "chart":
        ids.append((block.get("chart") or {}).get("query_result_id"))
    if block.get("type") == "data_table":
        ids.append(block.get("result_id"))
    for factor in block.get("factors") or []:
        ids += [ref.get("result_id") for ref in factor.get("refs") or []]
    return [str(i) for i in ids if i]


def _result_json(r: results.Stored) -> dict[str, Any]:
    out = r.to_api().model_dump(mode="json")
    out.update(
        {
            "kind": r.kind,
            "title": r.title,
            "table": r.table,
            "data_class_label": DATA_CLASS_LABELS_UZ.get(r.provenance, r.provenance)
            + (f" · {results.DEMO_LABEL_UZ}" if r.demo else ""),
            "eligibility": r.eligibility.model_dump(mode="json"),
            "truncated": r.truncated,
        }
    )
    return out


# What the server's number check establishes (validation.py, numbers.py), stated wherever answers leave the product.
NUMBER_CHECK_NOTE = (
    "Raqamlar tekshiruvi: javob bloklaridagi har bir raqam keltirilgan natijalarda, yozilgan aniqlikda borligi "
    "tekshirilgan. Bu moslik tekshiruvi, tasdiq emas: raqam qaysi sotuvchi yoki davrga tegishli ekanini natijalardan "
    "tekshiring."
)


def export_run(conn: Connection, owner_id: str, run_id: str, fmt: str) -> Response:
    bundle = _bundle(conn, owner_id, run_id)
    name = f"ai-tahlil-{run_id[:8]}"
    if fmt == "csv":
        return Response(
            content=_csv(bundle),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
        )
    if fmt == "html":
        return Response(
            content=_html(bundle),
            media_type="text/html; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{name}.html"',
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
            },
        )
    return Response(
        content=json.dumps(bundle, ensure_ascii=False, indent=2, default=str),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{name}.json"'},
    )


def _csv(bundle: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["# AI tahlilchi eksporti", bundle["run"]["id"], bundle["run"]["model"], bundle["run"]["mode"]]
    )
    writer.writerow(["# " + NUMBER_CHECK_NOTE])
    writer.writerow(["# Savol", bundle.get("question") or ""])
    for r in bundle["results"]:
        writer.writerow([])
        writer.writerow(["# Natija", r["result_id"], r["title"], r["data_class_label"], r["dataset_label"]])
        writer.writerow(
            ["# Usul", (r.get("method") or {}).get("method_id"), (r.get("method") or {}).get("version")]
        )
        for ref in r.get("source_refs") or []:
            writer.writerow(
                [
                    "# Manba",
                    ref.get("dataset_id"),
                    ref.get("table"),
                    ref.get("observation_count"),
                    ref.get("period_start"),
                    ref.get("period_end"),
                ]
            )
        if r["columns"]:
            writer.writerow([c["name"] for c in r["columns"]])
            writer.writerows([[_cell(v) for v in row] for row in r["rows"]])
        for name, fact in (r.get("facts") or {}).items():
            writer.writerow(["# Ko‘rsatkich", name, fact.get("value"), fact.get("unit") or ""])
    return "﻿" + buf.getvalue()


def _cell(value: Any) -> Any:
    # Spreadsheet formula injection: a cell that starts like a formula is written as text.
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@") and not _is_number(value):
        return "'" + value
    return value


def _is_number(value: str) -> bool:
    try:
        float(value)
    except ValueError:
        return False
    return True


def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _html(bundle: dict[str, Any]) -> str:
    run = bundle["run"]
    parts = [
        "<!doctype html><html lang='uz'><head><meta charset='utf-8'><title>AI tahlil eksporti</title>",
        "<style>body{font-family:system-ui,sans-serif;margin:24px;color:#1a1f2b}table{border-collapse:collapse;margin:8px 0 16px}"
        "td,th{border:1px solid #d5dae3;padding:4px 8px;font-size:12px;text-align:left}h2{margin-top:28px}"
        ".badge{display:inline-block;border:1px solid #98a2b3;border-radius:6px;padding:1px 6px;font-size:12px}"
        ".muted{color:#5b6474;font-size:12px}</style></head><body>",
        "<h1>AI tahlil eksporti</h1>",
        f"<p class='muted'>Hisob {_e(run['id'])} · {_e(run['mode'])} · {_e(run['model'])} · holat {_e(run['status'])}</p>",
        f"<p><strong>Savol:</strong> {_e(bundle.get('question'))}</p>",
        "<h2>Javob bloklari</h2>",
    ]
    for block in bundle["blocks"]:
        kind = block.get("type")
        text = block.get("text") or block.get("title") or block.get("label") or ""
        if kind == "key_metric":
            text = f"{block.get('label')}: {block.get('value')} {block.get('unit') or ''}"
        if kind == "chart":
            text = f"Grafik: {block['chart'].get('title')} (natija {block['chart'].get('query_result_id')})"
        if kind == "economic_context":
            text = "; ".join(
                f"{f.get('factor')}: {f.get('status')} — {f.get('text')}" for f in block.get("factors") or []
            )
        if kind == "follow_up":
            text = "; ".join(a.get("question", "") for a in block.get("actions") or [])
        parts.append(f"<p><span class='badge'>{_e(kind)}</span> {_e(text)}</p>")
    parts.append("<h2>Natijalar va manbalar</h2>")
    for r in bundle["results"]:
        parts.append(
            f"<h3>{_e(r['title'])}</h3><p class='muted'>{_e(r['result_id'])} · <span class='badge'>{_e(r['data_class_label'])}</span>"
            f" · {_e(r['dataset_label'])} · usul {_e((r.get('method') or {}).get('method_id'))} v{_e((r.get('method') or {}).get('version'))}</p>"
        )
        if r["columns"]:
            parts.append(
                "<table><tr>" + "".join(f"<th>{_e(c['label_uz'])}</th>" for c in r["columns"]) + "</tr>"
            )
            for row in r["rows"][:500]:
                parts.append("<tr>" + "".join(f"<td>{_e(v)}</td>" for v in row) + "</tr>")
            parts.append("</table>")
        for ref in r.get("source_refs") or []:
            parts.append(
                f"<p class='muted'>Manba: {_e(ref.get('dataset_id'))} · {_e(ref.get('table'))} · "
                f"{_e(ref.get('observation_count'))} kuzatuv · {_e(ref.get('period_start'))} – {_e(ref.get('period_end'))}</p>"
            )
        for note in (r.get("quality") or {}).get("limitations") or []:
            parts.append(f"<p class='muted'>Cheklov: {_e(note)}</p>")
    parts.append(
        f"<p class='muted'>{_e(NUMBER_CHECK_NOTE)}</p>"
        "<p class='muted'>Statistik signallar tahlilchi uchun yo‘nalish bo‘lib, qoidabuzarlik isboti emas. "
        "Bu mahsulot UZEX yoki davlat xizmati emas.</p></body></html>"
    )
    return "".join(parts)
