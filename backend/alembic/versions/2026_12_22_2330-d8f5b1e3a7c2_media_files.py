"""media_files: копії фото в базі для хостингу без постійного диска

Revision ID: d8f5b1e3a7c2
Revises: c7e4a9d2b6f1
"""

import sqlalchemy as sa
from alembic import op

revision = "d8f5b1e3a7c2"
down_revision = "c7e4a9d2b6f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "media_files",
        sa.Column("path", sa.String(500), primary_key=True),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("media_files")
