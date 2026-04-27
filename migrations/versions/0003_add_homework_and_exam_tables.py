"""Add Homework and Exam Scoring engines

Revision ID: 0003
Revises: 0002
Create Date: 2026-04-27
"""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = inspector.get_table_names()

    if 'homeworks' not in existing_tables:
        op.create_table(
            'homeworks',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('batch_id', sa.Integer(), nullable=False),
            sa.Column('title', sa.String(200), nullable=False),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('due_date', sa.Date(), nullable=False),
            sa.ForeignKeyConstraint(['batch_id'], ['batches.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'homework_statuses' not in existing_tables:
        op.create_table(
            'homework_statuses',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('homework_id', sa.Integer(), nullable=False),
            sa.Column('student_id', sa.Integer(), nullable=False),
            sa.Column('is_completed', sa.Boolean(), nullable=False, server_default='false'),
            sa.ForeignKeyConstraint(['homework_id'], ['homeworks.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['student_id'], ['student_profiles.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('homework_id', 'student_id', name='uq_homework_student'),
        )

    if 'exams' not in existing_tables:
        op.create_table(
            'exams',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('batch_id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(200), nullable=False),
            sa.Column('date', sa.Date(), nullable=False),
            sa.Column('total_marks', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['batch_id'], ['batches.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'scores' not in existing_tables:
        op.create_table(
            'scores',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('exam_id', sa.Integer(), nullable=False),
            sa.Column('student_id', sa.Integer(), nullable=False),
            sa.Column('marks_obtained', sa.Float(), nullable=False),
            sa.ForeignKeyConstraint(['exam_id'], ['exams.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['student_id'], ['student_profiles.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('exam_id', 'student_id', name='uq_exam_student'),
        )


def downgrade():
    op.drop_table('scores')
    op.drop_table('exams')
    op.drop_table('homework_statuses')
    op.drop_table('homeworks')
