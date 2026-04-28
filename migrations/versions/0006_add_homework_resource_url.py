"""Add resource_url to homeworks

Revision ID: 0006
Revises: 0005
Create Date: 2026-04-28
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = Inspector.from_engine(bind)
    cols = [c['name'] for c in inspector.get_columns('homeworks')]
    if 'resource_url' not in cols:
        op.add_column('homeworks', sa.Column('resource_url', sa.String(500), nullable=True))


def downgrade():
    bind = op.get_bind()
    inspector = Inspector.from_engine(bind)
    cols = [c['name'] for c in inspector.get_columns('homeworks')]
    if 'resource_url' in cols:
        op.drop_column('homeworks', 'resource_url')
