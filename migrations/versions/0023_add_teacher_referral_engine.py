"""0023 add teacher referral engine

Revision ID: 0023_teacher_referral_engine
Revises: 0022_homework_extension_columns
Create Date: 2026-11-19 22:07:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0023_teacher_referral_engine'
down_revision = '0022_homework_extension_columns'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    if 'users' in tables:
        cols = {c['name'] for c in insp.get_columns('users')}
        with op.batch_alter_table('users') as batch_op:
            if 'referral_credits_months' not in cols:
                batch_op.add_column(sa.Column('referral_credits_months', sa.Integer(), nullable=False, server_default='0'))
            if 'referral_discount_cycles_remaining' not in cols:
                batch_op.add_column(sa.Column('referral_discount_cycles_remaining', sa.Integer(), nullable=False, server_default='0'))
            if 'paid_until' not in cols:
                batch_op.add_column(sa.Column('paid_until', sa.DateTime(), nullable=True))

    if 'teacher_referrals' not in tables:
        op.create_table(
            'teacher_referrals',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('referrer_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
            sa.Column('referee_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
            sa.Column('referral_code', sa.String(50), nullable=False),
            sa.Column('status', sa.String(30), nullable=False, server_default='registered'),
            sa.Column('discount_cycles_used', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('last_order_id', sa.String(100), nullable=True),
            sa.Column('reward_granted_at', sa.DateTime(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.UniqueConstraint('referrer_id', 'referee_id', name='uq_referrer_referee'),
        )
        op.create_index('idx_teacher_referrals_referrer', 'teacher_referrals', ['referrer_id'])
        op.create_index('idx_teacher_referrals_referee', 'teacher_referrals', ['referee_id'])


def downgrade():
    op.drop_table('teacher_referrals')
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('paid_until')
        batch_op.drop_column('referral_discount_cycles_remaining')
        batch_op.drop_column('referral_credits_months')
