"""New teachers no longer wait for an admin's approval (Jan 2027).

Teachers still marked as waiting are let in, unless their account was
suspended or deleted, and new rows default to approved at the database too
(the first schema defaulted to false, though the app always set true).

Revision ID: 0033_teachers_need_no_approval
Revises: 0032_phone_last10
Create Date: 2027-01-01
"""
from alembic import op
import sqlalchemy as sa


revision = '0033_teachers_need_no_approval'
down_revision = '0032_phone_last10'
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        sa.text(
            "UPDATE users SET is_approved = :yes "
            "WHERE role = 'teacher' AND (is_approved IS NULL OR is_approved = :no) "
            "AND (is_suspended IS NULL OR is_suspended = :no) "
            "AND (account_status IS NULL OR account_status NOT IN ('deleted', 'suspended'))"
        ).bindparams(yes=True, no=False)
    )
    with op.batch_alter_table('users') as batch:
        batch.alter_column('is_approved', existing_type=sa.Boolean(), server_default=sa.true())


def downgrade():
    with op.batch_alter_table('users') as batch:
        batch.alter_column('is_approved', existing_type=sa.Boolean(), server_default=sa.false())
