"""Fiscal: the merchant's seller kind (a sole proprietor's TIN is a personal ID) and the committent on commission goods.

Revision ID: 0006
Revises: 0005
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "merchants",
        sa.Column("seller_kind", sa.Text(), server_default=sa.text("'unknown'"), nullable=False),
        schema="fiscal",
    )
    op.create_check_constraint(
        op.f("ck_merchants_seller_kind"),
        "merchants",
        "seller_kind IN ('legal_entity', 'individual_entrepreneur', 'unknown')",
        schema="fiscal",
    )
    op.add_column(
        "receipt_lines", sa.Column("committent_pseudonym", sa.Text(), nullable=True), schema="fiscal"
    )


def downgrade() -> None:
    op.drop_column("receipt_lines", "committent_pseudonym", schema="fiscal")
    op.drop_constraint(op.f("ck_merchants_seller_kind"), "merchants", schema="fiscal", type_="check")
    op.drop_column("merchants", "seller_kind", schema="fiscal")
