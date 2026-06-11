"""Fix FK type mismatches: String(36) -> Integer for users.id references.

Revision ID: 0013
Revises: 0012
Create Date: 2026-05-18
"""

from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

# Columns that were db.String(36) but reference users.id (Integer PK)
FK_FIXES = [
    ("users", "linked_teacher_id", "users.id", None),
    ("teacher_codes", "teacher_id", "users.id", "CASCADE"),
    ("fee_ledger", "student_id", "users.id", None),
    ("course_classes", "user_id", "users.id", None),
    ("class_schedule", "teacher_id", "users.id", "CASCADE"),
    ("dashboard_batches", "teacher_id", "users.id", "CASCADE"),
]


def upgrade():
    conn = op.get_bind()
    dialect = conn.dialect.name
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())

    for table, column, ref_table, ondelete in FK_FIXES:
        # 0019 chain repair: guard-created columns (e.g. users.linked_teacher_id)
        # don't exist on a fresh database at this point — 0019 adds them with
        # the correct Integer type, so skipping here is safe.
        if table not in tables or column not in {
            c['name'] for c in inspector.get_columns(table)
        }:
            continue
        # SQLite: use batch mode (recreates table)
        if dialect == "sqlite":
            with op.batch_alter_table(table) as batch_op:
                batch_op.alter_column(
                    column,
                    existing_type=sa.String(36),
                    type_=sa.Integer(),
                    existing_nullable=True,
                    postgresql_using=f"{column}::integer",
                )
        else:
            # PostgreSQL / MySQL: drop FK, alter column, re-add FK
            # Find and drop existing FK constraint
            op.execute(
                sa.text(
                    f"ALTER TABLE {table} "
                    f"ALTER COLUMN {column} TYPE INTEGER "
                    f"USING {column}::integer"
                )
            )


def downgrade():
    conn = op.get_bind()
    dialect = conn.dialect.name

    for table, column, ref_table, ondelete in FK_FIXES:
        if dialect == "sqlite":
            with op.batch_alter_table(table) as batch_op:
                batch_op.alter_column(
                    column,
                    existing_type=sa.Integer(),
                    type_=sa.String(36),
                    existing_nullable=True,
                )
        else:
            op.execute(
                sa.text(
                    f"ALTER TABLE {table} "
                    f"ALTER COLUMN {column} TYPE VARCHAR(36) "
                    f"USING {column}::varchar"
                )
            )
