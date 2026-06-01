"""Add teacher_id to users table

Revision ID: 0004
Revises: 0003
Create Date: 2026-04-27
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = Inspector.from_engine(bind)
    columns = [c['name'] for c in inspector.get_columns('users')]
    if 'teacher_id' not in columns:
        op.add_column('users', sa.Column('teacher_id', sa.String(20), nullable=True))
        op.create_index('ix_users_teacher_id', 'users', ['teacher_id'], unique=True)


def downgrade():
    bind = op.get_bind()
    inspector = Inspector.from_engine(bind)
    columns = [c['name'] for c in inspector.get_columns('users')]
    if 'teacher_id' in columns:
        op.drop_index('ix_users_teacher_id', table_name='users')
        op.drop_column('users', 'teacher_id')
