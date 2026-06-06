"""add multi tenancy indexes

Revision ID: 8dbd2392ea99
Revises: 0018
Create Date: 2026-06-06 15:37:22.528936

"""
from alembic import op

revision = '8dbd2392ea99'
down_revision = '0018'
branch_labels = None
depends_on = None


def upgrade():
    # Create indexes for multi-tenancy foreign keys
    op.create_index('idx_users_primary_institute_id', 'users', ['primary_institute_id'])
    op.create_index('idx_users_institute_admin_of', 'users', ['institute_admin_of'])
    op.create_index('idx_course_classes_institute_id', 'course_classes', ['institute_id'])
    op.create_index('idx_batches_institute_id', 'batches', ['institute_id'])
    op.create_index('idx_student_profiles_institute_id', 'student_profiles', ['institute_id'])
    op.create_index('idx_fee_ledger_institute_id', 'fee_ledger', ['institute_id'])
    op.create_index('idx_attendance_institute_id', 'attendance', ['institute_id'])
    op.create_index('idx_exams_institute_id', 'exams', ['institute_id'])
    op.create_index('idx_scores_institute_id', 'scores', ['institute_id'])
    op.create_index('idx_homeworks_institute_id', 'homeworks', ['institute_id'])
    op.create_index('idx_institute_invitations_institute_id', 'institute_invitations', ['institute_id'])


def downgrade():
    # Drop indexes
    op.drop_index('idx_users_primary_institute_id', table_name='users')
    op.drop_index('idx_users_institute_admin_of', table_name='users')
    op.drop_index('idx_course_classes_institute_id', table_name='course_classes')
    op.drop_index('idx_batches_institute_id', table_name='batches')
    op.drop_index('idx_student_profiles_institute_id', table_name='student_profiles')
    op.drop_index('idx_fee_ledger_institute_id', table_name='fee_ledger')
    op.drop_index('idx_attendance_institute_id', table_name='attendance')
    op.drop_index('idx_exams_institute_id', table_name='exams')
    op.drop_index('idx_scores_institute_id', table_name='scores')
    op.drop_index('idx_homeworks_institute_id', table_name='homeworks')
    op.drop_index('idx_institute_invitations_institute_id', table_name='institute_invitations')
