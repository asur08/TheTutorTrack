"""Ensure StudyResource.file_hash exists.

Production crash fix:
- Deleting classes triggered cascade deletes that touched `study_resources.file_hash`.
- Some DBs were missing `study_resources.file_hash`, causing
  UndefinedColumn: column study_resources.file_hash does not exist.

This migration is intentionally idempotent and only adds the column if missing.

Revision ID: 0011
Revises: 0010
"""

from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # 0019 chain repair: skip when the guard-created table doesn't exist yet
    # on a fresh database — 0019 creates it with file_hash included.
    if 'study_resources' not in inspector.get_table_names():
        return

    columns = [c['name'] for c in inspector.get_columns('study_resources')]

    if 'file_hash' not in columns:
        with op.batch_alter_table('study_resources', schema=None) as batch_op:
            batch_op.add_column(
                sa.Column('file_hash', sa.String(length=128), nullable=True))


def downgrade():
    # Forward-only safety: do not drop columns in production.
    pass
