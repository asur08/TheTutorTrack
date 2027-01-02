"""One grant per paid order, one referrer per teacher, one account per number.

Revision ID: 0036_unique_grants
Revises: 0035_google_sub_report_runs
Create Date: 2027-01-02
"""
from alembic import op
import sqlalchemy as sa


revision = '0036_unique_grants'
down_revision = '0035_google_sub_report_runs'
branch_labels = None
depends_on = None

PAID = sa.text("action = 'payment_fulfilled'")


def _unique_on(insp, table, column):
    """True if the database already keeps this column unique."""
    return any(i['unique'] and i['column_names'] == [column] for i in insp.get_indexes(table)) or any(
        c['column_names'] == [column] for c in insp.get_unique_constraints(table))


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # A repeated row says nothing new: keep the first of each.
    bind.execute(sa.text(
        "DELETE FROM audit_logs WHERE action = 'payment_fulfilled' AND id NOT IN "
        "(SELECT MIN(id) FROM audit_logs WHERE action = 'payment_fulfilled' GROUP BY details)"))
    bind.execute(sa.text(
        "DELETE FROM teacher_referrals WHERE id NOT IN "
        "(SELECT MIN(id) FROM teacher_referrals GROUP BY referee_id)"))

    if 'uq_audit_payment_fulfilled' not in {i['name'] for i in insp.get_indexes('audit_logs')}:
        op.create_index('uq_audit_payment_fulfilled', 'audit_logs', ['details'], unique=True,
                        sqlite_where=PAID, postgresql_where=PAID)
    if not _unique_on(insp, 'teacher_referrals', 'referee_id'):
        if 'idx_teacher_referrals_referee' in {i['name'] for i in insp.get_indexes('teacher_referrals')}:
            op.drop_index('idx_teacher_referrals_referee', table_name='teacher_referrals')
        op.create_index('idx_teacher_referrals_referee', 'teacher_referrals', ['referee_id'], unique=True)

    # These stop with an error if two accounts share a value, so that a person
    # decides which one keeps it.
    for column in ('phone_number', 'student_code', 'uuid'):
        if not _unique_on(insp, 'users', column):
            op.create_index(f'uq_users_{column}', 'users', [column], unique=True)


def downgrade():
    insp = sa.inspect(op.get_bind())
    names = {i['name'] for i in insp.get_indexes('users')}
    for column in ('phone_number', 'student_code', 'uuid'):
        if f'uq_users_{column}' in names:
            op.drop_index(f'uq_users_{column}', table_name='users')
    op.drop_index('idx_teacher_referrals_referee', table_name='teacher_referrals')
    op.create_index('idx_teacher_referrals_referee', 'teacher_referrals', ['referee_id'])
    op.drop_index('uq_audit_payment_fulfilled', table_name='audit_logs')
