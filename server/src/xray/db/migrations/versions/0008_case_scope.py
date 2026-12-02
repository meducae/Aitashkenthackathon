"""Investigations: a case's subject when opened from a scope: the entity ids it is about (empty: the market) and the
area an aggregate covers (market_id). Never derived from the case's signals.

Revision ID: 0008
Revises: 0007
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "cases",
        sa.Column(
            "entity_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        schema="inv",
    )
    op.add_column("cases", sa.Column("market_id", sa.Text(), nullable=True), schema="inv")
    op.create_check_constraint(
        op.f("ck_cases_entity_ids_array"), "cases", "jsonb_typeof(entity_ids) = 'array'", schema="inv"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_cases_entity_ids_array"), "cases", schema="inv", type_="check")
    op.drop_column("cases", "market_id", schema="inv")
    op.drop_column("cases", "entity_ids", schema="inv")
