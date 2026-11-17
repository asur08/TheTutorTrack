"""0021 add whatsapp quota and credits to users

Revision ID: 0021_whatsapp_quota_and_credits
Revises: 0020_session_token_and_student_user_id
Create Date: 2026-11-17 22:41:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0021_whatsapp_quota_and_credits'
down_revision = '0020_session_token_and_student_user_id'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    if 'users' in tables:
        cols = {c['name'] for c in insp.get_columns('users')}
        with op.batch_alter_table('users') as batch_op:
            if 'whatsapp_usage_count' not in cols:
                batch_op.add_column(sa.Column('whatsapp_usage_count', sa.Integer(), nullable=False, server_default='0'))
            if 'whatsapp_extra_credits' not in cols:
                batch_op.add_column(sa.Column('whatsapp_extra_credits', sa.Integer(), nullable=False, server_default='0'))
            if 'whatsapp_reset_at' not in cols:
                batch_op.add_column(sa.Column('whatsapp_reset_at', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('whatsapp_reset_at')
        batch_op.drop_column('whatsapp_extra_credits')
        batch_op.drop_column('whatsapp_usage_count')
