"""Add Exception-Based Attendance Engine

Revision ID: 0005
Revises: 0004
Create Date: 2026-04-28
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = Inspector.from_engine(bind)
    tables = inspector.get_table_names()

    if 'class_sessions' not in tables:
        op.create_table(
            'class_sessions',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('batch_id', sa.Integer, sa.ForeignKey('batches.id'), nullable=False),
            sa.Column('date', sa.Date, nullable=False),
            sa.Column('label', sa.String(200), nullable=True),
        )

    if 'attendance' not in tables:
        op.create_table(
            'attendance',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('session_id', sa.Integer, sa.ForeignKey('class_sessions.id'), nullable=False),
            sa.Column('student_id', sa.Integer, sa.ForeignKey('student_profiles.id'), nullable=False),
            sa.Column('is_present', sa.Boolean, nullable=False, server_default='1'),
            sa.UniqueConstraint('session_id', 'student_id', name='uq_session_student'),
        )


def downgrade():
    bind = op.get_bind()
    inspector = Inspector.from_engine(bind)
    tables = inspector.get_table_names()
    if 'attendance' in tables:
        op.drop_table('attendance')
    if 'class_sessions' in tables:
        op.drop_table('class_sessions')
