"""add plan_type and credits_reset_at to users

Revision ID: 89144e053db4
Revises: 1a083665952a
Create Date: 2026-05-17

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '89144e053db4'
down_revision = '1a083665952a'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('plan_type', sa.String(length=20), nullable=False, server_default='starter'))
        batch_op.add_column(sa.Column('credits_reset_at', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('credits_reset_at')
        batch_op.drop_column('plan_type')
