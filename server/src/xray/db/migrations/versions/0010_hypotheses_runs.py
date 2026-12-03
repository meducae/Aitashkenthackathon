"""Hypotheses: what a stored run needs to be read back and recalculated exactly. A market event's available_from (the
default as-of and the earliest one allowed); a run's frozen ownership links and their sha256 (review N1), the graph
nodes and shared evidence as the engine built them, and a recalculation's reason. Additive; no hyp row exists before
this revision (no writer was merged), so the columns are NOT NULL without defaults.

Revision ID: 0010
Revises: 0009
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

RUN_COLUMNS = ("ownership_links", "ownership_links_sha256", "graph", "reason")


def upgrade() -> None:
    op.add_column("market_events", sa.Column("available_from", sa.Date(), nullable=False), schema="hyp")
    op.add_column(
        "hypothesis_runs",
        sa.Column("ownership_links", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        schema="hyp",
    )
    op.add_column(
        "hypothesis_runs", sa.Column("ownership_links_sha256", sa.Text(), nullable=False), schema="hyp"
    )
    op.add_column(
        "hypothesis_runs",
        sa.Column("graph", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        schema="hyp",
    )
    op.add_column("hypothesis_runs", sa.Column("reason", sa.Text(), nullable=True), schema="hyp")


def downgrade() -> None:
    for column in reversed(RUN_COLUMNS):
        op.drop_column("hypothesis_runs", column, schema="hyp")
    op.drop_column("market_events", "available_from", schema="hyp")
