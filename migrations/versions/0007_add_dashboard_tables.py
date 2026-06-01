"""Add dashboard-related tables missing from previous migrations

Revision ID: 0007
Revises: 0006
Create Date: 2026-05-02
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = Inspector.from_engine(bind)
    existing = inspector.get_table_names()

    if 'exam_sections' not in existing:
        op.create_table(
            'exam_sections',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('exam_id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(200), nullable=False),
            sa.Column('total_marks', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['exam_id'], ['exams.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'dashboard_batches' not in existing:
        op.create_table(
            'dashboard_batches',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('teacher_id', sa.Integer(), nullable=False),
            sa.Column('batch_name', sa.String(255), nullable=False),
            sa.Column('subject', sa.String(255), nullable=False),
            sa.ForeignKeyConstraint(['teacher_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'syllabus_topics' not in existing:
        op.create_table(
            'syllabus_topics',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('batch_id', sa.Integer(), nullable=False),
            sa.Column('topic_name', sa.String(255), nullable=False),
            sa.Column('status', sa.String(50), nullable=False, server_default='pending'),
            sa.Column('planned_hours', sa.Float(), nullable=False, server_default='0'),
            sa.Column('taught_hours', sa.Float(), nullable=False, server_default='0'),
            sa.Column('order_index', sa.Integer(), nullable=False, server_default='0'),
            sa.ForeignKeyConstraint(['batch_id'], ['dashboard_batches.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'test_scores' not in existing:
        op.create_table(
            'test_scores',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('batch_id', sa.Integer(), nullable=False),
            sa.Column('student_name', sa.String(255), nullable=False),
            sa.Column('score', sa.Float(), nullable=False),
            sa.Column('test_date', sa.Date(), nullable=False),
            sa.ForeignKeyConstraint(['batch_id'], ['dashboard_batches.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'student_roster' not in existing:
        op.create_table(
            'student_roster',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('student_id', sa.Integer(), nullable=False),
            sa.Column('teacher_id', sa.Integer(), nullable=False),
            sa.Column('status', sa.String(50), server_default='Unassigned'),
            sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['teacher_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'teacher_codes' not in existing:
        op.create_table(
            'teacher_codes',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('teacher_id', sa.Integer(), nullable=False),
            sa.Column('code', sa.String(6), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['teacher_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('code'),
        )

    if 'curriculum_master' not in existing:
        op.create_table(
            'curriculum_master',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('subject', sa.String(100), nullable=False),
            sa.Column('class_level', sa.Integer(), nullable=False),
            sa.Column('chapter_name', sa.String(255), nullable=False),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'class_schedule' not in existing:
        op.create_table(
            'class_schedule',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('batch_id', sa.Integer(), nullable=False),
            sa.Column('teacher_id', sa.Integer(), nullable=False),
            sa.Column('title', sa.String(255), nullable=False),
            sa.Column('start_time', sa.DateTime(), nullable=False),
            sa.Column('end_time', sa.DateTime(), nullable=False),
            sa.Column('is_recurring', sa.Boolean(), server_default='false'),
            sa.Column('recurrence_pattern', sa.JSON(), nullable=True),
            sa.ForeignKeyConstraint(['batch_id'], ['batches.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['teacher_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'student_posts' not in existing:
        op.create_table(
            'student_posts',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('batch_id', sa.Integer(), nullable=False),
            sa.Column('student_id', sa.Integer(), nullable=False),
            sa.Column('content', sa.Text(), nullable=False),
            sa.Column('status', sa.String(50), server_default='Pending'),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['batch_id'], ['batches.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['student_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )


def downgrade():
    bind = op.get_bind()
    inspector = Inspector.from_engine(bind)
    existing = inspector.get_table_names()

    if 'student_posts' in existing:
        op.drop_table('student_posts')
    if 'class_schedule' in existing:
        op.drop_table('class_schedule')
    if 'curriculum_master' in existing:
        op.drop_table('curriculum_master')
    if 'teacher_codes' in existing:
        op.drop_table('teacher_codes')
    if 'student_roster' in existing:
        op.drop_table('student_roster')
    if 'test_scores' in existing:
        op.drop_table('test_scores')
    if 'syllabus_topics' in existing:
        op.drop_table('syllabus_topics')
    if 'dashboard_batches' in existing:
        op.drop_table('dashboard_batches')
    if 'exam_sections' in existing:
        op.drop_table('exam_sections')
