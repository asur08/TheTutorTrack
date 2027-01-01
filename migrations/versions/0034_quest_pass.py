"""Quest Pass: yearly unlock, hero avatar, earned gear, practice quests.

Revision ID: 0034_quest_pass
Revises: 0033_teachers_need_no_approval
Create Date: 2027-01-01

Only new tables, so nothing existing changes. Each table is skipped if it is
already there (a database made by db.create_all()).
"""
from alembic import op
import sqlalchemy as sa


revision = '0034_quest_pass'
down_revision = '0033_teachers_need_no_approval'
branch_labels = None
depends_on = None

_SP = 'student_profiles.id'


def _tables():
    return set(sa.inspect(op.get_bind()).get_table_names())


def _student_fk():
    return sa.Column('student_profile_id', sa.Integer(), sa.ForeignKey(_SP, ondelete='CASCADE'), nullable=False)


def upgrade():
    have = _tables()
    if 'entitlements' not in have:
        op.create_table(
            'entitlements',
            sa.Column('id', sa.Integer(), primary_key=True),
            _student_fk(),
            sa.Column('product', sa.String(40), nullable=False, server_default='quest_pass'),
            sa.Column('starts_at', sa.DateTime(), nullable=False),
            sa.Column('ends_at', sa.DateTime(), nullable=False),
            sa.Column('status', sa.String(20), nullable=False, server_default='active'),
            sa.Column('order_id', sa.String(64), nullable=True, unique=True),
            sa.Column('payment_id', sa.String(64), nullable=True),
            sa.Column('amount_inr', sa.Integer(), nullable=True),
            sa.Column('paid_by_user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
            sa.Column('reminded_14', sa.Boolean(), nullable=False, server_default='0'),
            sa.Column('reminded_3', sa.Boolean(), nullable=False, server_default='0'),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('refunded_at', sa.DateTime(), nullable=True),
        )
        op.create_index('idx_entitlement_student_product', 'entitlements', ['student_profile_id', 'product'])
    if 'pass_requests' not in have:
        op.create_table(
            'pass_requests',
            sa.Column('id', sa.Integer(), primary_key=True),
            _student_fk(),
            sa.Column('requested_by_user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
            sa.Column('status', sa.String(20), nullable=False, server_default='pending'),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('resolved_at', sa.DateTime(), nullable=True),
        )
        op.create_index('idx_pass_requests_student', 'pass_requests', ['student_profile_id'])
    if 'avatar_profiles' not in have:
        op.create_table(
            'avatar_profiles',
            sa.Column('student_profile_id', sa.Integer(), sa.ForeignKey(_SP, ondelete='CASCADE'), primary_key=True),
            sa.Column('skin', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('hair', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('equipped', sa.JSON(), nullable=True),
            sa.Column('updated_at', sa.DateTime(), nullable=False),
        )
    if 'student_items' not in have:
        op.create_table(
            'student_items',
            sa.Column('id', sa.Integer(), primary_key=True),
            _student_fk(),
            sa.Column('item_id', sa.String(40), nullable=False),
            sa.Column('earned_at', sa.DateTime(), nullable=False),
            sa.UniqueConstraint('student_profile_id', 'item_id', name='uq_student_item'),
        )
    if 'practice_attempts' not in have:
        op.create_table(
            'practice_attempts',
            sa.Column('id', sa.Integer(), primary_key=True),
            _student_fk(),
            sa.Column('kind', sa.String(20), nullable=False, server_default='practice'),
            sa.Column('topic_id', sa.Integer(), sa.ForeignKey('topics.id', ondelete='CASCADE'), nullable=True),
            sa.Column('unit_name', sa.String(120), nullable=True),
            sa.Column('course_id', sa.Integer(), sa.ForeignKey('course_classes.id', ondelete='CASCADE'), nullable=True),
            sa.Column('score', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('total', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('passed', sa.Boolean(), nullable=False, server_default='0'),
            sa.Column('created_at', sa.DateTime(), nullable=False),
        )
        op.create_index('idx_practice_student_topic', 'practice_attempts', ['student_profile_id', 'topic_id'])
    if 'xp_ledger' not in have:
        op.create_table(
            'xp_ledger',
            sa.Column('id', sa.Integer(), primary_key=True),
            _student_fk(),
            sa.Column('amount', sa.Integer(), nullable=False),
            sa.Column('reason', sa.String(80), nullable=False),
            sa.Column('ref_type', sa.String(30), nullable=False),
            sa.Column('ref_id', sa.Integer(), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.UniqueConstraint('student_profile_id', 'ref_type', 'ref_id', name='uq_xp_source'),
        )
    if 'teacher_picks' not in have:
        op.create_table(
            'teacher_picks',
            sa.Column('id', sa.Integer(), primary_key=True),
            _student_fk(),
            sa.Column('course_id', sa.Integer(), sa.ForeignKey('course_classes.id', ondelete='CASCADE'), nullable=False),
            sa.Column('teacher_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
            sa.Column('note', sa.String(140), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False),
        )
        op.create_index('idx_teacher_picks_course', 'teacher_picks', ['course_id', 'created_at'])


def downgrade():
    have = _tables()
    for table in ('teacher_picks', 'xp_ledger', 'practice_attempts', 'student_items',
                  'avatar_profiles', 'pass_requests', 'entitlements'):
        if table in have:
            op.drop_table(table)
