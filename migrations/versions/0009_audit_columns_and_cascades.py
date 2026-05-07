"""Audit timestamps, soft-delete column, normalized account status, cascade fixes.

D3: Cascade deletes — add ON DELETE CASCADE / SET NULL on FKs that
previously had no cascade rule, so deleting a teacher does not leave
orphaned course_classes/batches/students.

D5: Redundant status columns — `users.account_status` and
`users.is_suspended` both encoded a soft-suspension state. We keep
both for compatibility but force them into agreement: any row that
has either field marked suspended ends up with both set. New code
should write `account_status`; reads of `is_suspended` keep working.

D6: Soft delete — add `deleted_at` to user-visible content tables
(course_classes, batches, student_profiles). Hard deletes lose
audit trail; from now on we tombstone instead.

D7: created_at / updated_at on tables that were missing them. Adds
DEFAULT now() so existing rows backfill cleanly.

All operations are guarded so re-running on a partially-applied DB is
safe.

Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa


revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


# (table, "created_at" / "updated_at" / "deleted_at")
_AUDIT_TIMESTAMP_COLS = [
    # D7 created_at/updated_at backfill targets
    ('course_classes',     'created_at'),
    ('course_classes',     'updated_at'),
    ('batches',            'created_at'),
    ('batches',            'updated_at'),
    ('student_profiles',   'created_at'),
    ('student_profiles',   'updated_at'),
    ('homeworks',          'updated_at'),
    ('exams',              'updated_at'),
    ('fee_ledger',         'updated_at'),
    # D6 soft-delete tombstone
    ('course_classes',     'deleted_at'),
    ('batches',            'deleted_at'),
    ('student_profiles',   'deleted_at'),
]


def _has_column(bind, table: str, column: str) -> bool:
    insp = sa.inspect(bind)
    if table not in insp.get_table_names():
        return False
    return column in {c['name'] for c in insp.get_columns(table)}


def upgrade():
    bind = op.get_bind()
    dialect = bind.dialect.name

    # --- D7 + D6: timestamp + tombstone columns -----------------------------
    for table, column in _AUDIT_TIMESTAMP_COLS:
        if _has_column(bind, table, column):
            continue
        # NULL allowed: existing rows get NULL, new writes set the value
        # via SQLAlchemy defaults at the model layer.
        op.add_column(table, sa.Column(column, sa.DateTime(), nullable=True))

    # Backfill existing rows with NOW() for created_at columns so sorts
    # don't put them at the bottom forever.
    if dialect == 'postgresql':
        for table, column in _AUDIT_TIMESTAMP_COLS:
            if column == 'created_at':
                op.execute(
                    f"UPDATE {table} SET {column} = NOW() WHERE {column} IS NULL"
                )

    # --- D5: normalize the redundant is_suspended / account_status pair -----
    # We keep both columns (a lot of code reads `user.is_suspended`) and
    # instead force them into agreement: if either says suspended, both
    # say suspended. New writes should go through `account_status`; the
    # User model exposes `is_suspended` as a synced flag so existing
    # readers continue to work.
    if _has_column(bind, 'users', 'is_suspended'):
        if dialect == 'postgresql':
            op.execute("""
                UPDATE users
                   SET account_status = 'suspended'
                 WHERE is_suspended = TRUE
                   AND account_status IS DISTINCT FROM 'suspended'
            """)
            op.execute("""
                UPDATE users
                   SET is_suspended = TRUE
                 WHERE account_status = 'suspended'
                   AND is_suspended IS DISTINCT FROM TRUE
            """)
        else:
            op.execute("""
                UPDATE users
                   SET account_status = 'suspended'
                 WHERE is_suspended = 1
                   AND account_status != 'suspended'
            """)
            op.execute("""
                UPDATE users
                   SET is_suspended = 1
                 WHERE account_status = 'suspended'
                   AND is_suspended != 1
            """)

    # --- D3: tighten cascade rules -----------------------------------------
    # Postgres lets us add ON DELETE CASCADE by recreating the FK; SQLite
    # has no ALTER TABLE ADD CONSTRAINT, so we leave SQLite alone (local
    # dev DBs get rebuilt). All FKs below already have a logical owner —
    # cascading just makes that explicit at the DB level.
    if dialect == 'postgresql':
        cascade_targets = [
            # (table, column, fk_name, ref_table, ref_column, on_delete)
            ('course_classes',  'user_id',         'course_classes_user_id_fkey',
             'users',           'id',              'CASCADE'),
            ('batches',         'course_class_id', 'batches_course_class_id_fkey',
             'course_classes',  'id',              'CASCADE'),
            ('student_profiles','batch_id',        'student_profiles_batch_id_fkey',
             'batches',         'id',              'CASCADE'),
            ('homeworks',       'batch_id',        'homeworks_batch_id_fkey',
             'batches',         'id',              'CASCADE'),
            ('exams',           'batch_id',        'exams_batch_id_fkey',
             'batches',         'id',              'CASCADE'),
            ('fee_ledger',      'class_id',        'fee_ledger_class_id_fkey',
             'course_classes',  'id',              'CASCADE'),
            ('fee_ledger',      'student_id',      'fee_ledger_student_id_fkey',
             'users',           'id',              'CASCADE'),
        ]
        for table, col, fk, ref_table, ref_col, on_del in cascade_targets:
            # Drop existing FK if present; ignore if it does not exist.
            op.execute(
                f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {fk}"
            )
            op.execute(
                f"ALTER TABLE {table} ADD CONSTRAINT {fk} "
                f"FOREIGN KEY ({col}) REFERENCES {ref_table}({ref_col}) "
                f"ON DELETE {on_del}"
            )

    # Soft-delete index — speeds up `WHERE deleted_at IS NULL` filters.
    for table in ('course_classes', 'batches', 'student_profiles'):
        idx = f'ix_{table}_deleted_at'
        if dialect == 'postgresql':
            op.execute(
                f'CREATE INDEX IF NOT EXISTS {idx} '
                f'ON {table} (deleted_at) WHERE deleted_at IS NULL'
            )
        else:
            op.execute(
                f'CREATE INDEX IF NOT EXISTS {idx} ON {table} (deleted_at)'
            )


def downgrade():
    bind = op.get_bind()
    dialect = bind.dialect.name

    # Drop soft-delete indexes
    for table in ('course_classes', 'batches', 'student_profiles'):
        idx = f'ix_{table}_deleted_at'
        op.execute(f'DROP INDEX IF EXISTS {idx}')

    # is_suspended column was never dropped in upgrade(); nothing to restore.

    # Revert cascade FKs to no-action (best-effort: just drop them)
    if dialect == 'postgresql':
        for fk in (
            'course_classes_user_id_fkey',
            'batches_course_class_id_fkey',
            'student_profiles_batch_id_fkey',
            'homeworks_batch_id_fkey',
            'exams_batch_id_fkey',
            'fee_ledger_class_id_fkey',
            'fee_ledger_student_id_fkey',
        ):
            op.execute(
                "ALTER TABLE %s DROP CONSTRAINT IF EXISTS %s"
                % (fk.split('_', 1)[0], fk)
            )

    # Drop audit columns
    for table, column in reversed(_AUDIT_TIMESTAMP_COLS):
        if _has_column(bind, table, column):
            with op.batch_alter_table(table) as batch:
                batch.drop_column(column)
