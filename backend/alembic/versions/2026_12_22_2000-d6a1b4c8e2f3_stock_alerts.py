"""stock_alerts: «Повідомити, коли з'явиться»

Revision ID: d6a1b4c8e2f3
Revises: c5f9a3b7d1e2
Create Date: 2026-12-22 20:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "d6a1b4c8e2f3"
down_revision = "c5f9a3b7d1e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stock_alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("variant_id", sa.Integer(), sa.ForeignKey("variants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("variant_id", "email", name="uq_stock_alerts_variant_email"),
    )
    op.create_index("ix_stock_alerts_variant_id", "stock_alerts", ["variant_id"])


def downgrade() -> None:
    op.drop_table("stock_alerts")
