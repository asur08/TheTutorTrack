"""add_missing_columns_to_students

Revision ID: 0002
Revises: 0001
Create Date: 2026-04-27 18:00:00.000000

Idempotent migration — safe to run against both a fresh database (where
db.create_all already added the columns) and against Render's existing
PostgreSQL instance (where only the original columns exist).
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if 'students' not in inspector.get_table_names():
        return

    existing = {c['name'] for c in inspector.get_columns('students')}

    if 'roll_number' not in existing:
        op.add_column('students', sa.Column('roll_number', sa.String(50), nullable=True))

    if 'parent_phone' not in existing:
        op.add_column('students', sa.Column('parent_phone', sa.String(20), nullable=True))

    if 'fee_status' not in existing:
        op.add_column('students', sa.Column('fee_status', sa.Boolean(), nullable=True,
                                            server_default=sa.text('FALSE')))


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if 'students' not in inspector.get_table_names():
        return

    existing = {c['name'] for c in inspector.get_columns('students')}

    if 'fee_status' in existing:
        op.drop_column('students', 'fee_status')

    if 'parent_phone' in existing:
        op.drop_column('students', 'parent_phone')

    if 'roll_number' in existing:
        op.drop_column('students', 'roll_number')
