"""WhatsApp parent chat state table.

Revision ID: 0027_whatsapp_parent_chat_states
Revises: 0026_fee_reminder_schedule
Create Date: 2026-12-20

Where each parent is in the WhatsApp concierge chat used to live in one
server process's memory; there are 3 processes, so a reply could land on one
that had no record of the conversation (audit point 12).
"""
from alembic import op
import sqlalchemy as sa


revision = '0027_whatsapp_parent_chat_states'
down_revision = '0026_fee_reminder_schedule'
branch_labels = None
depends_on = None


def upgrade():
    if 'whatsapp_parent_chat_states' in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        'whatsapp_parent_chat_states',
        sa.Column('wa_id', sa.String(length=32), nullable=False),
        sa.Column('state', sa.String(length=40), nullable=False),
        sa.Column('active_student_id', sa.Integer(), nullable=True),
        sa.Column('updated_at', sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint('wa_id'),
    )


def downgrade():
    op.drop_table('whatsapp_parent_chat_states')
