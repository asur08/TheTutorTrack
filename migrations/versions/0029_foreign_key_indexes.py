"""Database shortcuts (indexes) for links between tables (plan F5).

Revision ID: 0029_foreign_key_indexes
Revises: 0028_background_jobs
Create Date: 2026-12-23

41 links between tables had no index, including course_classes.user_id and
fee_ledger.student_id, which nearly every teacher and parent page looks up.
Each index is added only if the column exists and no index already starts
with it, so this is safe on databases that the old runtime guards touched.
"""
from alembic import op
import sqlalchemy as sa


revision = '0029_foreign_key_indexes'
down_revision = '0028_background_jobs'
branch_labels = None
depends_on = None


COLUMNS = [
    ('ai_generated_sets', 'teacher_id'),
    ('ai_generated_sets', 'batch_id'),
    ('audit_logs', 'user_id'),
    ('class_schedule', 'batch_id'),
    ('class_schedule', 'teacher_id'),
    ('class_sessions', 'topic_id'),
    ('consent_audit_logs', 'parent_id'),
    ('course_classes', 'user_id'),
    ('dashboard_batches', 'teacher_id'),
    ('fee_ledger', 'student_id'),
    ('generated_questions', 'set_id'),
    ('institute_invitations', 'created_by'),
    ('institute_join_requests', 'user_id'),
    ('institute_join_requests', 'reviewed_by'),
    ('institute_teachers', 'user_id'),
    ('institutes', 'admin_user_id'),
    ('parent_interactions', 'student_id'),
    ('parent_interactions', 'parent_id'),
    ('parent_interactions', 'teacher_id'),
    ('quiz_attempts', 'quiz_id'),
    ('quiz_attempts', 'student_id'),
    ('quizzes', 'topic_id'),
    ('scores', 'exam_section_id'),
    ('student_badges', 'student_profile_id'),
    ('student_badges', 'badge_id'),
    ('student_posts', 'batch_id'),
    ('student_posts', 'student_id'),
    ('student_profiles', 'student_user_id'),
    ('student_roster', 'student_id'),
    ('student_roster', 'teacher_id'),
    ('students', 'course_id'),
    ('study_resource_assignments', 'course_class_id'),
    ('study_resources', 'course_id'),
    ('support_tickets', 'user_id'),
    ('syllabus_topics', 'batch_id'),
    ('teacher_codes', 'teacher_id'),
    ('test_scores', 'batch_id'),
    ('users', 'linked_teacher_id'),
    ('users', 'linked_batch_id'),
    ('whatsapp_onboarding_states', 'teacher_id'),
    ('whatsapp_onboarding_states', 'batch_id'),
]


def _name(table, column):
    return f'ix_{table}_{column}'[:63]


def upgrade():
    insp = sa.inspect(op.get_bind())
    tables = set(insp.get_table_names())
    for table, column in COLUMNS:
        if table not in tables:
            continue
        if column not in {c['name'] for c in insp.get_columns(table)}:
            continue
        leading = {tuple(i['column_names'])[:1] for i in insp.get_indexes(table)}
        leading |= {tuple(u['column_names'])[:1] for u in insp.get_unique_constraints(table)}
        pk = insp.get_pk_constraint(table).get('constrained_columns') or []
        if (column,) in leading or (pk and pk[0] == column):
            continue
        op.create_index(_name(table, column), table, [column])


def downgrade():
    insp = sa.inspect(op.get_bind())
    tables = set(insp.get_table_names())
    for table, column in COLUMNS:
        if table not in tables:
            continue
        if _name(table, column) in {i['name'] for i in insp.get_indexes(table)}:
            op.drop_index(_name(table, column), table_name=table)
