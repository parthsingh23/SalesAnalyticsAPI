"""Convert monetary columns to Numeric(12, 2) and add revokedtoken table

Revision ID: 001_numeric_and_revoked
Revises:
Create Date: 2026-12-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "001_numeric_and_revoked"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "sale",
        "price_unit",
        existing_type=sa.Float(),
        type_=sa.Numeric(precision=12, scale=2),
        postgresql_using="ROUND(price_unit::numeric, 2)",
        existing_nullable=False,
    )
    op.alter_column(
        "product",
        "mrp",
        existing_type=sa.Float(),
        type_=sa.Numeric(precision=12, scale=2),
        postgresql_using="ROUND(mrp::numeric, 2)",
        existing_nullable=False,
    )
    op.alter_column(
        "product",
        "sell_price",
        existing_type=sa.Float(),
        type_=sa.Numeric(precision=12, scale=2),
        postgresql_using="ROUND(sell_price::numeric, 2)",
        existing_nullable=False,
    )

    op.create_table(
        "revokedtoken",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("jti", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_revokedtoken_jti", "revokedtoken", ["jti"], unique=True)
    op.create_index("ix_revokedtoken_expires_at", "revokedtoken", ["expires_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_revokedtoken_expires_at", table_name="revokedtoken")
    op.drop_index("ix_revokedtoken_jti", table_name="revokedtoken")
    op.drop_table("revokedtoken")

    op.alter_column(
        "product",
        "sell_price",
        existing_type=sa.Numeric(precision=12, scale=2),
        type_=sa.Float(),
        existing_nullable=False,
    )
    op.alter_column(
        "product",
        "mrp",
        existing_type=sa.Numeric(precision=12, scale=2),
        type_=sa.Float(),
        existing_nullable=False,
    )
    op.alter_column(
        "sale",
        "price_unit",
        existing_type=sa.Numeric(precision=12, scale=2),
        type_=sa.Float(),
        existing_nullable=False,
    )
