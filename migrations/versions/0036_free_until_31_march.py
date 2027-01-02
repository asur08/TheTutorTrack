"""Teachers already here are free until 31 March 2027 (Anand, Jan 2 2027).

Their accounts carried a 30-day trial. Accounts that have paid (is_trial is
false) are left alone, and no date is ever moved earlier.

Revision ID: 0036_free_until_31_march
Revises: 0035_google_sub_report_runs
Create Date: 2027-01-02
"""
import datetime

from alembic import op
import sqlalchemy as sa


revision = '0036_free_until_31_march'
down_revision = '0035_google_sub_report_runs'
branch_labels = None
depends_on = None

FREE_UNTIL = datetime.datetime(2027, 3, 31, 18, 29, 59)  # end of 31 March in India, in UTC
TRIALS_START = datetime.datetime(2027, 2, 28, 18, 30)  # start of 1 March in India, in UTC


def upgrade():
    users = sa.table('users', sa.column('role', sa.String), sa.column('is_trial', sa.Boolean),
                     sa.column('trial_ends_at', sa.DateTime), sa.column('created_at', sa.DateTime))
    op.execute(
        users.update()
        .where(users.c.role == 'teacher')
        .where(sa.or_(users.c.is_trial.is_(None), users.c.is_trial == sa.true()))
        .where(sa.or_(users.c.created_at.is_(None), users.c.created_at < TRIALS_START))
        .where(sa.or_(users.c.trial_ends_at.is_(None), users.c.trial_ends_at < FREE_UNTIL))
        .values(trial_ends_at=FREE_UNTIL, is_trial=sa.true())
    )


def downgrade():
    pass  # the old dates are not kept
