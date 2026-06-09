"""Add hot-path indexes and fee_ledger uniqueness.

D2 fix: most FKs in Postgres do NOT auto-index. Queries that filter by
batch_id, student_profile_id, etc. did sequential scans as data grew.
This migration adds indexes on the columns we filter on most often.

D4 fix: unique constraint on (student_id, class_id, month_year) for
fee_ledger so duplicate fee rows for the same student/month cannot be
created by a double-submit or a race.

All operations are idempotent (`IF NOT EXISTS`) so re-running this
migration on a partially-applied database does not fail.

Revision ID: 0008
Revises: 0007
Create Date: 2026-05-06
"""
from alembic import op


revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


# (table, column[, name]) — name auto-generated when omitted.
_INDEXES = [
    ('batches', 'course_class_id'),
    ('student_profiles', 'batch_id'),
    ('student_profiles', 'parent_id'),
    ('homeworks', 'batch_id'),
    ('homework_statuses', 'homework_id'),
    ('homework_statuses', 'student_id'),

    ('exams', 'batch_id'),
    ('exam_sections', 'exam_id'),
    ('scores', 'exam_id'),
    ('scores', 'student_id'),
    ('attendance', 'student_id'),
    ('attendance', 'session_id'),
    ('class_sessions', 'batch_id'),

    ('enrollments', 'student_id'),
    ('enrollments', 'class_id'),
    ('topics', 'course_id'),

    ('quizzes', 'topic_id'),
    ('quiz_attempts', 'quiz_id'),
    ('quiz_attempts', 'student_id'),
    ('fee_ledger', 'class_id'),
    ('test_records', 'student_id'),
]



def _index_name(table: str, column: str) -> str:
    return f'ix_{table}_{column}'


def upgrade():
    bind = op.get_bind()
    dialect = bind.dialect.name
    from sqlalchemy import inspect
    insp = inspect(bind)
    existing_tables = set(insp.get_table_names())

    for table, column in _INDEXES:
        if table not in existing_tables:
            continue
        idx = _index_name(table, column)
        if dialect == 'postgresql':
            op.execute(f'CREATE INDEX IF NOT EXISTS {idx} ON {table} ({column})')
        else:
            # SQLite path (local dev).
            op.execute(f'CREATE INDEX IF NOT EXISTS {idx} ON {table} ({column})')

    # D4: unique fee row per (student, class, month). Backfill-safe: if dup
    # rows already exist, the constraint creation will fail loudly — fix
    # the data first rather than silently dropping rows.
    if dialect == 'postgresql':
        op.execute(
            "DO $$ BEGIN "
            "IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_student_class_month') THEN "
            "ALTER TABLE fee_ledger ADD CONSTRAINT uq_student_class_month "
            "UNIQUE (student_id, class_id, month_year); "
            "END IF; END $$;"
        )
    else:
        # SQLite cannot ADD CONSTRAINT after table create. The unique
        # behaviour is enforced at the model layer via UniqueConstraint;
        # local dev databases will be rebuilt periodically anyway.
        pass


def downgrade():
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == 'postgresql':
        op.execute(
            "ALTER TABLE fee_ledger DROP CONSTRAINT IF EXISTS uq_student_class_month"
        )

    from sqlalchemy import inspect
    insp = inspect(bind)
    existing_tables = set(insp.get_table_names())

    for table, column in _INDEXES:
        if table not in existing_tables:
            continue
        idx = _index_name(table, column)
        op.execute(f'DROP INDEX IF EXISTS {idx}')
