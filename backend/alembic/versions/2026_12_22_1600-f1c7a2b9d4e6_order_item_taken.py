"""order_items.taken: скільки штук справді списано із залишку

Revision ID: f1c7a2b9d4e6
Revises: e8b2c4d6f1a3
Create Date: 2026-12-22 16:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "f1c7a2b9d4e6"
down_revision = "e8b2c4d6f1a3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("order_items", sa.Column("taken", sa.Integer(), nullable=False, server_default="0"))
    # Уже оплачені замовлення: товар списано під час оплати.
    op.execute(
        "UPDATE order_items SET taken = qty WHERE order_id IN "
        "(SELECT id FROM orders WHERE paid_at IS NOT NULL AND status <> 'cancelled')"
    )


def downgrade() -> None:
    op.drop_column("order_items", "taken")
