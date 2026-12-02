"""Migration 0006 and the fiscal.submit permission."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from xray.modules.iam.permissions import ROLES


def test_fiscal_columns_and_seller_kind_check(engine) -> None:
    with engine.connect() as conn:
        columns = {
            (row[0], row[1])
            for row in conn.execute(
                text(
                    "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'fiscal' "
                    "AND column_name IN ('seller_kind', 'committent_pseudonym')"
                )
            )
        }
    assert {("merchants", "seller_kind"), ("receipt_lines", "committent_pseudonym")} <= columns
    with pytest.raises(Exception, match="ck_merchants_seller_kind"), engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO fiscal.merchants (id, source_id, tin_pseudonym, seller_kind) "
                "VALUES (gen_random_uuid(), 'test', 'M-00000000', 'natural_person')"
            )
        )


def test_analysts_and_investigators_may_submit_receipts() -> None:
    for role in ("analyst", "investigator"):
        assert {"fiscal.read", "fiscal.submit"} <= set(ROLES[role].permissions)
