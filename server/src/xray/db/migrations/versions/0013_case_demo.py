"""Investigations: inv.cases.demo marks a sample case (decision 53), seeded by `xray investigations seed-demo` on the
synthetic registry sample and shown with the "Namuna ma'lumot" badge. Nothing else sets it; CaseCreate has no such
field. The lead re-points down_revision to the head at merge.

Revision ID: 0013
Revises: 0009
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "cases",
        sa.Column("demo", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema="inv",
    )


def downgrade() -> None:
    op.drop_column("cases", "demo", schema="inv")
