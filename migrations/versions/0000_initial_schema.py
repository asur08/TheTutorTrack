"""initial_schema

Revision ID: 0000
Revises:
Create Date: 2026-04-29 00:00:00.000000

Creates all base tables for TutorTrack AI. Safe to run against an existing
database — every CREATE TABLE is guarded by an existence check.
"""
from alembic import op
import sqlalchemy as sa

revision = '0000'
down_revision = None
branch_labels = None
depends_on = None


def _tables(bind):
    return set(sa.inspect(bind).get_table_names())


def upgrade():
    bind = op.get_bind()
    existing = _tables(bind)

    if 'users' not in existing:
        op.create_table(
            'users',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('username', sa.String(100), unique=True, nullable=False),
            sa.Column('password_hash', sa.String(200), nullable=False),
            sa.Column('role', sa.String(20), server_default='student'),
            sa.Column('is_verified', sa.Boolean, server_default=sa.false()),
            sa.Column('otp_code', sa.String(6), nullable=True),
            sa.Column('otp_expiry', sa.DateTime, nullable=True),
            sa.Column('is_superadmin', sa.Boolean, server_default=sa.false()),
            sa.Column('trial_ends_at', sa.DateTime, nullable=True),
            sa.Column('referral_code', sa.String(50), unique=True, nullable=True),
            sa.Column('referred_by', sa.String(50), nullable=True),
            sa.Column('is_approved', sa.Boolean, server_default=sa.false()),
            sa.Column('is_suspended', sa.Boolean, server_default=sa.false()),
            sa.Column('account_status', sa.String(20), server_default='active'),
            sa.Column('upi_id', sa.String(100), nullable=True),
            sa.Column('institute_name', sa.String(150), nullable=True),
            sa.Column('teacher_id', sa.String(20), unique=True, nullable=True),
            sa.Column('ai_credits', sa.Integer, server_default='10'),
            sa.Column('is_trial', sa.Boolean, server_default=sa.true()),
            sa.Column('has_completed_onboarding', sa.Boolean, server_default=sa.false()),
        )

    if 'support_tickets' not in existing:
        op.create_table(
            'support_tickets',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
            sa.Column('subject', sa.String(200), nullable=False),
            sa.Column('message', sa.Text, nullable=False),
            sa.Column('status', sa.String(20), server_default='open'),
            sa.Column('created_at', sa.DateTime, nullable=True),
        )

    if 'master_syllabus' not in existing:
        op.create_table(
            'master_syllabus',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('grade_level', sa.Integer, nullable=False),
            sa.Column('subject', sa.String(100), nullable=False),
            sa.Column('topic_name', sa.String(200), nullable=False),
        )

    if 'course_classes' not in existing:
        op.create_table(
            'course_classes',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('grade_level', sa.Integer, nullable=False),
            sa.Column('subject', sa.String(100), nullable=False),
            sa.Column('class_code', sa.String(6), unique=True, nullable=True),
            sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
            sa.Column('monthly_fee', sa.Integer, server_default='0'),
        )

    if 'enrollments' not in existing:
        op.create_table(
            'enrollments',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('student_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
            sa.Column('class_id', sa.Integer, sa.ForeignKey('course_classes.id'), nullable=False),
            sa.Column('status', sa.String(20), server_default='pending'),
        )

    if 'students' not in existing:
        op.create_table(
            'students',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('name', sa.String(150), nullable=False),
            sa.Column('roll_number', sa.String(50), nullable=True),
            sa.Column('parent_phone', sa.String(20), nullable=True),
            sa.Column('fee_status', sa.Boolean, server_default=sa.false()),
            sa.Column('course_id', sa.Integer, sa.ForeignKey('course_classes.id'), nullable=False),
        )

    if 'topics' not in existing:
        op.create_table(
            'topics',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('name', sa.String(200), nullable=False),
            sa.Column('is_completed', sa.Boolean, server_default=sa.false()),
            sa.Column('is_custom', sa.Boolean, server_default=sa.false()),
            sa.Column('course_id', sa.Integer, sa.ForeignKey('course_classes.id'), nullable=False),
        )

    if 'test_records' not in existing:
        op.create_table(
            'test_records',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('student_id', sa.Integer, sa.ForeignKey('students.id'), nullable=False),
            sa.Column('topic_name', sa.String(200), nullable=True),
            sa.Column('marks_obtained', sa.Integer, nullable=False),
            sa.Column('total_marks', sa.Integer, server_default='100'),
            sa.Column('test_date', sa.Date, nullable=False),
        )

    if 'fee_ledger' not in existing:
        op.create_table(
            'fee_ledger',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('student_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False),
            sa.Column('class_id', sa.Integer, sa.ForeignKey('course_classes.id'), nullable=False),
            sa.Column('month_year', sa.String(20), nullable=False),
            sa.Column('amount_due', sa.Integer, nullable=False),
            sa.Column('status', sa.String(20), server_default='unpaid'),
            sa.Column('created_at', sa.DateTime, nullable=True),
        )

    if 'migration_log' not in existing:
        op.create_table(
            'migration_log',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('migration_key', sa.String(100), unique=True, nullable=False),
            sa.Column('ran_at', sa.DateTime, nullable=True),
        )

    if 'batches' not in existing:
        op.create_table(
            'batches',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('name', sa.String(100), nullable=False),
            sa.Column('course_class_id', sa.Integer, sa.ForeignKey('course_classes.id'), nullable=False),
        )

    if 'student_profiles' not in existing:
        op.create_table(
            'student_profiles',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('name', sa.String(150), nullable=False),
            sa.Column('age', sa.Integer, nullable=True),
            sa.Column('batch_id', sa.Integer, sa.ForeignKey('batches.id'), nullable=False),
            sa.Column('parent_id', sa.Integer, sa.ForeignKey('users.id'), nullable=True),
            sa.Column('family_access_code', sa.String(20), unique=True, nullable=False),
            sa.Column('student_pin', sa.String(200), nullable=True),
            sa.Column('account_status', sa.String(20), server_default='pending'),
        )

    if 'homeworks' not in existing:
        op.create_table(
            'homeworks',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('batch_id', sa.Integer, sa.ForeignKey('batches.id'), nullable=False),
            sa.Column('title', sa.String(200), nullable=False),
            sa.Column('description', sa.Text, nullable=True),
            sa.Column('due_date', sa.Date, nullable=False),
            sa.Column('resource_url', sa.String(500), nullable=True),
        )

    if 'homework_statuses' not in existing:
        op.create_table(
            'homework_statuses',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('homework_id', sa.Integer, sa.ForeignKey('homeworks.id'), nullable=False),
            sa.Column('student_id', sa.Integer, sa.ForeignKey('student_profiles.id'), nullable=False),
            sa.Column('is_completed', sa.Boolean, nullable=False, server_default=sa.false()),
            sa.UniqueConstraint('homework_id', 'student_id', name='uq_homework_student'),
        )

    if 'exams' not in existing:
        op.create_table(
            'exams',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('batch_id', sa.Integer, sa.ForeignKey('batches.id'), nullable=False),
            sa.Column('name', sa.String(200), nullable=False),
            sa.Column('date', sa.Date, nullable=False),
            sa.Column('total_marks', sa.Integer, nullable=False),
        )

    if 'scores' not in existing:
        op.create_table(
            'scores',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('exam_id', sa.Integer, sa.ForeignKey('exams.id'), nullable=False),
            sa.Column('student_id', sa.Integer, sa.ForeignKey('student_profiles.id'), nullable=False),
            sa.Column('marks_obtained', sa.Float, nullable=False),
            sa.Column('drafted_message', sa.Text, nullable=True),
            sa.UniqueConstraint('exam_id', 'student_id', name='uq_exam_student'),
        )

    if 'class_sessions' not in existing:
        op.create_table(
            'class_sessions',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('batch_id', sa.Integer, sa.ForeignKey('batches.id'), nullable=False),
            sa.Column('date', sa.Date, nullable=False),
            sa.Column('label', sa.String(200), nullable=True),
        )

    if 'attendance' not in existing:
        op.create_table(
            'attendance',
            sa.Column('id', sa.Integer, primary_key=True),
            sa.Column('session_id', sa.Integer, sa.ForeignKey('class_sessions.id'), nullable=False),
            sa.Column('student_id', sa.Integer, sa.ForeignKey('student_profiles.id'), nullable=False),
            sa.Column('is_present', sa.Boolean, nullable=False, server_default=sa.true()),
            sa.UniqueConstraint('session_id', 'student_id', name='uq_session_student'),
        )


def downgrade():
    bind = op.get_bind()
    existing = _tables(bind)
    # Drop in reverse FK order
    for table in [
        'attendance', 'class_sessions', 'scores', 'exams',
        'homework_statuses', 'homeworks', 'student_profiles', 'batches',
        'migration_log', 'fee_ledger', 'test_records', 'topics',
        'students', 'enrollments', 'course_classes', 'master_syllabus',
        'support_tickets', 'users',
    ]:
        if table in existing:
            op.drop_table(table)
