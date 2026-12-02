"""meta.column_profiles: per dataset, table and column the type, non-null and null counts, approximate distinct count,
min, max and up to three example values.

Identity columns (INN, owner, entity, names) get counts only, so a profile never shows a seller identifier; raw.*
tables are not profiled for the same reason.
"""

from __future__ import annotations

import json

import duckdb

from xray.warehouse.contract import contract_tables

COUNTS_ONLY = ("inn", "owner", "entity", "name", "_file_id", "_row_sha256", "deal_ids", "record_id")
SKIP_TABLES = ("meta.",)


def _counts_only(column: str) -> bool:
    return any(part in column for part in COUNTS_ONLY)


def profile_tables(con: duckdb.DuckDBPyConnection) -> int:
    rows = 0
    for table in contract_tables():
        if table.startswith(SKIP_TABLES):
            continue
        schema, name = table.split(".")
        columns = con.execute(
            "SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = ? AND table_name = ? "
            "ORDER BY ordinal_position",
            [schema, name],
        ).fetchall()
        names = [c[0] for c in columns]
        if not con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]:  # type: ignore[index]
            continue
        group = "dataset_id" if "dataset_id" in names else "'*'"
        for column, data_type in columns:
            q = f'"{column}"'
            hidden = _counts_only(column)
            minmax = (
                "NULL, NULL"
                if hidden or data_type.endswith("[]")
                else f"CAST(min({q}) AS VARCHAR), CAST(max({q}) AS VARCHAR)"
            )
            stats = con.execute(
                f"SELECT {group} AS ds, count({q}), count(*) - count({q}), count(DISTINCT {q}), {minmax} "
                f"FROM {table} GROUP BY ALL ORDER BY 1"
            ).fetchall()
            for ds, non_null, nulls, distinct, lo, hi in stats:
                examples = None
                if not hidden and data_type == "VARCHAR":
                    where = "dataset_id = ? AND " if group == "dataset_id" else ""
                    params = [ds] if group == "dataset_id" else []
                    values = con.execute(
                        f"SELECT DISTINCT {q} FROM {table} WHERE {where}{q} IS NOT NULL ORDER BY 1 LIMIT 3",
                        params,
                    ).fetchall()
                    examples = json.dumps([v[0] for v in values], ensure_ascii=False)
                con.execute(
                    "INSERT INTO meta.column_profiles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [ds, table, column, data_type, non_null, nulls, distinct, lo, hi, examples],
                )
                rows += 1
    return rows
