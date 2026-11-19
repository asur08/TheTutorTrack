"""0022 add homework extension columns

Revision ID: 0022_homework_extension_columns
Revises: 0021_whatsapp_quota_and_credits
Create Date: 2026-11-19 21:48:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0022_homework_extension_columns'
down_revision = '0021_whatsapp_quota_and_credits'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    if 'homeworks' in tables:
        cols = {c['name'] for c in insp.get_columns('homeworks')}
        with op.batch_alter_table('homeworks') as batch_op:
            if 'original_due_date' not in cols:
                batch_op.add_column(sa.Column('original_due_date', sa.Date(), nullable=True))
            if 'is_extended' not in cols:
                batch_op.add_column(sa.Column('is_extended', sa.Boolean(), nullable=False, server_default='0'))


def downgrade():
    with op.batch_alter_table('homeworks') as batch_op:
        batch_op.drop_column('is_extended')
        batch_op.drop_column('original_due_date')
