"""add join_code, upi_id to institutes and institute_join_requests table

Revision ID: 0018
Revises: 6474db4dc848
Create Date: 2026-06-06

"""
from alembic import op
import sqlalchemy as sa


revision = '0018'
down_revision = '6474db4dc848'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    from sqlalchemy.engine.reflection import Inspector
    inspector = Inspector.from_engine(bind)
    existing = inspector.get_table_names()

    # Add join_code and upi_id columns to institutes if they don't exist
    columns = []
    if 'institutes' in existing:
        columns = [c['name'] for c in inspector.get_columns('institutes')]
        
    if 'join_code' not in columns:
        meta = sa.MetaData()
        institutes_table = sa.Table(
            'institutes', meta,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('name', sa.String(length=150), nullable=False),
            sa.Column('address', sa.String(length=255), nullable=True),
            sa.Column('logo_url', sa.String(length=500), nullable=True),
            sa.Column('subscription_plan', sa.String(length=50), nullable=False),
            sa.Column('razorpay_subscription_id', sa.String(length=100), nullable=True),
            sa.Column('admin_user_id', sa.Integer(), nullable=False),
            sa.Column('is_active', sa.Boolean(), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=True),
        )
        with op.batch_alter_table('institutes', copy_from=institutes_table) as batch_op:
            batch_op.add_column(sa.Column('join_code', sa.String(length=20), nullable=True))
            batch_op.add_column(sa.Column('upi_id', sa.String(length=100), nullable=True))
            batch_op.create_unique_constraint('uq_institutes_join_code', ['join_code'])

    # Create institute_join_requests table if it doesn't exist
    if 'institute_join_requests' not in existing:
        op.create_table(
            'institute_join_requests',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('institute_id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('message', sa.String(length=300), nullable=True),
            sa.Column('status', sa.String(length=20), nullable=False, server_default='pending'),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('reviewed_at', sa.DateTime(), nullable=True),
            sa.Column('reviewed_by', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['institute_id'], ['institutes.id'], ondelete='CASCADE', name='fk_join_req_institute_id'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE', name='fk_join_req_user_id'),
            sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'], name='fk_join_req_reviewed_by'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_join_requests_institute_status', 'institute_join_requests', ['institute_id', 'status'])


def downgrade():
    op.drop_index('ix_join_requests_institute_status', table_name='institute_join_requests')
    op.drop_table('institute_join_requests')

    with op.batch_alter_table('institutes', reflect_kwargs={"resolve_fks": False}) as batch_op:
        batch_op.drop_constraint('uq_institutes_join_code', type_='unique')
        batch_op.drop_column('upi_id')
        batch_op.drop_column('join_code')
