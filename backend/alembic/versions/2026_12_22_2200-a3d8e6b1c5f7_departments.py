"""Групи Vivat — підкатегорії великих розділів (меню в шапці більше не на три рядки)

Revision ID: a3d8e6b1c5f7
Revises: f2a9c4d7e1b8
"""

from alembic import op

from app.categories import arrange

revision = "a3d8e6b1c5f7"
down_revision = "f2a9c4d7e1b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    arrange(op.get_bind())


def downgrade() -> None:
    pass  # лише дані: розкладку можна змінити в адмінці
