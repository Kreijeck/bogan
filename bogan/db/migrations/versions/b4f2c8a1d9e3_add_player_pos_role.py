"""add role to player_pos

Revision ID: b4f2c8a1d9e3
Revises: 7d3e1a9c4b20
Create Date: 2026-12-23 15:45:00.000000

"""
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = 'b4f2c8a1d9e3'
down_revision = '7d3e1a9c4b20'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('player_pos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('role', sa.String(length=64), nullable=True))


def downgrade():
    with op.batch_alter_table('player_pos', schema=None) as batch_op:
        batch_op.drop_column('role')
