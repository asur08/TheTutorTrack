"""0020 add session_token and student_user_id

Revision ID: 0020_session_token_and_student_user_id
Revises: 1fc345757ca3
Create Date: 2026-11-10 21:50:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0020_session_token_and_student_user_id'
down_revision = '1fc345757ca3'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    if 'users' in tables:
        cols = {c['name'] for c in insp.get_columns('users')}
        with op.batch_alter_table('users', schema=None) as batch_op:
            if 'session_token' not in cols:
                batch_op.add_column(sa.Column('session_token', sa.String(length=64), nullable=True))

    if 'student_profiles' in tables:
        cols = {c['name'] for c in insp.get_columns('student_profiles')}
        with op.batch_alter_table('student_profiles', schema=None) as batch_op:
            if 'student_user_id' not in cols:
                batch_op.add_column(
                    sa.Column(
                        'student_user_id',
                        sa.Integer(),
                        sa.ForeignKey('users.id', name='fk_student_profiles_student_user_id', ondelete='SET NULL'),
                        nullable=True,
                    )
                )


def downgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    if 'student_profiles' in tables:
        cols = {c['name'] for c in insp.get_columns('student_profiles')}
        with op.batch_alter_table('student_profiles', schema=None) as batch_op:
            if 'student_user_id' in cols:
                batch_op.drop_column('student_user_id')

    if 'users' in tables:
        cols = {c['name'] for c in insp.get_columns('users')}
        with op.batch_alter_table('users', schema=None) as batch_op:
            if 'session_token' in cols:
                batch_op.drop_column('session_token')
