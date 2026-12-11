"""сделку до подтверждения можно изменить; кто должен подтвердить

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('transfers', sa.Column('awaiting', sa.String(length=6), nullable=False, server_default='client'))


def downgrade() -> None:
    op.drop_column('transfers', 'awaiting')
