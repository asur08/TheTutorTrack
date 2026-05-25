"""Add date_of_birth to student_profiles

Revision ID: ea1ba50779c3
Revises: 0013
Create Date: 2026-05-25 14:01:25.502169

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'ea1ba50779c3'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade():
    # Guard: skip if columns already exist (idempotent)
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing = [c["name"] for c in inspector.get_columns("student_profiles")]

    if "date_of_birth" not in existing:
        op.add_column(
            "student_profiles",
            sa.Column("date_of_birth", sa.Date(), nullable=True)
        )


def downgrade():
    # Guard: skip if column does not exist
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing = [c["name"] for c in inspector.get_columns("student_profiles")]

    if "date_of_birth" in existing:
        op.drop_column("student_profiles", "date_of_birth")
