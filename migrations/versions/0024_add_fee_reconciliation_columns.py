"""0024 add fee reconciliation columns

Revision ID: 0024_fee_reconciliation_columns
Revises: 0023_teacher_referral_engine
Create Date: 2026-11-22 21:05:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0024_fee_reconciliation_columns'
down_revision = '0023_teacher_referral_engine'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    if 'fee_ledger' in tables:
        cols = {c['name'] for c in insp.get_columns('fee_ledger')}
        with op.batch_alter_table('fee_ledger') as batch_op:
            if 'student_profile_id' not in cols:
                batch_op.add_column(
                    sa.Column('student_profile_id', sa.Integer(), nullable=True)
                )
                batch_op.create_foreign_key(
                    'fk_fee_ledger_student_profile_id',
                    'student_profiles',
                    ['student_profile_id'],
                    ['id'],
                    ondelete='CASCADE'
                )
            if 'paid_at' not in cols:
                batch_op.add_column(sa.Column('paid_at', sa.DateTime(), nullable=True))
            if 'payment_method' not in cols:
                batch_op.add_column(sa.Column('payment_method', sa.String(length=30), nullable=True))
            if 'transaction_ref' not in cols:
                batch_op.add_column(sa.Column('transaction_ref', sa.String(length=100), nullable=True))
            if 'student_id' in cols:
                batch_op.alter_column('student_id', existing_type=sa.Integer(), nullable=True)

        indices = {ix['name'] for ix in insp.get_indexes('fee_ledger')}
        if 'idx_fee_student_profile' not in indices:
            op.create_index('idx_fee_student_profile', 'fee_ledger', ['student_profile_id'])


def downgrade():
    with op.batch_alter_table('fee_ledger') as batch_op:
        batch_op.drop_index('idx_fee_student_profile')
        batch_op.drop_column('transaction_ref')
        batch_op.drop_column('payment_method')
        batch_op.drop_column('paid_at')
        batch_op.drop_column('student_profile_id')
        batch_op.alter_column('student_id', existing_type=sa.Integer(), nullable=False)
