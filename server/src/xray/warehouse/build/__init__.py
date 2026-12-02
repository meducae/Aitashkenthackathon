"""Deterministic snapshot builder (contract: xray/warehouse/contract.py).

    build_snapshot()  gather inputs from PostgreSQL (ingested files, record decisions, regulatory registries and the
                      CBU base rate), write one new DuckDB file, register it in ana.snapshots and promote it

The same inputs give the same tables and rows: every input is listed with its sha256 in `inputs`, every file is
re-verified against its recorded sha256, and rows are inserted in a fixed order. Only meta.snapshot (id, time) differs
between two builds of the same inputs. The file is written to a temporary path and renamed when every check passed,
so a failed build never replaces a good snapshot.
"""

from xray.warehouse.build.snapshot import BuildResult, build_snapshot

__all__ = ["BuildResult", "build_snapshot"]
