"""orders.in_torgsoft: продаж уже проведено в Торгсофті (імпорт його не віднімає)

Revision ID: b4e8f2a6c9d3
Revises: a7d3e5f8c2b1
Create Date: 2026-12-22 18:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "b4e8f2a6c9d3"
down_revision = "a7d3e5f8c2b1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("in_torgsoft", sa.Boolean(), nullable=False, server_default=sa.false()))
    # Давні виконані замовлення вважаємо проведеними, щоб перший імпорт не відняв їх удруге.
    op.execute("UPDATE orders SET in_torgsoft = true WHERE status IN ('shipped', 'completed')")


def downgrade() -> None:
    op.drop_column("orders", "in_torgsoft")
