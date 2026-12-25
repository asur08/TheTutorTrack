"""Stored, indexed last 10 digits of phone numbers (plan F7).

Revision ID: 0030_phone_last10
Revises: 0029_foreign_key_indexes
Create Date: 2026-12-23

Phone sign-in and the parent lookup read every account and compared digits
one by one. They now look up these indexed columns instead.
"""
import re

from alembic import op
import sqlalchemy as sa


revision = '0030_phone_last10'
down_revision = '0029_foreign_key_indexes'
branch_labels = None
depends_on = None

TARGETS = [
    ('users', 'phone_number', 'phone_last10'),
    ('student_profiles', 'parent_phone', 'parent_phone_last10'),
    ('students', 'parent_phone', 'parent_phone_last10'),
]


def _last10(value):
    digits = re.sub(r'[^0-9]', '', value or '')
    return digits[-10:] if len(digits) >= 10 else None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())
    for table, source, target in TARGETS:
        if table not in tables:
            continue
        columns = {c['name'] for c in insp.get_columns(table)}
        if source not in columns:
            continue
        if target not in columns:
            op.add_column(table, sa.Column(target, sa.String(length=10), nullable=True))
        index = f'ix_{table}_{target}'
        if index not in {i['name'] for i in sa.inspect(bind).get_indexes(table)}:
            op.create_index(index, table, [target])
        rows = bind.execute(sa.text(
            f'SELECT id, {source} FROM {table} WHERE {source} IS NOT NULL'
        )).fetchall()
        for row_id, phone in rows:
            bind.execute(
                sa.text(f'UPDATE {table} SET {target} = :v WHERE id = :i'),
                {'v': _last10(phone), 'i': row_id},
            )


def downgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())
    for table, _source, target in TARGETS:
        if table not in tables:
            continue
        index = f'ix_{table}_{target}'
        if index in {i['name'] for i in insp.get_indexes(table)}:
            op.drop_index(index, table_name=table)
        if target in {c['name'] for c in insp.get_columns(table)}:
            with op.batch_alter_table(table) as batch:
                batch.drop_column(target)
