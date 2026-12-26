"""Separate columns for the phone verification code.

Revision ID: 0028_phone_otp_columns
Revises: 0027_whatsapp_parent_chat_states
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa


revision = '0028_phone_otp_columns'
down_revision = '0027_whatsapp_parent_chat_states'
branch_labels = None
depends_on = None

COLUMNS = {'phone_otp_hash': sa.String(length=64), 'phone_otp_expiry': sa.DateTime()}


def upgrade():
    existing = {c['name'] for c in sa.inspect(op.get_bind()).get_columns('users')}
    for name, kind in COLUMNS.items():
        if name not in existing:
            op.add_column('users', sa.Column(name, kind, nullable=True))


def downgrade():
    for name in COLUMNS:
        op.drop_column('users', name)
