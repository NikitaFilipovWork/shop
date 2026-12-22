"""orders.reminded_at: коли нагадали покупцю про неоплачене замовлення (лист лише один)

Revision ID: c5f9a3b7d1e2
Revises: b4e8f2a6c9d3
Create Date: 2026-12-22 19:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "c5f9a3b7d1e2"
down_revision = "b4e8f2a6c9d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "reminded_at")
