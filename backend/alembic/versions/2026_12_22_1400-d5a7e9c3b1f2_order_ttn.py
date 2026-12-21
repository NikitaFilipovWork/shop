"""order: номер накладної Нової Пошти (np_ttn)

Revision ID: d5a7e9c3b1f2
Revises: c4f1a8d3e2b6
Create Date: 2026-12-22 14:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "d5a7e9c3b1f2"
down_revision = "c4f1a8d3e2b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("np_ttn", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "np_ttn")
