"""Quest Map phase 0: chapter order and units, badge codes.

Revision ID: 0029_quest_map_phase0
Revises: 0028_phone_otp_columns
Create Date: 2027-01-01
"""
from alembic import op
import sqlalchemy as sa


revision = '0029_quest_map_phase0'
down_revision = '0028_phone_otp_columns'
branch_labels = None
depends_on = None


def _cols(table):
    return {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade():
    topic_cols = _cols('topics')
    if 'order_index' not in topic_cols:
        op.add_column('topics', sa.Column('order_index', sa.Integer(), nullable=False, server_default='0'))
    if 'unit_name' not in topic_cols:
        op.add_column('topics', sa.Column('unit_name', sa.String(length=120), nullable=True))

    if 'code' not in _cols('badges'):
        op.add_column('badges', sa.Column('code', sa.String(length=50), nullable=True))
        op.create_index('uq_badges_code', 'badges', ['code'], unique=True)


def downgrade():
    op.drop_index('uq_badges_code', table_name='badges')
    op.drop_column('badges', 'code')
    op.drop_column('topics', 'unit_name')
    op.drop_column('topics', 'order_index')
