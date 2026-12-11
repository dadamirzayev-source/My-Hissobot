"""кто создал сделку или выдачу денег: владелец или клиент («Отдал» / «Получил» в боте клиента)

Revision ID: 0007
Revises: 0006
"""
import sqlalchemy as sa
from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('transfers', sa.Column('created_by', sa.String(length=6), nullable=False, server_default='owner'))
    op.add_column('payouts', sa.Column('created_by', sa.String(length=6), nullable=False, server_default='owner'))


def downgrade() -> None:
    op.drop_column('payouts', 'created_by')
    op.drop_column('transfers', 'created_by')
