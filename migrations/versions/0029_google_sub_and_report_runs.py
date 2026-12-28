"""Google account id and the monthly report lock on users.

Revision ID: 0029_google_sub_report_runs
Revises: 0028_phone_otp_columns
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa


revision = '0029_google_sub_report_runs'
down_revision = '0028_phone_otp_columns'
branch_labels = None
depends_on = None

COLUMNS = {'google_sub': sa.String(length=64), 'reports_running_since': sa.DateTime()}
INDEX = 'uq_users_google_sub'


def upgrade():
    insp = sa.inspect(op.get_bind())
    existing = {c['name'] for c in insp.get_columns('users')}
    for name, kind in COLUMNS.items():
        if name not in existing:
            op.add_column('users', sa.Column(name, kind, nullable=True))
    if INDEX not in {i['name'] for i in insp.get_indexes('users')}:
        op.create_index(INDEX, 'users', ['google_sub'], unique=True)


def downgrade():
    op.drop_index(INDEX, table_name='users')
    for name in COLUMNS:
        op.drop_column('users', name)
