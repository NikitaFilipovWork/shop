"""payment providers (monopay + LiqPay)

Revision ID: b7e2d4c19a05
Revises: a3c51f7e9b20
Create Date: 2026-12-22 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7e2d4c19a05'
down_revision: Union[str, Sequence[str], None] = 'a3c51f7e9b20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index('ix_payments_liqpay_order_id', table_name='payments')
    op.alter_column('payments', 'liqpay_order_id', new_column_name='reference')
    op.create_index(op.f('ix_payments_reference'), 'payments', ['reference'], unique=True)
    op.alter_column('payments', 'liqpay_payment_id', new_column_name='provider_payment_id')
    op.add_column('payments', sa.Column('provider', sa.String(length=20), server_default='liqpay', nullable=False))
    op.add_column('payments', sa.Column('provider_invoice_id', sa.String(length=64), nullable=True))
    op.create_index(op.f('ix_payments_provider_invoice_id'), 'payments', ['provider_invoice_id'], unique=True)
    op.add_column('payments', sa.Column('provider_modified_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('payments', 'provider_modified_at')
    op.drop_index(op.f('ix_payments_provider_invoice_id'), table_name='payments')
    op.drop_column('payments', 'provider_invoice_id')
    op.drop_column('payments', 'provider')
    op.alter_column('payments', 'provider_payment_id', new_column_name='liqpay_payment_id')
    op.drop_index(op.f('ix_payments_reference'), table_name='payments')
    op.alter_column('payments', 'reference', new_column_name='liqpay_order_id')
    op.create_index('ix_payments_liqpay_order_id', 'payments', ['liqpay_order_id'], unique=True)
