"""payments.page_url: сторінка оплати monobank, щоб не створювати другий рахунок

Revision ID: a7d3e5f8c2b1
Revises: f1c7a2b9d4e6
Create Date: 2026-12-22 17:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "a7d3e5f8c2b1"
down_revision = "f1c7a2b9d4e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payments", sa.Column("page_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("payments", "page_url")
