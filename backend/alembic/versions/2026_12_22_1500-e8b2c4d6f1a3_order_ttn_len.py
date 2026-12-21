"""order: np_ttn до 40 символів (ТТН вставляють з пробілами; зайве прибирає адмінка)

Revision ID: e8b2c4d6f1a3
Revises: d5a7e9c3b1f2
Create Date: 2026-12-22 15:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "e8b2c4d6f1a3"
down_revision = "d5a7e9c3b1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("orders", "np_ttn", type_=sa.String(length=40), existing_nullable=True)


def downgrade() -> None:
    op.alter_column("orders", "np_ttn", type_=sa.String(length=20), existing_nullable=True)
