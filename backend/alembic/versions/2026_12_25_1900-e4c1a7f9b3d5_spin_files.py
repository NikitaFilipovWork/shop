"""spin_files: кадри 360° і 3D-моделі товарів

Revision ID: e4c1a7f9b3d5
Revises: d8f5b1e3a7c2
"""

import sqlalchemy as sa
from alembic import op

revision = "e4c1a7f9b3d5"
down_revision = "d8f5b1e3a7c2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "spin_files",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
    )
    op.create_index("ix_spin_files_product_id", "spin_files", ["product_id"])


def downgrade() -> None:
    op.drop_table("spin_files")
