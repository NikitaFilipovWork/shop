"""products: характеристики, відео і дані з Vivat

Revision ID: e8b3c6f0a917
Revises: c4f1a8d3e2b6
Create Date: 2026-12-22 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e8b3c6f0a917'
down_revision: Union[str, Sequence[str], None] = 'c4f1a8d3e2b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('products', sa.Column('specs', sa.JSON(), server_default='[]', nullable=False))
    op.add_column('products', sa.Column('video_url', sa.String(length=300), nullable=True))
    op.add_column('products', sa.Column('vivat_info_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('products', sa.Column('vivat_url', sa.String(length=300), nullable=True))


def downgrade() -> None:
    op.drop_column('products', 'vivat_url')
    op.drop_column('products', 'vivat_info_at')
    op.drop_column('products', 'video_url')
    op.drop_column('products', 'specs')
