"""клиент-поставщик: покупка у клиента (transfers.direction='in') и выдача денег клиенту (payouts)

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('transfers', sa.Column('direction', sa.String(length=3), nullable=False, server_default='out'))
    op.create_check_constraint('transfer_direction', 'transfers', "direction IN ('out','in')")
    op.drop_constraint('stock_kind', 'stock_movements', type_='check')
    op.create_check_constraint('stock_kind', 'stock_movements',
                               "kind IN ('restock','transfer','return','adjustment','purchase')")
    op.drop_constraint('ledger_kind', 'ledger_entries', type_='check')
    op.create_check_constraint('ledger_kind', 'ledger_entries',
                               "kind IN ('transfer','payment','return','adjustment','purchase','payout')")
    op.create_table(
        'payouts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('client_id', sa.Integer(), nullable=False),
        sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('owner_comment', sa.Text(), nullable=True),
        sa.Column('client_comment', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('pending','confirmed','rejected','cancelled')", name='payout_status'),
        sa.CheckConstraint("currency IN ('USD','UZS')", name='payout_currency'),
        sa.CheckConstraint('amount > 0', name='payout_amount_pos'),
        sa.ForeignKeyConstraint(['client_id'], ['clients.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_payouts_client_id', 'payouts', ['client_id'])


def downgrade() -> None:
    op.drop_index('ix_payouts_client_id', table_name='payouts')
    op.drop_table('payouts')
    op.drop_constraint('ledger_kind', 'ledger_entries', type_='check')
    op.create_check_constraint('ledger_kind', 'ledger_entries', "kind IN ('transfer','payment','return','adjustment')")
    op.drop_constraint('stock_kind', 'stock_movements', type_='check')
    op.create_check_constraint('stock_kind', 'stock_movements', "kind IN ('restock','transfer','return','adjustment')")
    op.drop_constraint('transfer_direction', 'transfers', type_='check')
    op.drop_column('transfers', 'direction')
