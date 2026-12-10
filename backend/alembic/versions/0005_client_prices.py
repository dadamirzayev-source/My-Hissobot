"""договорные цены клиента; строки передачи без товара из каталога

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column('transfer_items', 'product_id', existing_type=sa.Integer(), nullable=True)
    op.create_table(
        'client_prices',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('client_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('direction', sa.String(length=3), nullable=False),
        sa.Column('price', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("direction IN ('out','in')", name='client_price_direction'),
        sa.CheckConstraint('price >= 0', name='client_price_nonneg'),
        sa.ForeignKeyConstraint(['client_id'], ['clients.id']),
        sa.ForeignKeyConstraint(['product_id'], ['products.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('client_id', 'product_id', 'direction', name='client_price_uniq'),
    )
    op.create_index('ix_client_prices_client_id', 'client_prices', ['client_id'])


def downgrade() -> None:
    op.drop_index('ix_client_prices_client_id', table_name='client_prices')
    op.drop_table('client_prices')
    op.alter_column('transfer_items', 'product_id', existing_type=sa.Integer(), nullable=False)
