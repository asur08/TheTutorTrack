"""Add file_hash columns to study_resources and homeworks

Revision ID: 0010
Revises: 0009
Create Date: 2026-05-15 17:15:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade():
    # Use inspector to check for column existence for cross-DB compatibility (SQLite vs Postgres)
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    # Check study_resources
    columns = [c['name'] for c in inspector.get_columns('study_resources')]
    if 'file_hash' not in columns:
        with op.batch_alter_table('study_resources', schema=None) as batch_op:
            batch_op.add_column(
                sa.Column('file_hash', sa.String(length=128), nullable=True))

    # Check homeworks
    columns = [c['name'] for c in inspector.get_columns('homeworks')]
    if 'file_hash' not in columns:
        with op.batch_alter_table('homeworks', schema=None) as batch_op:
            batch_op.add_column(
                sa.Column('file_hash', sa.String(length=128), nullable=True))


def downgrade():
    # NOTE: This migration is intended to be forward-only in production.
    # Downgrades can reintroduce crashes when runtime expects `StudyResource.file_hash`.
    # Keep downgrade as a no-op to prevent schema drift.
    pass
