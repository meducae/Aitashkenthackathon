"""The case report: one self-contained HTML file (no scripts, no external resources) generated at a snapshot.

It contains the case, its decision history, the priority assessment with its reasons, every linked signal and every
evidence item with its data class and content hash, the notes (corrections shown with what they replace), the event
log, the sources and the limitations, and the disclaimer that a statistical signal is not a legal conclusion. Every
value is HTML-escaped; tables from frozen results are shown up to ROW_CAP rows with the full count stated."""

from __future__ import annotations

import html
from collections.abc import Iterable
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, select

from xray.core.schemas import DATA_CLASS_LABELS_UZ, OBSERVED_FAMILY
from xray.db.schema import ana
from xray.db.schema.inv import case_events, evidence_items, notes
from xray.modules.investigations import priority, service
from xray.modules.investigations.evidence import DECLARED_CLASS_KINDS, DECLARED_CLASS_LABEL
from xray.modules.sources import catalog

DISCLAIMER = (
    "Statistik signal huquqiy xulosa emas. Hisobotdagi signallar va daraja tahlilchilar uchun yo‘naltiruvchi "
    "ma’lumot; ular qoidabuzarlik yoki kelishuvning isboti emas va vakolatli organning tekshiruvi o‘rnini bosmaydi."
)
NOT_OFFICIAL = "Hisobot mustaqil tahliliy vosita tomonidan tuzilgan; u UZEX yoki davlat organi hujjati emas."
SYNTHETIC_NOTE = (
    "Sintetik baholash ma’lumoti: tashkilotchi bergan namunaviy birja (ulgurji) bitimlari. Sotuvchilar kod bilan "
    "ko‘rsatilgan; narxlar chakana narx emas va bozor haqidagi xulosa uchun ishlatilmaydi."
)
SIMULATION_NOTE = "Modellashtirish natijasi: bozor ma’lumoti emas, usullarni sinash uchun."
ROW_CAP = 50
OBSERVATION_CAP = 200

STATUS_UZ = {
    "open": "Ochiq",
    "in_review": "Ko‘rib chiqilmoqda",
    "awaiting_evidence": "Dalil kutilmoqda",
    "escalated": "Yuqoriga uzatilgan",
    "closed_no_action": "Yopilgan: chora ko‘rilmadi",
    "closed_referred": "Yopilgan: vakolatli organga yuborildi",
}
PRIORITY_UZ = {"high": "Yuqori", "medium": "O‘rta", "low": "Past", None: "—"}
KIND_UZ = {
    "signal_snapshot": "Signal nusxasi",
    "observation_set": "Kuzatuvlar",
    "analysis_result": "Tahlil natijasi",
    "chart": "Grafik",
    "attachment": "Ilova fayl",
    "external_document": "Tashqi hujjat",
}
NOTE_UZ = {
    "note": "Izoh",
    "alternative_explanation": "Muqobil izoh",
    "decision_rationale": "Qaror asosi",
    "review_comment": "Nazorat izohi",
}
CSS = """
body{font:14px/1.5 system-ui,sans-serif;color:#1d2433;max-width:1080px;margin:24px auto;padding:0 16px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 8px;border-bottom:1px solid #d5dae3}
h3{font-size:15px;margin:18px 0 6px}table{border-collapse:collapse;width:100%;margin:6px 0 10px;font-size:12.5px}
th,td{border:1px solid #d5dae3;padding:4px 6px;text-align:left;vertical-align:top}th{background:#f2f4f8}
.disclaimer{border:2px solid #b42318;background:#fef3f2;padding:10px 12px;margin:12px 0}
.class{display:inline-block;border:1px solid #7a8394;border-radius:4px;padding:0 6px;font-size:12px;margin-right:4px}
.declared{display:inline-block;border:1px dashed #9a6b00;border-radius:4px;padding:0 6px;font-size:12px;color:#7a5500}
.muted{color:#5b6475}.mono{font-family:ui-monospace,monospace;font-size:12px;word-break:break-all}
.superseded{color:#7a8394;text-decoration:line-through}
"""


def _e(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, datetime):
        return html.escape(value.strftime("%Y-%m-%d %H:%M UTC"))
    return html.escape(str(value))


def _table(headers: Iterable[str], rows: Iterable[Iterable[Any]]) -> str:
    head = "".join(f"<th>{_e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{_e(v)}</td>" for v in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _class_badge(data_class: str) -> str:
    return f'<span class="class">{_e(DATA_CLASS_LABELS_UZ.get(data_class, data_class))} ({_e(data_class)})</span>'


def _declared(kind: str) -> str:
    """Review I1: an analyst-declared class is never shown as if computed."""
    if kind not in DECLARED_CLASS_KINDS:
        return ""
    return f'<span class="declared">{_e(DECLARED_CLASS_LABEL)}</span>'


SOURCE_OF_DATASET = {d.id: spec for spec in catalog.SOURCES for d in spec.datasets}
UPLOADED_SOURCE = "Yuklangan CSV/XLSX fayl: manbani yuboruvchi e’lon qilgan (fayl va qatorlari yuqorida)."


def _attribution(dataset_ids: Iterable[str | None]) -> str:
    """Decision 54: one line per distinct source of the case's data, with the catalog's attribution line and link
    (uzex.uz requires "Manba: www.uzex.uz" wherever its data is used). A dataset outside the catalog is an uploaded
    file, whose source its sender declared."""
    lines: dict[str, str] = {}
    for dataset_id in sorted({d for d in dataset_ids if d}):
        spec = SOURCE_OF_DATASET.get(dataset_id)
        if spec is None:
            lines.setdefault("upload", f"<li>{_e(UPLOADED_SOURCE)}</li>")
            continue
        label = spec.attribution or f"Manba: {spec.name}"
        link = (
            f' — <a href="{_e(spec.homepage_url)}">{_e(spec.homepage_url)}</a>'
            if spec.homepage_url
            else " — tashqi havola yo‘q"
        )
        lines.setdefault(spec.id, f"<li><b>{_e(label)}</b>{link}</li>")
    return "<ul>" + "".join(lines.values()) + "</ul>" if lines else "<p class='muted'>—</p>"


def _result_html(result: dict[str, Any]) -> tuple[str, list[str], list[str]]:
    """A frozen AnalyticResult: method, facts and tables; returns (html, sources, limitations)."""
    parts = [
        f"<p><b>{_e(result.get('title_uz'))}</b> <span class='muted'>({_e(result.get('kind'))})</span></p>"
    ]
    method = result.get("method") or {}
    parts.append(
        f"<p class='muted'>Usul: {_e(method.get('method_id'))} v{_e(method.get('version'))} — "
        f"{_e(method.get('description_uz'))}</p>"
    )
    eligibility = result.get("eligibility") or {}
    if eligibility and not eligibility.get("eligible", True):
        parts.append(f"<p>Shartlar bajarilmagan: {_e(eligibility.get('reasons') or eligibility)}</p>")
    facts = result.get("facts") or []
    if facts:
        parts.append(
            _table(
                ["Ko‘rsatkich", "Qiymat", "Birlik", "Izoh"],
                ((f.get("label_uz"), f.get("value"), f.get("unit"), f.get("note")) for f in facts),
            )
        )
    for table in result.get("tables") or []:
        cols = table.get("columns") or []
        rows = table.get("rows") or []
        parts.append(f"<h4>{_e(table.get('title_uz'))}</h4>")
        parts.append(_table([c.get("label_uz") or c.get("name") for c in cols], rows[:ROW_CAP]))
        total = table.get("row_count", len(rows))
        if len(rows) > ROW_CAP or table.get("truncated") or total > len(rows):
            parts.append(
                f"<p class='muted'>Jadvalda jami {_e(total)} qator; bu yerda birinchi {min(ROW_CAP, len(rows))} tasi. "
                "To‘liq natija dalil yozuvida saqlangan.</p>"
            )
    sources = []
    for ref in result.get("source_refs") or []:
        files = ", ".join(
            f"{f.get('name')} (sha256 {str(f.get('sha256'))[:12]}…)" for f in ref.get("source_files") or []
        )
        sources.append(
            f"{ref.get('dataset_id')} ({ref.get('provenance')}), snapshot {ref.get('snapshot_id')}, "
            f"{ref.get('observation_count')} kuzatuv{'; fayllar: ' + files if files else ''}"
        )
    quality = result.get("quality") or {}
    return "".join(parts), sources, [*quality.get("limitations", []), *quality.get("warnings", [])]


DOCUMENT_ROWS_SHOWN = 50


def _document_html(payload: dict[str, Any]) -> str:
    """An analyst's record of an external document: the document's hash and name, and the first rows taken from it."""
    doc = payload.get("document") or {}
    rows = [r for r in payload.get("rows") or [] if isinstance(r, dict)]
    head = (
        f"<p>Hujjat: {_e(doc.get('file_name') or '—')}; sha256 <span class='mono'>{_e(doc.get('sha256'))}</span>; "
        f"{len(rows)} qator (hujjatning o‘zi hisobot bilan birga emas).</p>"
    )
    if not rows:
        return head
    columns = list(dict.fromkeys(k for r in rows for k in r))
    body = "".join(
        "<tr>" + "".join(f"<td>{_e(r.get(c))}</td>" for c in columns) + "</tr>"
        for r in rows[:DOCUMENT_ROWS_SHOWN]
    )
    more = (
        f"<p class='muted'>Birinchi {DOCUMENT_ROWS_SHOWN} ta qator ko‘rsatildi.</p>"
        if len(rows) > DOCUMENT_ROWS_SHOWN
        else ""
    )
    cols = "".join(f"<th>{_e(c)}</th>" for c in columns)
    return f"{head}<table><thead><tr>{cols}</tr></thead><tbody>{body}</tbody></table>{more}"


def _observations_html(rows: list[dict[str, Any]]) -> tuple[str, list[str]]:
    shown = rows[:OBSERVATION_CAP]
    table = _table(
        ["Sana", "Sotuvchi", "Mahsulot", "Narx turi", "Narx", "Birlik", "Manba fayli", "Qator", "ID"],
        (
            (
                r.get("obs_date"),
                r.get("entity_id"),
                r.get("spec_label") or r.get("product_key"),
                r.get("price_type"),
                r.get("price"),
                r.get("price_unit_label"),
                r.get("source_file_name") or r.get("_file_id"),
                r.get("_line"),
                r.get("observation_id"),
            )
            for r in shown
        ),
    )
    note = (
        f"<p class='muted'>Jami {len(rows)} kuzatuv; bu yerda birinchi {len(shown)} tasi.</p>"
        if len(rows) > len(shown)
        else ""
    )
    files = sorted(
        {
            f"{r.get('source_file_name') or r.get('_file_id')} (sha256 {str(r.get('source_file_sha256'))[:12]}…)"
            for r in rows
        }
    )
    return table + note, files


def _signal_html(sig: dict[str, Any], run: dict[str, Any] | None) -> tuple[str, list[str]]:
    metrics = sig.get("metrics") or {}
    rows = [
        ("Turi", sig.get("kind")),
        ("Daraja", PRIORITY_UZ.get(sig.get("priority_tier"), sig.get("priority_tier"))),
        ("Davr", f"{sig.get('period_start')} — {sig.get('period_end')}"),
        ("Ma’lumotlar to‘plami", sig.get("dataset_id")),
        ("Qator", metrics.get("series_key")),
        ("Kuzatilgan", metrics.get("observed")),
        ("Chegara", metrics.get("threshold")),
        ("Taqqoslash", metrics.get("baseline")),
        ("Usul", metrics.get("method")),
        (
            "Qoida",
            f"{metrics.get('rule_id')} v{metrics.get('rule_version')}" if metrics.get("rule_id") else None,
        ),
        ("Tavsiya", metrics.get("recommendation_uz")),
    ]
    if run:
        rows.append(
            ("Hisob", f"{run.get('method_id')}, snapshot {run.get('snapshot_id')}, {run.get('finished_at')}")
        )
    alternatives = sig.get("alternatives") or []
    alt = (
        _table(
            ["Muqobil izoh", "Holat", "Tafsilot"],
            ((a.get("explanation"), a.get("status"), a.get("detail")) for a in alternatives),
        )
        if alternatives
        else ""
    )
    limits = [str(a.get("detail")) for a in alternatives if a.get("status") in ("unavailable", "unresolved")]
    return _table(["", ""], rows) + alt, limits


def render(
    conn: Connection, case_id: UUID, actor: service.Actor, snapshot_id: str | None, generated_at: datetime
) -> tuple[str, list[str]]:
    """(html, data classes)."""
    detail = service.detail(conn, actor, case_id)
    signals = service.linked_signals(conn, case_id)
    assessment = priority.assess(signals)
    classes = sorted(service.case_classes(conn, case_id))
    evidence_rows = conn.execute(
        select(evidence_items)
        .where(evidence_items.c.case_id == case_id)
        .order_by(evidence_items.c.created_at, evidence_items.c.id)
    ).all()
    note_rows = conn.execute(
        select(notes).where(notes.c.case_id == case_id).order_by(notes.c.created_at, notes.c.id)
    ).all()
    event_rows = conn.execute(
        select(case_events)
        .where(case_events.c.case_id == case_id)
        .order_by(case_events.c.at, case_events.c.id)
    ).all()
    users = service._users(conn, [r.created_by for r in note_rows] + [r.actor_id for r in event_rows])
    datasets: list[str | None] = [
        detail.dataset_id,
        *(s.dataset_id for s in signals),
    ]  # attributed (decision 54)

    def who(user_id: UUID | None) -> str:
        u = users.get(user_id) if user_id else None
        return f"{u.display_name} ({u.username})" if u else "—"

    sources: list[str] = []
    limitations: list[str] = [
        "Signal tahlilchi uchun yo‘naltiruvchi; qoidabuzarlik isboti emas.",
        priority.NOTE,
    ]
    out: list[str] = [
        "<!DOCTYPE html><html lang='uz'><head><meta charset='utf-8'>",
        "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        f"<title>{_e(detail.number)} — {_e(detail.title)}</title><style>{CSS}</style></head><body>",
        f"<h1>{_e(detail.number)}: {_e(detail.title)}</h1>",
        f"<p class='muted'>Hisobot: {_e(generated_at)}; snapshot {_e(snapshot_id)}; tuzdi {_e(actor.username)}</p>",
        f"<div class='disclaimer'><b>{_e(DISCLAIMER)}</b><br>{_e(NOT_OFFICIAL)}</div>",
        "<p>Ma’lumot sinflari: "
        + "".join(_class_badge(c) for c in classes)
        + ("—" if not classes else "")
        + "</p>",
    ]
    if any(c == "synthetic_evaluation" for c in classes):
        out.append(f"<p><b>{_e(SYNTHETIC_NOTE)}</b></p>")
    if any(c == "simulation_output" for c in classes):
        out.append(f"<p><b>{_e(SIMULATION_NOTE)}</b></p>")
    out.append("<h2>Tekshiruv</h2>")
    out.append(
        _table(
            ["", ""],
            [
                ("Holat", STATUS_UZ.get(detail.status, detail.status)),
                ("Ustuvorlik (tahlilchi)", PRIORITY_UZ.get(detail.priority)),
                ("Hisoblangan daraja", PRIORITY_UZ.get(assessment.tier)),
                ("Ma’lumotlar to‘plami", detail.dataset_id),
                ("Mahsulot", detail.product_key),
                ("Hudud", detail.region_id),
                ("Davr", f"{detail.period_start or '—'} — {detail.period_end or '—'}"),
                ("Rahbar", detail.lead.display_name if detail.lead else None),
                ("A’zolar", "; ".join(f"{m.user.display_name} ({m.role})" for m in detail.members)),
                ("Ochilgan", detail.created_at),
                ("Yopilgan", detail.closed_at),
                ("Yakuniy asos", detail.outcome_rationale),
            ],
        )
    )
    out.append(f"<p>{_e(detail.summary)}</p>")

    out.append("<h2>Ustuvorlik darajasi</h2>")
    out.append(
        f"<p class='muted'>Qoida {priority.RULE_ID} v{priority.RULE_VERSION}. {_e(assessment.note)}</p>"
    )
    out.append("<ul>" + "".join(f"<li>{_e(r)}</li>" for r in assessment.reasons) + "</ul>")
    if assessment.contributors:
        out.append(
            _table(
                ["Signal", "Manba", "Daraja", "Sinf", "Davr", "Asos"],
                (
                    (
                        c.kind,
                        c.engine,
                        PRIORITY_UZ.get(c.tier),
                        c.data_class,
                        f"{c.period_start} — {c.period_end}",
                        c.reason,
                    )
                    for c in assessment.contributors
                ),
            )
        )
    if assessment.reliability:
        out.append("<h3>Ma’lumot ishonchliligi (alohida o‘lchov)</h3>")
        out.append("<ul>" + "".join(f"<li>{_e(r)}</li>" for r in assessment.reliability) + "</ul>")

    out.append("<h2>Qarorlar tarixi</h2>")
    decisions = [r for r in event_rows if r.type == "status_changed"]
    out.append(
        _table(
            ["Vaqt", "Kim", "Holat", "Asos"],
            (
                (
                    r.at,
                    who(r.actor_id),
                    f"{STATUS_UZ.get(r.data.get('from'))} → {STATUS_UZ.get(r.data.get('to'))}",
                    r.data.get("rationale"),
                )
                for r in decisions
            ),
        )
        if decisions
        else "<p class='muted'>Holat hali o‘zgarmagan.</p>"
    )

    out.append("<h2>Bog‘langan signallar</h2>")
    if not signals:
        out.append("<p class='muted'>Signal bog‘lanmagan.</p>")
    for s in signals:
        row = conn.execute(select(ana.signals).where(ana.signals.c.id == s.id)).mappings().one()
        body, limits = _signal_html(
            dict(row), {"method_id": s.engine, "snapshot_id": s.snapshot_id, "finished_at": None}
        )
        out.append(f"<h3>{_e(s.title)} {_class_badge(s.data_class)}</h3>{body}")
        limitations.extend(limits)
        sources.append(
            f"Signal {s.signal_key[:16]}…: {s.engine}, ma’lumotlar to‘plami {s.dataset_id}, snapshot {s.snapshot_id}"
        )

    out.append("<h2>Dalillar</h2>")
    if not evidence_rows:
        out.append("<p class='muted'>Dalil qo‘shilmagan.</p>")
    for ev in evidence_rows:
        payload = ev.payload or {}
        out.append(
            f"<h3>{_e(KIND_UZ.get(ev.kind, ev.kind))}: {_e(ev.title)} {_class_badge(ev.data_class)}"
            f"{_declared(ev.kind)}</h3>"
            f"<p class='muted'>snapshot {_e(ev.snapshot_id)}; qo‘shdi {_e(who(ev.created_by))}, {_e(ev.created_at)}; "
            f"sha256 <span class='mono'>{_e(ev.content_sha256)}</span></p>"
        )
        if ev.description:
            out.append(f"<p>{_e(ev.description)}</p>")
        if ev.kind in ("analysis_result", "chart") and isinstance(payload.get("result"), dict):
            out.append(
                f"<p class='muted'>Xizmat: {_e(payload.get('service'))}; parametrlar: <span class='mono'>{_e(payload.get('params'))}</span></p>"
            )
            body, srcs, limits = _result_html(payload["result"])
            datasets.extend(ref.get("dataset_id") for ref in payload["result"].get("source_refs") or [])
            out.append(body)
            sources.extend(srcs)
            limitations.extend(limits)
        elif ev.kind == "observation_set":
            body, files = _observations_html(payload.get("observations") or [])
            dataset = payload.get("dataset") or {}
            datasets.append(dataset.get("dataset_id"))
            out.append(
                f"<p class='muted'>{_e(dataset.get('label'))} ({_e(dataset.get('dataset_id'))})</p>{body}"
            )
            sources.extend(f"{dataset.get('dataset_id')}: {f}" for f in files)
        elif ev.kind == "signal_snapshot" and isinstance(payload.get("signal"), dict):
            body, limits = _signal_html(payload["signal"], payload.get("run"))
            datasets.append(payload["signal"].get("dataset_id"))
            out.append(body)
            limitations.extend(limits)
            if payload.get("observations"):
                obs_html, files = _observations_html(payload["observations"])
                out.append("<h4>Signal keltirgan kuzatuvlar</h4>" + obs_html)
                sources.extend(files)
        elif ev.kind == "attachment":
            out.append(
                f"<p>Fayl: {_e(payload.get('filename'))}, {_e(ev.media_type)}, {_e(payload.get('bytes'))} bayt "
                "(hisobot bilan birga emas; tizimdan yuklab olinadi).</p>"
            )
        elif ev.kind == "external_document":
            out.append(_document_html(payload))

    out.append("<h2>Izohlar</h2>")
    superseded = {n.supersedes_id for n in note_rows if n.supersedes_id}
    if not note_rows:
        out.append("<p class='muted'>Izoh yo‘q.</p>")
    for n in note_rows:
        cls = " class='superseded'" if n.id in superseded else ""
        factor = f" — omil: {_e(n.factor)} ({_e(n.factor_status)})" if n.factor else ""
        replaces = " (oldingi izohni tuzatadi)" if n.supersedes_id else ""
        out.append(
            f"<p{cls}><b>{_e(NOTE_UZ.get(n.kind, n.kind))}</b>{factor}{replaces} — {_e(who(n.created_by))}, "
            f"{_e(n.created_at)}<br>{_e(n.body)}</p>"
        )

    out.append("<h2>Manbalar</h2>")
    out.append("<h3>Manbaga havola</h3>" + _attribution(datasets) + "<h3>Fayllar va hisoblar</h3>")
    out.append(
        "<ul>" + "".join(f"<li>{_e(s)}</li>" for s in dict.fromkeys(sources)) + "</ul>"
        if sources
        else "<p class='muted'>—</p>"
    )
    out.append("<h2>Cheklovlar</h2>")
    for c in classes:
        if c not in OBSERVED_FAMILY:
            limitations.append(SYNTHETIC_NOTE if c == "synthetic_evaluation" else SIMULATION_NOTE)
    out.append("<ul>" + "".join(f"<li>{_e(x)}</li>" for x in dict.fromkeys(limitations) if x) + "</ul>")
    out.append("<h2>Hodisalar jurnali</h2>")
    out.append(
        _table(
            ["Vaqt", "Kim", "Hodisa", "Ma’lumot"],
            ((r.at, who(r.actor_id), r.type, r.data) for r in event_rows),
        )
    )
    out.append(f"<div class='disclaimer'>{_e(DISCLAIMER)}</div></body></html>")
    return "".join(out), classes
