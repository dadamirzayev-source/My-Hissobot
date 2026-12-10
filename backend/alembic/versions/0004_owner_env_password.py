"""пароль владельца можно менять в боте: запоминаем, какой пароль из .env уже применён

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('owners', sa.Column('env_password_hash', sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column('owners', 'env_password_hash')
