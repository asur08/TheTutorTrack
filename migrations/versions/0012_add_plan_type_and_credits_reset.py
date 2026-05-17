"""Add plan_type and credits_reset_at columns to users table.

Revision ID: 0012
Revises: 0011
Create Date: 2026-05-17
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers
revision = "0012"
down_revision = "1a083665952a"
branch_labels = None
depends_on = None


def upgrade():
    # Guard: skip if columns already exist (idempotent)
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing = [c["name"] for c in inspector.get_columns("users")]

    if "plan_type" not in existing:
        op.add_column(
            "users",
            sa.Column(
                "plan_type",
                sa.String(20),
                nullable=False,
                server_default="starter",
            ),
        )

    if "credits_reset_at" not in existing:
        op.add_column(
            "users",
            sa.Column("credits_reset_at", sa.DateTime(), nullable=True),
        )


def downgrade():
    op.drop_column("users", "credits_reset_at")
    op.drop_column("users", "plan_type")
