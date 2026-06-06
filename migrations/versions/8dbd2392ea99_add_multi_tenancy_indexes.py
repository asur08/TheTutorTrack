"""add multi tenancy indexes

Revision ID: 8dbd2392ea99
Revises: 0018
Create Date: 2026-06-06 15:37:22.528936

"""
from alembic import op
from sqlalchemy import inspect

revision = '8dbd2392ea99'
down_revision = '0018'
branch_labels = None
depends_on = None


def index_exists(index_name, table_name):
    bind = op.get_bind()
    insp = inspect(bind)
    if table_name not in insp.get_table_names():
        return False
    indexes = insp.get_indexes(table_name)
    return any(idx['name'] == index_name for idx in indexes)


def upgrade():
    # Create indexes for multi-tenancy foreign keys if they do not exist
    if not index_exists('idx_users_primary_institute_id', 'users'):
        op.create_index('idx_users_primary_institute_id', 'users', ['primary_institute_id'])
    if not index_exists('idx_users_institute_admin_of', 'users'):
        op.create_index('idx_users_institute_admin_of', 'users', ['institute_admin_of'])
    if not index_exists('idx_course_classes_institute_id', 'course_classes'):
        op.create_index('idx_course_classes_institute_id', 'course_classes', ['institute_id'])
    if not index_exists('idx_batches_institute_id', 'batches'):
        op.create_index('idx_batches_institute_id', 'batches', ['institute_id'])
    if not index_exists('idx_student_profiles_institute_id', 'student_profiles'):
        op.create_index('idx_student_profiles_institute_id', 'student_profiles', ['institute_id'])
    if not index_exists('idx_fee_ledger_institute_id', 'fee_ledger'):
        op.create_index('idx_fee_ledger_institute_id', 'fee_ledger', ['institute_id'])
    if not index_exists('idx_attendance_institute_id', 'attendance'):
        op.create_index('idx_attendance_institute_id', 'attendance', ['institute_id'])
    if not index_exists('idx_exams_institute_id', 'exams'):
        op.create_index('idx_exams_institute_id', 'exams', ['institute_id'])
    if not index_exists('idx_scores_institute_id', 'scores'):
        op.create_index('idx_scores_institute_id', 'scores', ['institute_id'])
    if not index_exists('idx_homeworks_institute_id', 'homeworks'):
        op.create_index('idx_homeworks_institute_id', 'homeworks', ['institute_id'])
    if not index_exists('idx_institute_invitations_institute_id', 'institute_invitations'):
        op.create_index('idx_institute_invitations_institute_id', 'institute_invitations', ['institute_id'])


def downgrade():
    # Drop indexes if they exist
    if index_exists('idx_users_primary_institute_id', 'users'):
        op.drop_index('idx_users_primary_institute_id', table_name='users')
    if index_exists('idx_users_institute_admin_of', 'users'):
        op.drop_index('idx_users_institute_admin_of', table_name='users')
    if index_exists('idx_course_classes_institute_id', 'course_classes'):
        op.drop_index('idx_course_classes_institute_id', table_name='course_classes')
    if index_exists('idx_batches_institute_id', 'batches'):
        op.drop_index('idx_batches_institute_id', table_name='batches')
    if index_exists('idx_student_profiles_institute_id', 'student_profiles'):
        op.drop_index('idx_student_profiles_institute_id', table_name='student_profiles')
    if index_exists('idx_fee_ledger_institute_id', 'fee_ledger'):
        op.drop_index('idx_fee_ledger_institute_id', table_name='fee_ledger')
    if index_exists('idx_attendance_institute_id', 'attendance'):
        op.drop_index('idx_attendance_institute_id', table_name='attendance')
    if index_exists('idx_exams_institute_id', 'exams'):
        op.drop_index('idx_exams_institute_id', table_name='exams')
    if index_exists('idx_scores_institute_id', 'scores'):
        op.drop_index('idx_scores_institute_id', table_name='scores')
    if index_exists('idx_homeworks_institute_id', 'homeworks'):
        op.drop_index('idx_homeworks_institute_id', table_name='homeworks')
    if index_exists('idx_institute_invitations_institute_id', 'institute_invitations'):
        op.drop_index('idx_institute_invitations_institute_id', table_name='institute_invitations')
