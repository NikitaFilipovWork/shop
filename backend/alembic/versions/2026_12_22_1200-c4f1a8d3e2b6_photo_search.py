"""products.photo_search_at: коли шукали фото на Vivat

Revision ID: c4f1a8d3e2b6
Revises: b7e2d4c19a05
Create Date: 2026-12-22 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c4f1a8d3e2b6'
down_revision: Union[str, Sequence[str], None] = 'b7e2d4c19a05'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('products', sa.Column('photo_search_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('products', 'photo_search_at')
