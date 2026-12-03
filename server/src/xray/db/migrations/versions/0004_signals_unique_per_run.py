"""Signals are unique per run: (run_id, signal_key) (review M4).

Revision ID: 0004
Revises: 0003
"""

from __future__ import annotations

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        op.f("uq_signals_run_id_signal_key"), "signals", ["run_id", "signal_key"], schema="ana"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("uq_signals_run_id_signal_key"), "signals", schema="ana", type_="unique")
