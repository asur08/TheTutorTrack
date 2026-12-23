"""Saved background jobs (plan B4).

Revision ID: 0028_background_jobs
Revises: 0027_whatsapp_parent_chat_states
Create Date: 2026-12-23

WhatsApp messages, fee reminders and monthly reports waited only in memory,
so every deploy or restart dropped the queued ones without a trace. Each job
is now saved first and retried if it fails.
"""
from alembic import op
import sqlalchemy as sa


revision = '0028_background_jobs'
down_revision = '0027_whatsapp_parent_chat_states'
branch_labels = None
depends_on = None


def upgrade():
    if 'background_jobs' in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        'background_jobs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('func', sa.String(length=200), nullable=False),
        sa.Column('args', sa.JSON(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('last_error', sa.String(length=500), nullable=True),
        sa.Column('run_after', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_background_jobs_status', 'background_jobs', ['status'])


def downgrade():
    op.drop_index('ix_background_jobs_status', table_name='background_jobs')
    op.drop_table('background_jobs')
