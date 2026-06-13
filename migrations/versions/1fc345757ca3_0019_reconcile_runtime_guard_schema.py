"""0019 reconcile runtime guard schema

Revision ID: 1fc345757ca3
Revises: 02f6fc328e67
Create Date: 2026-06-11 19:19:59.684324

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '1fc345757ca3'
down_revision = '02f6fc328e67'
branch_labels = None
depends_on = None


def upgrade():
    """Reconcile guard-created schema into Alembic (drift report C4).

    Idempotent by design: production databases already contain every object
    below (created by the boot-time guards in app/schema_guards.py), so each
    operation checks existence first. Fresh databases get the full schema.
    FK/constraint churn from SQLite autogen artifacts was removed by hand.
    """
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    # --- 1. Tables previously created only by _ensure_model_tables ---
    if 'badges' not in tables:
        op.create_table('badges',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('description', sa.String(length=255), nullable=False),
            sa.Column('icon_name', sa.String(length=50), nullable=False),
            sa.Column('criteria_type', sa.String(length=50), nullable=False),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('name')
            )

    if 'plans' not in tables:
        op.create_table('plans',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(length=255), nullable=False),
            sa.Column('price', sa.Integer(), nullable=False),
            sa.Column('tier', sa.String(length=50), nullable=False),
            sa.PrimaryKeyConstraint('id')
            )

    if 'ai_generated_sets' not in tables:
        op.create_table('ai_generated_sets',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('teacher_id', sa.Integer(), nullable=False),
            sa.Column('batch_id', sa.Integer(), nullable=True),
            sa.Column('topic_name', sa.String(length=255), nullable=False),
            sa.Column('cognitive_level', sa.String(length=50), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['batch_id'], ['batches.id'], ),
            sa.ForeignKeyConstraint(['teacher_id'], ['users.id'], ),
            sa.PrimaryKeyConstraint('id')
            )

    if 'audit_logs' not in tables:
        op.create_table('audit_logs',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=True),
            sa.Column('action', sa.String(length=100), nullable=False),
            sa.Column('ip_address', sa.String(length=45), nullable=True),
            sa.Column('user_agent', sa.Text(), nullable=True),
            sa.Column('status', sa.String(length=20), nullable=False),
            sa.Column('details', sa.Text(), nullable=True),
            sa.Column('timestamp', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
            )

    if 'consent_audit_logs' not in tables:
        op.create_table('consent_audit_logs',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('parent_id', sa.Integer(), nullable=False),
            sa.Column('consent_type', sa.String(length=50), nullable=True),
            sa.Column('policy_version', sa.String(length=10), nullable=True),
            sa.Column('ip_address', sa.String(length=45), nullable=False),
            sa.Column('user_agent', sa.Text(), nullable=False),
            sa.Column('timestamp', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['parent_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
            )

    if 'study_resources' not in tables:
        op.create_table('study_resources',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('course_id', sa.Integer(), nullable=True),
            sa.Column('title', sa.String(length=255), nullable=False),
            sa.Column('file_path', sa.String(length=512), nullable=True),
            sa.Column('content_text', sa.Text(), nullable=True),
            sa.Column('vector_id', sa.String(length=100), nullable=True),
            sa.Column('file_hash', sa.String(length=255), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['course_id'], ['course_classes.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
            )

    if 'generated_questions' not in tables:
        op.create_table('generated_questions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('set_id', sa.Integer(), nullable=False),
            sa.Column('question_type', sa.String(length=50), nullable=False),
            sa.Column('prompt', sa.Text(), nullable=False),
            sa.Column('options', sa.JSON(), nullable=True),
            sa.Column('correct_answer', sa.Text(), nullable=False),
            sa.Column('step_by_step_solution', sa.Text(), nullable=True),
            sa.Column('sub_questions', sa.JSON(), nullable=True),
            sa.Column('marks_weight', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['set_id'], ['ai_generated_sets.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
            )

    if 'parent_interactions' not in tables:
        op.create_table('parent_interactions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('student_id', sa.Integer(), nullable=False),
            sa.Column('parent_id', sa.Integer(), nullable=False),
            sa.Column('teacher_id', sa.Integer(), nullable=False),
            sa.Column('category', sa.String(length=50), nullable=False),
            sa.Column('message', sa.Text(), nullable=False),
            sa.Column('reply', sa.Text(), nullable=True),
            sa.Column('is_resolved', sa.Boolean(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('resolved_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['parent_id'], ['users.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['student_id'], ['student_profiles.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['teacher_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
            )

    if 'quizzes' not in tables:
        op.create_table('quizzes',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('topic_id', sa.Integer(), nullable=False),
            sa.Column('title', sa.String(length=200), nullable=False),
            sa.Column('content', sa.JSON(), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['topic_id'], ['topics.id'], ),
            sa.PrimaryKeyConstraint('id')
            )

    if 'student_badges' not in tables:
        op.create_table('student_badges',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('student_profile_id', sa.Integer(), nullable=False),
            sa.Column('badge_id', sa.Integer(), nullable=False),
            sa.Column('awarded_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['badge_id'], ['badges.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['student_profile_id'], ['student_profiles.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
            )

    if 'study_resource_assignments' not in tables:
        op.create_table('study_resource_assignments',
            sa.Column('study_resource_id', sa.Integer(), nullable=False),
            sa.Column('course_class_id', sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(['course_class_id'], ['course_classes.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['study_resource_id'], ['study_resources.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('study_resource_id', 'course_class_id')
            )

    if 'quiz_attempts' not in tables:
        op.create_table('quiz_attempts',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('quiz_id', sa.Integer(), nullable=False),
            sa.Column('student_id', sa.Integer(), nullable=False),
            sa.Column('score', sa.Integer(), nullable=False),
            sa.Column('total_marks', sa.Integer(), nullable=False),
            sa.Column('completed_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['quiz_id'], ['quizzes.id'], ),
            sa.ForeignKeyConstraint(['student_id'], ['student_profiles.id'], ),
            sa.PrimaryKeyConstraint('id')
            )

    # --- 2. Columns previously added only by runtime ALTER guards ---
    cols = {c['name'] for c in insp.get_columns('batches')}
    with op.batch_alter_table('batches', schema=None) as batch_op:
        if 'is_dormant' not in cols:
            batch_op.add_column(sa.Column('is_dormant', sa.Boolean(), nullable=False))
        if 'dormant_until' not in cols:
            batch_op.add_column(sa.Column('dormant_until', sa.Date(), nullable=True))
        if 'dormant_allowance_used' not in cols:
            batch_op.add_column(sa.Column('dormant_allowance_used', sa.Integer(), nullable=False))

    cols = {c['name'] for c in insp.get_columns('class_sessions')}
    with op.batch_alter_table('class_sessions', schema=None) as batch_op:
        if 'topic_id' not in cols:
            batch_op.add_column(sa.Column('topic_id', sa.Integer(), nullable=True))
        if 'portion_notes' not in cols:
            batch_op.add_column(sa.Column('portion_notes', sa.Text(), nullable=True))
        if 'is_final_lesson' not in cols:
            batch_op.add_column(sa.Column('is_final_lesson', sa.Boolean(), nullable=True))

    cols = {c['name'] for c in insp.get_columns('homeworks')}
    with op.batch_alter_table('homeworks', schema=None) as batch_op:
        if 'topic_name' not in cols:
            batch_op.add_column(sa.Column('topic_name', sa.String(length=200), nullable=True))
        if 'created_at' not in cols:
            # model default is Python-side; existing rows keep NULL
            batch_op.add_column(sa.Column('created_at', sa.DateTime(), nullable=True))

    cols = {c['name'] for c in insp.get_columns('scores')}
    with op.batch_alter_table('scores', schema=None) as batch_op:
        if 'exam_section_id' not in cols:
            batch_op.add_column(sa.Column('exam_section_id', sa.Integer(), nullable=True))

    cols = {c['name'] for c in insp.get_columns('student_profiles')}
    with op.batch_alter_table('student_profiles', schema=None) as batch_op:
        if 'parent_phone' not in cols:
            batch_op.add_column(sa.Column('parent_phone', sa.String(length=20), nullable=True))
        if 'access_token' not in cols:
            # uuid_generate_v4() exists only on Postgres; SQLite gets NULLs
            # (app code backfills tokens — _ensure_student_access_token logic).
            batch_op.add_column(sa.Column(
                'access_token', sa.String(length=100), nullable=True,
                server_default=(sa.text('(uuid_generate_v4())')
                                if bind.dialect.name == 'postgresql' else None)))
        if 'has_deep_insight' not in cols:
            batch_op.add_column(sa.Column('has_deep_insight', sa.Boolean(), nullable=True))
        if 'avatar_emoji' not in cols:
            batch_op.add_column(sa.Column('avatar_emoji', sa.String(length=20), nullable=True))

    cols = {c['name'] for c in insp.get_columns('users')}
    with op.batch_alter_table('users', schema=None) as batch_op:
        if 'uuid' not in cols:
            batch_op.add_column(sa.Column('uuid', sa.String(length=36), nullable=True))
        if 'display_name' not in cols:
            batch_op.add_column(sa.Column('display_name', sa.String(length=150), nullable=True))
        if 'avatar_url' not in cols:
            batch_op.add_column(sa.Column('avatar_url', sa.String(length=500), nullable=True))
        if 'has_completed_profile_onboarding' not in cols:
            batch_op.add_column(sa.Column('has_completed_profile_onboarding', sa.Boolean(), nullable=False))
        if 'app_metadata_json' not in cols:
            batch_op.add_column(sa.Column('app_metadata_json', sa.String(), nullable=True))
        if 'trial_started_at' not in cols:
            batch_op.add_column(sa.Column('trial_started_at', sa.DateTime(), nullable=True))
        if 'created_at' not in cols:
            batch_op.add_column(sa.Column('created_at', sa.DateTime(), nullable=True))
        if 'student_code' not in cols:
            batch_op.add_column(sa.Column('student_code', sa.String(length=12), nullable=True))
        if 'linked_teacher_id' not in cols:
            batch_op.add_column(sa.Column('linked_teacher_id', sa.Integer(), nullable=True))
        if 'linked_batch_id' not in cols:
            batch_op.add_column(sa.Column('linked_batch_id', sa.Integer(), nullable=True))
        if 'linked_at' not in cols:
            batch_op.add_column(sa.Column('linked_at', sa.DateTime(), nullable=True))
        if 'parent_guardian_email' not in cols:
            batch_op.add_column(sa.Column('parent_guardian_email', sa.String(length=255), nullable=True))
        if 'age' not in cols:
            batch_op.add_column(sa.Column('age', sa.Integer(), nullable=True))
        if 'consent_granted' not in cols:
            batch_op.add_column(sa.Column('consent_granted', sa.Boolean(), nullable=True))
        if 'consent_timestamp' not in cols:
            batch_op.add_column(sa.Column('consent_timestamp', sa.DateTime(), nullable=True))
        if 'phone_number' not in cols:
            batch_op.add_column(sa.Column('phone_number', sa.String(length=20), nullable=True))
        if 'phone_verified' not in cols:
            batch_op.add_column(sa.Column('phone_verified', sa.Boolean(), nullable=True))
        if 'temp_phone' not in cols:
            batch_op.add_column(sa.Column('temp_phone', sa.String(length=20), nullable=True))
        if 'otp_attempts' not in cols:
            batch_op.add_column(sa.Column('otp_attempts', sa.Integer(), nullable=True))
        if 'otp_cooldown_ends_at' not in cols:
            batch_op.add_column(sa.Column('otp_cooldown_ends_at', sa.DateTime(), nullable=True))

    # --- 3. Constraints the models declare but guards never created ---
    # May fail if production data already violates them; deliberate try/except
    # so reconciliation cannot brick a deploy. Verify manually afterwards.
    for stmt in (
        lambda: op.create_unique_constraint(
            'uq_student_class_month', 'fee_ledger',
            ['student_id', 'class_id', 'month_year']),
        lambda: op.create_unique_constraint(
            'uq_student_profiles_access_token', 'student_profiles',
            ['access_token']),
    ):
        try:
            stmt()
        except Exception as exc:  # noqa: BLE001
            print(f"[0019] constraint skipped: {exc}")


def downgrade():
    # Forward-only, matching 0010/0011 convention: dropping guard-created
    # tables/columns would destroy production data.
    pass
