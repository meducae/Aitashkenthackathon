"""Helpers of the analyst API tests: recorded provider fixtures, SSE parsing, sessions."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures"
SNAPSHOT_ID = "snp_analyst_api"
BASE = "/api/v1/analyst"


def analyst_config(**values: Any) -> Any:
    from xray.modules.analyst.config import AnalystConfig

    values.setdefault("ANTHROPIC_API_KEY", "sk-ant-test-not-a-real-key")
    return AnalystConfig(_env_file=None, **values)


def parse_sse(lines: Iterator[str]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    for line in lines:
        if line.startswith(":"):
            continue
        if not line:
            if current:
                events.append(current)
                current = {}
            continue
        key, _, value = line.partition(": ")
        if key == "data":
            current["data"] = json.loads(value)
        else:
            current[key] = value
    if current:
        events.append(current)
    return events


def ask(client: Any, session_id: str, text: str, **extra: Any) -> list[dict[str, Any]]:
    with client.stream("POST", f"{BASE}/sessions/{session_id}/turns", json={"text": text, **extra}) as resp:
        assert resp.status_code == 200, resp.read()
        assert resp.headers["content-type"].startswith("text/event-stream")
        return parse_sse(resp.iter_lines())


def new_session(client: Any, **body: Any) -> str:
    resp = client.post(f"{BASE}/sessions", json=body)
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


def kinds(events: list[dict[str, Any]]) -> list[str]:
    return [e["event"] for e in events]


def of(events: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    return [e["data"] for e in events if e["event"] == kind]
