"""add_class_code_to_course_classes

Revision ID: 0001
Revises: 
Create Date: 2026-04-27 17:12:53.528164

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0001'
down_revision = '0000'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if 'course_classes' not in inspector.get_table_names():
        return

    cc_cols = {c['name'] for c in inspector.get_columns('course_classes')}
    if 'class_code' not in cc_cols:
        op.add_column('course_classes', sa.Column('class_code', sa.String(6), nullable=True))
        op.create_unique_constraint('uq_course_classes_class_code', 'course_classes', ['class_code'])


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if 'course_classes' not in inspector.get_table_names():
        return

    cc_cols = {c['name'] for c in inspector.get_columns('course_classes')}
    if 'class_code' in cc_cols:
        op.drop_constraint('uq_course_classes_class_code', 'course_classes', type_='unique')
        op.drop_column('course_classes', 'class_code')
