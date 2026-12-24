"""фото чека у оплаты и у выдачи денег

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('payment_requests', sa.Column('receipt', sa.String(length=100), nullable=True))
    op.add_column('payouts', sa.Column('receipt', sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column('payouts', 'receipt')
    op.drop_column('payment_requests', 'receipt')
