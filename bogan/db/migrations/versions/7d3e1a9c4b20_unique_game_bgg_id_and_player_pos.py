"""unique constraints for game_bgg_id and player per game

Revision ID: 7d3e1a9c4b20
Revises: 5ca20de4a159
Create Date: 2026-12-22 17:00:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '7d3e1a9c4b20'
down_revision = '5ca20de4a159'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('game', schema=None) as batch_op:
        batch_op.create_unique_constraint('uq_game_game_bgg_id', ['game_bgg_id'])

    with op.batch_alter_table('player_pos', schema=None) as batch_op:
        batch_op.create_unique_constraint('uq_player_pos_game_player', ['game_id', 'player_id'])


def downgrade():
    with op.batch_alter_table('player_pos', schema=None) as batch_op:
        batch_op.drop_constraint('uq_player_pos_game_player', type_='unique')

    with op.batch_alter_table('game', schema=None) as batch_op:
        batch_op.drop_constraint('uq_game_game_bgg_id', type_='unique')
