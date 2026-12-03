"""Write a market-watch fixture: the real response of one request over a built snapshot file, opened read-only.

    uv run python -m xray.modules.observations.market_watch_fixture SNAPSHOT.duckdb OUT.json '{"product_id": "urea"}'

The web's fixtures (web/src/features/sources/fixtures/README.md) are made this way, so their numbers are observed
data of the snapshot they name, never written by hand.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

from xray.contracts.observations import MarketWatchRequest
from xray.modules.observations.market_watch import market_watch


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) not in (2, 3):
        print(__doc__)
        return 2
    request = MarketWatchRequest(**json.loads(args[2])) if len(args) == 3 else MarketWatchRequest()
    con = duckdb.connect(args[0], read_only=True)
    try:
        snapshot_id = con.execute("SELECT snapshot_id FROM meta.snapshot").fetchone()[0]  # type: ignore[index]
        out = market_watch(con, snapshot_id, request)
    finally:
        con.close()
    Path(args[1]).write_text(out.model_dump_json(indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
