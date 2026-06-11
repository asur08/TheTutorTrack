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

    # 0019 chain repair: study_resources is created by runtime guards, not by
    # any earlier migration, so fresh databases reach 0010 without it. Skip
    # tables that don't exist — 0019 creates them with file_hash included.
    tables = set(inspector.get_table_names())

    for table in ('study_resources', 'homeworks'):
        if table not in tables:
            continue
        columns = [c['name'] for c in inspector.get_columns(table)]
        if 'file_hash' not in columns:
            with op.batch_alter_table(table, schema=None) as batch_op:
                batch_op.add_column(
                    sa.Column('file_hash', sa.String(length=128), nullable=True))


def downgrade():
    # NOTE: This migration is intended to be forward-only in production.
    # Downgrades can reintroduce crashes when runtime expects `StudyResource.file_hash`.
    # Keep downgrade as a no-op to prevent schema drift.
    pass
