"""Fix class_schedule UUID columns to integer to match batches.id and users.id PKs.

Production DB had id/batch_id/teacher_id as UUID type due to a migration
inconsistency. This caused 'DatatypeMismatch' errors when inserting rows.
Table was empty so no data migration needed.

Revision ID: 0014
Revises: ea1ba50779c3
Create Date: 2026-06-02
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector


revision = "0014"
down_revision = "ea1ba50779c3"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    dialect = conn.dialect.name
    inspector = Inspector.from_engine(conn)

    # Only act if table exists
    if "class_schedule" not in inspector.get_table_names():
        return

    # Check current type of id column
    cols = {c["name"]: c for c in inspector.get_columns("class_schedule")}
    id_type = str(cols.get("id", {}).get("type", "")).lower()

    # If already integer, nothing to do
    if "int" in id_type:
        return

    if dialect == "sqlite":
        # SQLite: batch alter (recreate table)
        with op.batch_alter_table("class_schedule") as batch_op:
            batch_op.alter_column("id", existing_type=sa.String(36), type_=sa.Integer())
            batch_op.alter_column("batch_id", existing_type=sa.String(36), type_=sa.Integer())
            batch_op.alter_column("teacher_id", existing_type=sa.String(36), type_=sa.Integer())
    else:
        # PostgreSQL: drop defaults + constraints, alter types, re-add
        op.execute(sa.text("ALTER TABLE class_schedule DROP CONSTRAINT IF EXISTS class_schedule_pkey CASCADE"))
        op.execute(sa.text("ALTER TABLE class_schedule DROP CONSTRAINT IF EXISTS class_schedule_batch_id_fkey"))
        op.execute(sa.text("ALTER TABLE class_schedule DROP CONSTRAINT IF EXISTS class_schedule_teacher_id_fkey"))
        op.execute(sa.text("ALTER TABLE class_schedule ALTER COLUMN id DROP DEFAULT"))
        op.execute(sa.text("ALTER TABLE class_schedule ALTER COLUMN batch_id DROP DEFAULT"))
        op.execute(sa.text("ALTER TABLE class_schedule ALTER COLUMN teacher_id DROP DEFAULT"))
        op.execute(sa.text("ALTER TABLE class_schedule ALTER COLUMN id TYPE integer USING NULL"))
        op.execute(sa.text("ALTER TABLE class_schedule ALTER COLUMN batch_id TYPE integer USING NULL"))
        op.execute(sa.text("ALTER TABLE class_schedule ALTER COLUMN teacher_id TYPE integer USING NULL"))
        op.execute(sa.text("CREATE SEQUENCE IF NOT EXISTS class_schedule_id_seq"))
        op.execute(sa.text("ALTER TABLE class_schedule ALTER COLUMN id SET DEFAULT nextval('class_schedule_id_seq')"))
        op.execute(sa.text("ALTER SEQUENCE class_schedule_id_seq OWNED BY class_schedule.id"))
        op.execute(sa.text("ALTER TABLE class_schedule ADD CONSTRAINT class_schedule_pkey PRIMARY KEY (id)"))
        op.execute(sa.text("ALTER TABLE class_schedule ADD CONSTRAINT class_schedule_batch_id_fkey FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE CASCADE"))
        op.execute(sa.text("ALTER TABLE class_schedule ADD CONSTRAINT class_schedule_teacher_id_fkey FOREIGN KEY (teacher_id) REFERENCES users(id) ON DELETE CASCADE"))


def downgrade():
    # Not reversible safely — UUID default would need gen_random_uuid()
    # which is only available with pgcrypto extension. Skip downgrade.
    pass
