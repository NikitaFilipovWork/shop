"""orders.payment_method: онлайн або при отриманні

Revision ID: a3b8d5e2f7c9
Revises: f2a9c4d7e1b8
Create Date: 2026-12-22 22:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "a3b8d5e2f7c9"
down_revision = "f2a9c4d7e1b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("payment_method", sa.String(length=10), server_default="online", nullable=False))


def downgrade() -> None:
    op.drop_column("orders", "payment_method")
