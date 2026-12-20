"""Fee reminder schedule: due date, reminder count, last reminded.

Revision ID: 0026_fee_reminder_schedule
Revises: 0025_absorb_schema_guards
Create Date: 2026-12-20

Overdue-fee reminders now go out on days 3, 7 and 14 after the due date,
then stop (audit point 6). Existing fees keep a NULL due_date and count from
created_at.
"""
from alembic import op
import sqlalchemy as sa


revision = '0026_fee_reminder_schedule'
down_revision = '0025_absorb_schema_guards'
branch_labels = None
depends_on = None


def upgrade():
    insp = sa.inspect(op.get_bind())
    cols = {c['name'] for c in insp.get_columns('fee_ledger')}
    with op.batch_alter_table('fee_ledger') as batch:
        if 'due_date' not in cols:
            batch.add_column(sa.Column('due_date', sa.Date(), nullable=True))
        if 'reminder_count' not in cols:
            batch.add_column(sa.Column('reminder_count', sa.Integer(), nullable=False, server_default='0'))
        if 'last_reminded_at' not in cols:
            batch.add_column(sa.Column('last_reminded_at', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('fee_ledger') as batch:
        batch.drop_column('last_reminded_at')
        batch.drop_column('reminder_count')
        batch.drop_column('due_date')
