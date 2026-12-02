"""Investigations: a case's data class fixed at creation (e.g. a synthetic evaluation case before any signal or evidence).

Revision ID: 0007
Revises: 0006
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

DATA_CLASSES = (  # xray.db.schema.src.PROVENANCES at this revision (directive 04)
    "observed_public",
    "observed_authorized",
    "aggregated_observations",
    "estimated_parameters",
    "synthetic_evaluation",
    "simulation_output",
)


def upgrade() -> None:
    op.add_column("cases", sa.Column("data_class", sa.Text(), nullable=True), schema="inv")
    op.create_check_constraint(
        op.f("ck_cases_data_class"),
        "cases",
        "data_class IN (" + ", ".join(f"'{c}'" for c in DATA_CLASSES) + ")",
        schema="inv",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_cases_data_class"), "cases", schema="inv", type_="check")
    op.drop_column("cases", "data_class", schema="inv")
