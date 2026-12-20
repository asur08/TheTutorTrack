"""Absorb the boot-time schema guards into a migration.

Revision ID: 0025_absorb_schema_guards
Revises: 0024_fee_reconciliation_columns
Create Date: 2026-12-20

app/schema_guards.py used to inspect and patch the schema on every app
start (~11 checks). This migration makes the same changes once, through the
migration's own connection, and every statement checks first, so it is safe
on databases the guards already patched. After it runs, the app skips the
guards at start-up (audit point 19).
"""
from alembic import op
from flask import current_app


revision = '0025_absorb_schema_guards'
down_revision = '0024_fee_reconciliation_columns'
branch_labels = None
depends_on = None


def upgrade():
    from app.schema_guards import run_guards_in_migration

    run_guards_in_migration(current_app._get_current_object(), op.get_bind())


def downgrade():
    # Nothing to undo: the columns were already expected by the models.
    pass
