import os
import logging
import sentry_sdk
from dotenv import load_dotenv
from flask import Flask, session, request, render_template

load_dotenv()
from werkzeug.middleware.proxy_fix import ProxyFix  # noqa: E402
from flask_login import current_user  # noqa: E402

from app.extensions import (  # noqa: E402
    db, migrate, csrf, limiter, mail, login_manager,  # noqa: F401
    oauth, google_oauth  # noqa: F401
)
from app.models import (  # noqa: E402
    User, TeacherCode, Plan, ConsentAuditLog, AuditLog, CourseClass, Enrollment, Batch,  # noqa: F401
    ClassSchedule, DashboardBatch, Student, StudentProfile,  # noqa: F401
    StudentRoster, StudentPost, Badge, StudentBadge,  # noqa: F401
    MasterSyllabus, Topic, SyllabusTopic, CurriculumMaster,  # noqa: F401
    TestRecord, TestScore, Exam, ExamSection, Score, Quiz,  # noqa: F401
    QuizAttempt, Homework, HomeworkStatus, ClassSession,  # noqa: F401
    Attendance, FeeLedger, SupportTicket, MigrationLog,  # noqa: F401
    StudyResource, study_resource_assignments, ParentInteraction,  # noqa: F401
    AIGeneratedSet, GeneratedQuestion  # noqa: F401
)
from app.helpers import (  # noqa: E402
    is_safe_url, send_smart_email, send_report_email, send_reset_email,  # noqa: F401
    calculate_teacher_bill, _generate_family_code, _generate_student_code,  # noqa: F401
    generate_upi_link, generate_qr_url, get_ai_service_config,  # noqa: F401
    format_ist_date  # noqa: F401
)
from app.utils import parse_ist, to_utc, to_ist  # noqa: E402, F401
from app.context_processors import check_teacher_onboarding, register_context_processors  # noqa: E402, F401

import google.genai as genai  # noqa: E402
from google.genai import types as genai_types  # noqa: E402, F401
from itsdangerous import URLSafeTimedSerializer  # noqa: E402

# --- Sentry — Server-side error monitoring ---
# Initialized before the app is created so it captures ALL errors,
# including startup failures. Silently disabled if SENTRY_DSN is not set.
_sentry_dsn = os.environ.get('SENTRY_DSN')
if _sentry_dsn:
    sentry_sdk.init(
        dsn=_sentry_dsn,
        send_default_pii=False,         # never send PII to Sentry
        traces_sample_rate=1.0,         # 100% of transactions for performance monitoring
        profiles_sample_rate=1.0,       # profiling (tune down in high-traffic prod)
    )

# Global logger for blueprints
log = logging.getLogger('app')

# Token serializer for password resets
ts = URLSafeTimedSerializer(os.environ.get('FLASK_SECRET_KEY', 'dev-only-local-secret-key'))  # re-initialized in create_app with app.secret_key

# --- S12: Gemini Prompt Cap Backward Compatibility ---
GEMINI_PROMPT_MAX_CHARS = int(os.environ.get('GEMINI_PROMPT_MAX_CHARS', '20000'))

class GeminiPromptTooLarge(ValueError):
    """Raised when a caller exceeds GEMINI_PROMPT_MAX_CHARS."""

def _gemini_prompt_len(contents) -> int:
    if contents is None:
        return 0
    if isinstance(contents, str):
        return len(contents)
    try:
        return len(repr(contents))
    except Exception:
        return 0

def gemini_generate(contents, *, model: str = "gemini-3.0-flash", **kwargs):
    from app.extensions import gemini_client
    if not gemini_client:
        raise RuntimeError("Gemini client not configured (missing GEMINI_API_KEY)")
    size = _gemini_prompt_len(contents)
    if size > GEMINI_PROMPT_MAX_CHARS:
        raise GeminiPromptTooLarge(
            f"Prompt size {size} exceeds cap of {GEMINI_PROMPT_MAX_CHARS} chars"
        )
    
    # Ensure safety_settings are configured to control filtering thresholds
    config = kwargs.get('config')
    if config is None:
        from google.genai import types as genai_types
        safety_settings = [
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            ),
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            ),
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            ),
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            ),
        ]
        kwargs['config'] = genai_types.GenerateContentConfig(safety_settings=safety_settings)
    elif isinstance(config, dict):
        if 'safety_settings' not in config:
            from google.genai import types as genai_types
            config['safety_settings'] = [
                genai_types.SafetySetting(
                    category=genai_types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                    threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                ),
                genai_types.SafetySetting(
                    category=genai_types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                    threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                ),
                genai_types.SafetySetting(
                    category=genai_types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                    threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                ),
                genai_types.SafetySetting(
                    category=genai_types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                    threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                ),
            ]
    elif hasattr(config, 'safety_settings') and not config.safety_settings:
        from google.genai import types as genai_types
        config.safety_settings = [
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            ),
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            ),
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            ),
            genai_types.SafetySetting(
                category=genai_types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            ),
        ]

    return gemini_client.models.generate_content(
        model=model, contents=contents, **kwargs
    )

# C3: lazy backward-compat singleton for `from app import app` (scripts/tests).
# wsgi.py calls create_app() itself, so building an instance eagerly here made
# every boot run create_app() — schema guards included — twice.
# TODO: migrate scripts to create_app() and remove this layer.
_default_app = None


def __getattr__(name):
    if name == 'app':
        global _default_app
        if _default_app is None:
            _default_app = create_app()
        return _default_app
    if name == 'gemini_client':
        from app.extensions import gemini_client
        return gemini_client
    if name == 'supabase_client':
        from app.extensions import supabase_client
        return supabase_client
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")

def _ensure_model_tables(app):
    """Idempotent runtime guard: create any model table missing in the live DB.

    Backstops the chronic drift between SQLAlchemy models and alembic
    migrations on this project. Many model tables were added (study_resources,
    study_resource_assignments, quizzes, quiz_attempts, badges, student_badges,
    dashboard_batches, syllabus_topics, curriculum_master, class_schedule,
    student_posts, student_roster, etc.) without corresponding alembic
    migrations, so production Postgres boots with a partial schema and crashes
    the first time a request touches one of the missing tables. Two confirmed
    symptoms:

      * delete_class → 'relation "study_resource_assignments" does not exist'
      * dispatch_monthly_reports → quiz_attempts SELECT fails

    db.create_all() is idempotent: it inspects the live DB and only emits
    CREATE TABLE for tables that don't yet exist. It NEVER alters or drops an
    existing table, so there is no data-loss risk and no interference with
    alembic-tracked tables. We log which tables we created so the drift is
    visible in Render logs.

    Safe to call on every boot. Logs failures but never raises — startup must
    continue even if introspection or DDL fails (e.g. read-replica).
    """
    try:
        from sqlalchemy import inspect
        before = set(inspect(db.engine).get_table_names())
        db.create_all()
        after = set(inspect(db.engine).get_table_names())
        created = sorted(after - before)
        if created:
            app.logger.warning(
                "[schema-guard] Created %d missing table(s): %s",
                len(created), ", ".join(created),
            )
    except Exception as e:  # noqa: BLE001
        app.logger.error("[schema-guard] create_all() failed: %s", e)


def _ensure_file_hash_columns(app):
    """Idempotent runtime guard: add `file_hash` column to `study_resources`
    and `homeworks` if missing. Backstops alembic migrations 0010/0011 in
    production where the upgrade step has been observed to skip silently.

    Safe to call on every boot. Logs failures but never raises — startup
    must continue even if introspection or DDL fails (e.g. read-replica).
    """
    try:
        from sqlalchemy import inspect, text
        insp = inspect(db.engine)
        existing_tables = set(insp.get_table_names())
        dialect = db.engine.dialect.name  # 'postgresql' | 'sqlite' | ...

        targets = [
            ('study_resources', 'file_hash', 'VARCHAR(255)'),
            ('homeworks',       'file_hash', 'VARCHAR(255)'),
        ]
        for table, column, coltype in targets:
            if table not in existing_tables:
                continue
            cols = {c['name'] for c in insp.get_columns(table)}
            try:
                with db.engine.begin() as conn:
                    if column not in cols:
                        if dialect == 'postgresql':
                            conn.execute(text(
                                f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {coltype}"
                            ))
                        else:
                            conn.execute(text(
                                f"ALTER TABLE {table} ADD COLUMN {column} {coltype}"
                            ))
                        app.logger.warning(
                            "[schema-guard] Added missing column %s.%s.", table, column
                        )
                    elif dialect == 'postgresql':
                        # Resize column if it already exists to VARCHAR(255) in PostgreSQL
                        conn.execute(text(
                            f"ALTER TABLE {table} ALTER COLUMN {column} TYPE {coltype}"
                        ))
            except Exception as ddl_err:  # noqa: BLE001
                app.logger.error("[schema-guard] Failed to sync column %s.%s: %s", table, column, ddl_err)
    except Exception as e:  # noqa: BLE001
        # Inspector failures, missing engine, etc. — never crash app boot.
        app.logger.error("[schema-guard] Skipped schema check: %s", e)


def _ensure_plan_columns(app):
    """Idempotent runtime guard: add `plan_type` and `credits_reset_at` columns
    to `users` if missing. Backstops alembic migration 0012 in production where
    the upgrade step may not have run yet.

    Safe to call on every boot. Logs failures but never raises.
    """
    try:
        from sqlalchemy import inspect, text
        insp = inspect(db.engine)
        existing_tables = set(insp.get_table_names())
        if 'users' not in existing_tables:
            return
        dialect = db.engine.dialect.name
        cols = {c['name'] for c in insp.get_columns('users')}

        targets = [
            ('plan_type', "VARCHAR(20) NOT NULL DEFAULT 'starter'"),
            ('credits_reset_at', 'TIMESTAMP'),
        ]
        for column, coltype in targets:
            if column in cols:
                continue
            try:
                with db.engine.begin() as conn:
                    if dialect == 'postgresql':
                        conn.execute(text(
                            f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {column} {coltype}"
                        ))
                    else:
                        conn.execute(text(
                            f"ALTER TABLE users ADD COLUMN {column} {coltype}"
                        ))
                app.logger.warning(
                    "[schema-guard] Added missing column users.%s (alembic migration 0012 had not run).",
                    column,
                )
            except Exception as ddl_err:  # noqa: BLE001
                app.logger.error("[schema-guard] Failed to add users.%s: %s", column, ddl_err)
    except Exception as e:  # noqa: BLE001
        app.logger.error("[schema-guard] Skipped plan columns check: %s", e)


def _ensure_consent_columns(app):
    """Idempotent runtime guard: add `consent_granted` and `consent_timestamp` columns
    to `users` if missing. Backstops parental consent tracking in production.

    Safe to call on every boot. Logs failures but never raises.
    """
    try:
        from sqlalchemy import inspect, text
        insp = inspect(db.engine)
        existing_tables = set(insp.get_table_names())
        if 'users' not in existing_tables:
            return
        dialect = db.engine.dialect.name
        cols = {c['name'] for c in insp.get_columns('users')}

        targets = [
            ('consent_granted', "BOOLEAN NOT NULL DEFAULT FALSE"),
            ('consent_timestamp', 'TIMESTAMP'),
        ]
        for column, coltype in targets:
            if column in cols:
                continue
            try:
                with db.engine.begin() as conn:
                    if dialect == 'postgresql':
                        conn.execute(text(
                            f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {column} {coltype}"
                        ))
                    else:
                        conn.execute(text(
                            f"ALTER TABLE users ADD COLUMN {column} {coltype}"
                        ))
                app.logger.warning(
                    "[schema-guard] Added missing column users.%s.",
                    column,
                )
            except Exception as ddl_err:  # noqa: BLE001
                app.logger.error("[schema-guard] Failed to add users.%s: %s", column, ddl_err)
    except Exception as e:  # noqa: BLE001
        app.logger.error("[schema-guard] Skipped consent columns check: %s", e)


def _ensure_profile_onboarding_columns(app):
    """Idempotent runtime guard: add `avatar_url` and `has_completed_profile_onboarding` columns to `users` if missing."""
    try:
        from sqlalchemy import inspect, text
        insp = inspect(db.engine)
        existing_tables = set(insp.get_table_names())
        if 'users' not in existing_tables:
            return
        dialect = db.engine.dialect.name
        cols = {c['name'] for c in insp.get_columns('users')}

        targets = [
            ('avatar_url', "VARCHAR(500)"),
            ('has_completed_profile_onboarding', "BOOLEAN NOT NULL DEFAULT FALSE"),
        ]
        for column, coltype in targets:
            if column in cols:
                continue
            try:
                with db.engine.begin() as conn:
                    if dialect == 'postgresql':
                        conn.execute(text(
                            f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {column} {coltype}"
                        ))
                    else:
                        conn.execute(text(
                            f"ALTER TABLE users ADD COLUMN {column} {coltype}"
                        ))
                app.logger.warning(
                    "[schema-guard] Added missing column users.%s.",
                    column,
                )
            except Exception as ddl_err:  # noqa: BLE001
                app.logger.error("[schema-guard] Failed to add users.%s: %s", column, ddl_err)
    except Exception as e:  # noqa: BLE001
        app.logger.error("[schema-guard] Skipped profile onboarding columns check: %s", e)


def _ensure_student_access_token(app):
    """Idempotent runtime guard: add `access_token` and `parent_phone` columns to `student_profiles` if missing."""
    try:
        from sqlalchemy import inspect, text
        import uuid
        insp = inspect(db.engine)
        existing_tables = set(insp.get_table_names())
        dialect = db.engine.dialect.name
        
        if 'student_profiles' not in existing_tables:
            return
            
        # Enable uuid-ossp extension in PostgreSQL if needed
        if dialect == 'postgresql':
            try:
                with db.engine.begin() as conn:
                    conn.execute(text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"'))
            except Exception as ext_err:
                app.logger.error("[schema-guard] Failed to create uuid-ossp extension: %s", ext_err)

        cols = {c['name'] for c in insp.get_columns('student_profiles')}
        
        # Add access_token column if missing
        if 'access_token' not in cols:
            try:
                with db.engine.begin() as conn:
                    if dialect == 'postgresql':
                        conn.execute(text(
                            "ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS access_token VARCHAR(100) UNIQUE DEFAULT uuid_generate_v4()"
                        ))
                    else:
                        conn.execute(text(
                            "ALTER TABLE student_profiles ADD COLUMN access_token VARCHAR(100)"
                        ))
                app.logger.warning("[schema-guard] Added missing column student_profiles.access_token.")
            except Exception as ddl_err:
                app.logger.error("[schema-guard] Failed to add student_profiles.access_token: %s", ddl_err)

        # Add parent_phone column if missing
        if 'parent_phone' not in cols:
            try:
                with db.engine.begin() as conn:
                    if dialect == 'postgresql':
                        conn.execute(text(
                            "ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS parent_phone VARCHAR(20)"
                        ))
                    else:
                        conn.execute(text(
                            "ALTER TABLE student_profiles ADD COLUMN parent_phone VARCHAR(20)"
                        ))
                app.logger.warning("[schema-guard] Added missing column student_profiles.parent_phone.")
            except Exception as ddl_err:
                app.logger.error("[schema-guard] Failed to add student_profiles.parent_phone: %s", ddl_err)
                
        # Add avatar_emoji column if missing
        if 'avatar_emoji' not in cols:
            try:
                with db.engine.begin() as conn:
                    if dialect == 'postgresql':
                        conn.execute(text(
                            "ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS avatar_emoji VARCHAR(20)"
                        ))
                    else:
                        conn.execute(text(
                            "ALTER TABLE student_profiles ADD COLUMN avatar_emoji VARCHAR(20)"
                        ))
                app.logger.warning("[schema-guard] Added missing column student_profiles.avatar_emoji.")
            except Exception as ddl_err:
                app.logger.error("[schema-guard] Failed to add student_profiles.avatar_emoji: %s", ddl_err)

                
        # Backfill any existing students with missing tokens
        try:
            with app.app_context():
                from app.models.student import StudentProfile
                null_students = StudentProfile.query.filter(
                    (StudentProfile.access_token.is_(None)) | (StudentProfile.access_token == '')
                ).all()
                if null_students:
                    for s in null_students:
                        s.access_token = str(uuid.uuid4())
                    db.session.commit()
                    app.logger.info("[schema-guard] Backfilled %d empty student access tokens.", len(null_students))
        except Exception as fill_err:
            db.session.rollback()
            app.logger.error("[schema-guard] Failed to backfill student access tokens: %s", fill_err)
            
    except Exception as e:
        app.logger.error("[schema-guard] Student token check skipped: %s", e)


def _ensure_institute_and_missing_columns(app):
    """Idempotent runtime guard: ensure all new multi-tenancy/institute columns 
    and other missing columns exist on existing tables.
    """
    try:
        from sqlalchemy import inspect, text
        insp = inspect(db.engine)
        existing_tables = set(insp.get_table_names())
        dialect = db.engine.dialect.name

        targets = [
            # users table
            ('users', 'uuid', 'VARCHAR(36)', 'VARCHAR(36)'),
            ('users', 'display_name', 'VARCHAR(150)', 'VARCHAR(150)'),
            ('users', 'app_metadata_json', 'TEXT', 'TEXT'),
            ('users', 'trial_started_at', 'TIMESTAMP', 'TIMESTAMP'),
            ('users', 'created_at', 'TIMESTAMP', 'TIMESTAMP'),
            ('users', 'student_code', 'VARCHAR(12)', 'VARCHAR(12)'),
            ('users', 'linked_teacher_id', 'INTEGER REFERENCES users(id)', 'INTEGER'),
            ('users', 'linked_batch_id', 'INTEGER REFERENCES batches(id)', 'INTEGER'),
            ('users', 'linked_at', 'TIMESTAMP', 'TIMESTAMP'),
            ('users', 'parent_guardian_email', 'VARCHAR(255)', 'VARCHAR(255)'),
            ('users', 'age', 'INTEGER', 'INTEGER'),
            ('users', 'primary_institute_id', 'INTEGER REFERENCES institutes(id) ON DELETE SET NULL', 'INTEGER'),
            ('users', 'institute_admin_of', 'INTEGER REFERENCES institutes(id) ON DELETE SET NULL', 'INTEGER'),

            # course_classes table
            ('course_classes', 'institute_id', 'INTEGER REFERENCES institutes(id) ON DELETE SET NULL', 'INTEGER'),

            # batches table
            ('batches', 'is_dormant', 'BOOLEAN NOT NULL DEFAULT FALSE', 'BOOLEAN NOT NULL DEFAULT 0'),
            ('batches', 'dormant_until', 'DATE', 'DATE'),
            ('batches', 'dormant_allowance_used', 'INTEGER NOT NULL DEFAULT 0', 'INTEGER NOT NULL DEFAULT 0'),
            ('batches', 'institute_id', 'INTEGER REFERENCES institutes(id) ON DELETE SET NULL', 'INTEGER'),

            # student_profiles table
            ('student_profiles', 'has_deep_insight', 'BOOLEAN NOT NULL DEFAULT FALSE', 'BOOLEAN NOT NULL DEFAULT 0'),
            ('student_profiles', 'date_of_birth', 'DATE', 'DATE'),
            ('student_profiles', 'created_at', 'TIMESTAMP', 'TIMESTAMP'),
            ('student_profiles', 'institute_id', 'INTEGER REFERENCES institutes(id) ON DELETE SET NULL', 'INTEGER'),

            # fee_ledger table
            ('fee_ledger', 'institute_id', 'INTEGER REFERENCES institutes(id) ON DELETE SET NULL', 'INTEGER'),

            # attendance table
            ('attendance', 'institute_id', 'INTEGER REFERENCES institutes(id) ON DELETE SET NULL', 'INTEGER'),

            # exams table
            ('exams', 'institute_id', 'INTEGER REFERENCES institutes(id) ON DELETE SET NULL', 'INTEGER'),

            # scores table
            ('scores', 'exam_section_id', 'INTEGER REFERENCES exam_sections(id) ON DELETE SET NULL', 'INTEGER'),
            ('scores', 'institute_id', 'INTEGER REFERENCES institutes(id) ON DELETE SET NULL', 'INTEGER'),

            # homeworks table
            ('homeworks', 'resource_url', 'VARCHAR(500)', 'VARCHAR(500)'),
            ('homeworks', 'topic_name', 'VARCHAR(200)', 'VARCHAR(200)'),
            ('homeworks', 'created_at', 'TIMESTAMP', 'TIMESTAMP'),
            ('homeworks', 'institute_id', 'INTEGER REFERENCES institutes(id) ON DELETE SET NULL', 'INTEGER'),

            # class_sessions table
            ('class_sessions', 'topic_id', 'INTEGER REFERENCES topics(id) ON DELETE SET NULL', 'INTEGER'),
            ('class_sessions', 'portion_notes', 'TEXT', 'TEXT'),
            ('class_sessions', 'is_final_lesson', 'BOOLEAN NOT NULL DEFAULT FALSE', 'BOOLEAN NOT NULL DEFAULT 0'),

            # syllabus_topics table — order_index missing in prod (UndefinedColumn on /course/<id>)
            ('syllabus_topics', 'order_index', 'INTEGER NOT NULL DEFAULT 0', 'INTEGER NOT NULL DEFAULT 0'),
        ]

        for table, column, pg_type, sqlite_type in targets:
            if table not in existing_tables:
                continue
            cols = {c['name'] for c in insp.get_columns(table)}
            if column in cols:
                continue
            try:
                coltype = pg_type if dialect == 'postgresql' else sqlite_type
                with db.engine.begin() as conn:
                    if dialect == 'postgresql':
                        conn.execute(text(
                            f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {coltype}"
                        ))
                    else:
                        conn.execute(text(
                            f"ALTER TABLE {table} ADD COLUMN {column} {coltype}"
                        ))
                app.logger.warning(
                    "[schema-guard] Added missing column %s.%s (%s).", table, column, coltype
                )
            except Exception as ddl_err:
                app.logger.error("[schema-guard] Failed to add column %s.%s: %s", table, column, ddl_err)

        # Create indexes for multi-tenancy columns if the table exists
        index_queries = [
            ('users', 'idx_users_primary_institute_id', 'users(primary_institute_id)'),
            ('users', 'idx_users_institute_admin_of', 'users(institute_admin_of)'),
            ('course_classes', 'idx_course_classes_institute_id', 'course_classes(institute_id)'),
            ('batches', 'idx_batches_institute_id', 'batches(institute_id)'),
            ('student_profiles', 'idx_student_profiles_institute_id', 'student_profiles(institute_id)'),
            ('fee_ledger', 'idx_fee_ledger_institute_id', 'fee_ledger(institute_id)'),
            ('attendance', 'idx_attendance_institute_id', 'attendance(institute_id)'),
            ('exams', 'idx_exams_institute_id', 'exams(institute_id)'),
            ('scores', 'idx_scores_institute_id', 'scores(institute_id)'),
            ('homeworks', 'idx_homeworks_institute_id', 'homeworks(institute_id)'),
            ('institute_invitations', 'idx_institute_invitations_institute_id', 'institute_invitations(institute_id)'),
        ]

        for table, index_name, target_expr in index_queries:
            if table not in existing_tables:
                continue
            try:
                with db.engine.begin() as conn:
                    conn.execute(text(
                        f"CREATE INDEX IF NOT EXISTS {index_name} ON {target_expr}"
                    ))
                app.logger.warning(
                    "[schema-guard] Ensured index %s ON %s.", index_name, target_expr
                )
            except Exception as idx_err:
                app.logger.error("[schema-guard] Failed to create index %s: %s", index_name, idx_err)
    except Exception as e:
        app.logger.error("[schema-guard] Skipped institute columns check: %s", e)


def create_app(test_config=None):
    root_path = os.path.dirname(os.path.abspath(__file__))
    app = Flask(__name__, 
                static_folder=os.path.join(root_path, '..', 'static'), 
                template_folder=os.path.join(root_path, '..', 'templates'))
    
    # --- Configuration ---
    # Load basic config from environment
    _secret = os.environ.get('FLASK_SECRET_KEY')
    _is_prod = (
        bool(os.environ.get('RENDER'))
        or bool(os.environ.get('IS_PRODUCTION'))
        or os.environ.get('FLASK_ENV') == 'production'
        or bool(os.environ.get('HETZNER'))  # Hetzner VPS deployment
    )
    _is_pr = bool(os.environ.get('IS_PULL_REQUEST'))

    if _is_prod and not _is_pr:
        if not _secret:
            raise RuntimeError(
                "FLASK_SECRET_KEY env var is required in production. "
                "Generate with: python -c \"import secrets; print(secrets.token_hex(32))\""
            )
        if not os.environ.get('DATABASE_URL'):
            raise RuntimeError(
                "DATABASE_URL env var is required in production. "
                "Ensure a valid PostgreSQL connection string is set."
            )
    elif _is_pr:
        app.logger.warning(
            "[config] Pull Request Preview detected. Skipping fatal env checks "
            "and falling back to defaults."
        )

    app.config['SECRET_KEY'] = _secret or 'dev-only-local-secret-key'
    app.config['WTF_CSRF_ENABLED'] = os.environ.get('WTF_CSRF_ENABLED', 'true').lower() in ['true', '1', 'yes']
    if os.environ.get('APP_ENV') == 'testing':
        app.config['TESTING'] = True
        app.config['RATELIMIT_ENABLED'] = False
        app.config['WTF_CSRF_ENABLED'] = False
    
    db_url = os.environ.get('DATABASE_URL')
    if db_url:
        if db_url.startswith('postgres://'):
            db_url = db_url.replace('postgres://', 'postgresql://', 1)
        if db_url.startswith('sqlite:///') and not db_url.startswith('sqlite:////'):
            # Make it absolute based on project root
            db_name = db_url.replace('sqlite:///', '')
            abs_db = os.path.abspath(os.path.join(app.root_path, '..', db_name))
            db_url = f'sqlite:///{abs_db}'
        app.config['SQLALCHEMY_DATABASE_URI'] = db_url.strip()
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    else:
        # Force absolute path to the root database to avoid instance/ confusion
        root_db = os.path.abspath(os.path.join(app.root_path, '..', 'tutortrack.db'))
        app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{root_db}'
    
    # S18 DEBUG: Print DB URI to console
    db_path = app.config['SQLALCHEMY_DATABASE_URI']
    if db_path.startswith('sqlite:///'):
        rel_path = db_path.replace('sqlite:///', '')
        abs_path = os.path.abspath(rel_path)
        file_size = os.path.getsize(abs_path) if os.path.exists(abs_path) else -1
        print(f" * Using Database: {db_path} (Absolute: {abs_path}, Size: {file_size} bytes)")
    else:
        print(f" * Using Database: {db_path}")
    
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # C2: Connection-pool hardening for Postgres. pool_pre_ping revalidates
    # connections dropped by the server/pgbouncer; pool_recycle stays under
    # typical idle-connection timeouts. Sized for gunicorn workers*threads
    # (2x2 default) — pool_size 5 + max_overflow 5 per worker is ample.
    # SQLite (dev/tests) is excluded: its pool classes reject these args.
    if app.config['SQLALCHEMY_DATABASE_URI'].startswith('postgresql'):
        app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
            'pool_pre_ping': True,
            'pool_recycle': 280,
            'pool_size': int(os.environ.get('DB_POOL_SIZE', '5')),
            'max_overflow': int(os.environ.get('DB_MAX_OVERFLOW', '5')),
            'pool_timeout': 30,
        }

    app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024
    
    # Mail
    app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
    app.config['MAIL_PORT'] = int(os.environ.get('MAIL_PORT', 587))
    app.config['MAIL_USE_TLS'] = os.environ.get('MAIL_USE_TLS', 'true').lower() in ['true', '1', 'yes']
    app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME')
    app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD')
    app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_USERNAME', 'support@thetutortrack.com')

    # Google OAuth
    app.config['GOOGLE_CLIENT_ID'] = os.environ.get('GOOGLE_CLIENT_ID')
    app.config['GOOGLE_CLIENT_SECRET'] = os.environ.get('GOOGLE_CLIENT_SECRET')

    # --- Constants (Re-exposed for blueprints) ---
    app.config['GEMINI_PROMPT_MAX_CHARS'] = int(os.environ.get('GEMINI_PROMPT_MAX_CHARS', '20000'))
    app.config['ALLOWED_UPLOAD_EXTENSIONS'] = {'.pdf', '.doc', '.docx', '.ppt', '.pptx',
                                               '.xls', '.xlsx', '.png', '.jpg', '.jpeg',
                                               '.gif', '.webp', '.txt', '.csv', '.zip'}
    app.config['SUPABASE_HOMEWORK_BUCKET'] = os.environ.get('SUPABASE_HOMEWORK_BUCKET', 'homework-materials')
    app.config['UPLOAD_FOLDER'] = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "instance", "uploads"
    )

    if test_config:
        app.config.from_mapping(test_config)

    # --- Extensions ---
    db.init_app(app)
    
    # Auto-create tables in testing env to ensure CI stability
    if os.environ.get('APP_ENV') == 'testing':
        with app.app_context():
            db.create_all()

    migrate.init_app(app, db)

    # --- Runtime schema safety guard ---
    # Order matters:
    #   1. _ensure_model_tables → create any model table missing in prod
    #      (covers study_resource_assignments, quiz_attempts, etc.)
    #   2. _ensure_file_hash_columns → add file_hash column where it's missing
    #      on already-existing study_resources / homeworks tables
    # Both are idempotent and safe to run on every boot.
    if os.environ.get('FLASK_SKIP_SCHEMA_GUARD') != 'true':
        with app.app_context():
            _ensure_model_tables(app)
            _ensure_file_hash_columns(app)
            _ensure_plan_columns(app)
            _ensure_consent_columns(app)
            _ensure_student_access_token(app)
            _ensure_institute_and_missing_columns(app)
            _ensure_profile_onboarding_columns(app)
    csrf.init_app(app)
    limiter.init_app(app)
    mail.init_app(app)
    login_manager.init_app(app)
    oauth.init_app(app)

    # --- Security Headers via Flask-Talisman ---
    try:
        from flask_talisman import Talisman
        _csp = {
            'default-src': "'self'",
            'script-src': [
                "'self'",
                "'unsafe-inline'",
                "https://cdn.tailwindcss.com",
                "https://unpkg.com",
                "https://accounts.google.com",
                "https://cdn.jsdelivr.net",
                "https://us-assets.i.posthog.com",
                "https://browser.sentry-cdn.com",
            ],
            'style-src': [
                "'self'",
                "'unsafe-inline'",
                "https://fonts.googleapis.com",
                "https://cdn.jsdelivr.net",
                "https://unpkg.com",
            ],
            'font-src': ["'self'", "https://unpkg.com", "https://fonts.gstatic.com", "data:"],
            'img-src': [
                "'self'", "data:", "blob:", "https:",
            ],
            'connect-src': [
                "'self'",
                "https://*.supabase.co",
                "https://accounts.google.com",
                "https://generativelanguage.googleapis.com",
                "https://us.i.posthog.com",
                "https://unpkg.com",
            ],
            'frame-src': ["'self'", "https://accounts.google.com"],
            'object-src': "'none'",
            'base-uri': "'self'",
        }
        _is_production = (
            os.environ.get('FLASK_ENV') == 'production'
            or bool(os.environ.get('RENDER'))
            or bool(os.environ.get('IS_PRODUCTION'))
            or bool(os.environ.get('HETZNER'))
        )
        _nonce_in = None if app.config.get('TESTING') else ['script-src']
        Talisman(
            app,
            force_https=_is_production,
            strict_transport_security=_is_production,
            strict_transport_security_max_age=31536000,
            strict_transport_security_include_subdomains=True,
            strict_transport_security_preload=False,
            content_security_policy=_csp,
            content_security_policy_nonce_in=_nonce_in,
            frame_options='DENY',
            referrer_policy='strict-origin-when-cross-origin',
            session_cookie_secure=_is_production,
            session_cookie_http_only=True,
        )
    except ImportError:
        app.logger.warning("[security] flask-talisman not installed; security headers OFF")

    # --- Clients ---
    
    gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if gemini_key:
        from app import extensions
        extensions.gemini_client = genai.Client(api_key=gemini_key)
        # S12 monkeypatch: enforce prompt size limit across all Gemini call sites
        if extensions.gemini_client is not None:
            _orig_generate_content = extensions.gemini_client.models.generate_content

            def _guarded_generate_content(*args, **kwargs):
                contents = kwargs.get('contents')
                if contents is None and len(args) >= 2:
                    contents = args[1]
                size = _gemini_prompt_len(contents)
                if size > GEMINI_PROMPT_MAX_CHARS:
                    raise GeminiPromptTooLarge(
                        f"Prompt size {size} exceeds cap of {GEMINI_PROMPT_MAX_CHARS} chars"
                    )
                
                # Ensure safety_settings are configured to control filtering thresholds
                config = kwargs.get('config')
                if config is None:
                    from google.genai import types as genai_types
                    safety_settings = [
                        genai_types.SafetySetting(
                            category=genai_types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                            threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                        ),
                        genai_types.SafetySetting(
                            category=genai_types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                            threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                        ),
                        genai_types.SafetySetting(
                            category=genai_types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                            threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                        ),
                        genai_types.SafetySetting(
                            category=genai_types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                            threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                        ),
                    ]
                    kwargs['config'] = genai_types.GenerateContentConfig(safety_settings=safety_settings)
                elif isinstance(config, dict):
                    if 'safety_settings' not in config:
                        from google.genai import types as genai_types
                        config['safety_settings'] = [
                            genai_types.SafetySetting(
                                category=genai_types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                            ),
                            genai_types.SafetySetting(
                                category=genai_types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                            ),
                            genai_types.SafetySetting(
                                category=genai_types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                            ),
                            genai_types.SafetySetting(
                                category=genai_types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                                threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                            ),
                        ]
                elif hasattr(config, 'safety_settings') and not config.safety_settings:
                    from google.genai import types as genai_types
                    config.safety_settings = [
                        genai_types.SafetySetting(
                            category=genai_types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                            threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                        ),
                        genai_types.SafetySetting(
                            category=genai_types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                            threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                        ),
                        genai_types.SafetySetting(
                            category=genai_types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                            threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                        ),
                        genai_types.SafetySetting(
                            category=genai_types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                            threshold=genai_types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                        ),
                    ]
                return _orig_generate_content(*args, **kwargs)

            extensions.gemini_client.models.generate_content = _guarded_generate_content
        
    supa_url = os.environ.get("SUPABASE_URL")
    supa_key = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_KEY")
    if supa_url and supa_key:
        from supabase import create_client
        from app import extensions
        extensions.supabase_client = create_client(supa_url, supa_key)


    # --- Login Manager ---
    login_manager.login_view = 'auth.login'
    login_manager.login_message_category = 'info'
    
    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    # --- Blueprints ---
    from blueprints.auth import bp as auth_bp
    app.register_blueprint(auth_bp)
    
    from blueprints.admin import bp as admin_bp
    app.register_blueprint(admin_bp)
    
    from blueprints.teacher import bp as teacher_bp
    app.register_blueprint(teacher_bp)
    
    from blueprints.teacher_content import bp as teacher_content_bp
    app.register_blueprint(teacher_content_bp)
    
    from blueprints.teacher_api import bp as teacher_api_bp
    app.register_blueprint(teacher_api_bp)
    
    from blueprints.student import bp as student_bp
    app.register_blueprint(student_bp)
    
    from blueprints.parent import bp as parent_bp
    app.register_blueprint(parent_bp)
    
    from blueprints.pages import bp as pages_bp
    app.register_blueprint(pages_bp)
    
    from blueprints.api import bp as api_bp
    app.register_blueprint(api_bp)

    from blueprints.institute import bp as institute_bp
    app.register_blueprint(institute_bp)

    if app.config.get('TESTING') or os.environ.get('APP_ENV') == 'development':
        from blueprints.testing import bp as testing_bp
        app.register_blueprint(testing_bp)
    
    from blueprints.whatsapp_api import bp as whatsapp_api_bp
    app.register_blueprint(whatsapp_api_bp)
    csrf.exempt(whatsapp_api_bp)  # Gupshup webhook POSTs have no CSRF token

    from blueprints.uploads import bp as uploads_bp
    app.register_blueprint(uploads_bp)

    # --- Globals & Context Processors ---
    @app.context_processor
    def inject_now():
        import datetime
        return {'now': datetime.datetime.now()}

    @app.before_request
    def check_student_jwt_auth():
        from flask_login import current_user, login_user
        from app.models.user import User
        import jwt
        
        # Only attempt JWT auth if the current session/user is not authenticated
        if not current_user.is_authenticated:
            # Check cookie or Authorization header
            token = request.cookies.get('tutortrack_student_token')
            if not token:
                auth_header = request.headers.get('Authorization', '')
                if auth_header.startswith('Bearer '):
                    token = auth_header.split(' ', 1)[1]
            
            if token:
                try:
                    secret_key = app.config['SECRET_KEY']
                    payload = jwt.decode(token, secret_key, algorithms=['HS256'])
                    if payload.get('role') == 'student':
                        student_profile_id = payload.get('student_profile_id')
                        student_user_id = payload.get('user_id')
                        
                        sp = db.session.get(StudentProfile, student_profile_id)
                        user = db.session.get(User, student_user_id)
                        
                        if sp and user:
                            # Safely propagate to standard Flask session and log in the user
                            session['student_profile_id'] = sp.id
                            session['student_profile_name'] = sp.name
                            login_user(user)
                except Exception:
                    db.session.rollback()
                    pass # Ignore invalid or expired tokens gracefully

    @app.before_request
    def force_teacher_profile_onboarding():
        from flask import redirect, url_for, request
        from flask_login import current_user
        if (
            not app.config.get('TESTING')
            and current_user.is_authenticated
            and current_user.role == 'teacher'
            and not getattr(current_user, 'has_completed_profile_onboarding', False)
        ):
            exempt_endpoints = [
                'auth.onboarding',
                'auth.auth_google_callback',  # Never intercept mid-OAuth
                'auth.logout',
                'static',
            ]
            if request.endpoint and request.endpoint not in exempt_endpoints and not request.path.startswith('/api/') and not request.path.startswith('/static/'):
                return redirect(url_for('auth.onboarding'))

    @app.before_request
    def log_request_info():
        # C9: debug-level only — gunicorn/journald capture stdout; no
        # synchronous file appends on the request path.
        if not app.logger.isEnabledFor(logging.DEBUG):
            return
        from flask_login import current_user
        try:
            auth_status = "authenticated" if current_user.is_authenticated else "anonymous"
            user_info = (
                f"user={current_user.username}, role={getattr(current_user, 'role', None)}"
                if current_user.is_authenticated else ""
            )
            app.logger.debug(
                "[request] %s %s | %s | %s",
                request.method, request.path, auth_status, user_info,
            )
        except Exception as e:
            app.logger.debug("[request] Error in logger: %s", e)

    @app.after_request
    def add_security_headers(response):
        if not app.config.get('TESTING'):
            if 'X-Frame-Options' not in response.headers:
                response.headers['X-Frame-Options'] = 'DENY'
            if 'X-Content-Type-Options' not in response.headers:
                response.headers['X-Content-Type-Options'] = 'nosniff'
            if 'X-XSS-Protection' not in response.headers:
                response.headers['X-XSS-Protection'] = '1; mode=block'
            if 'Referrer-Policy' not in response.headers:
                response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
            if os.environ.get('FLASK_ENV') == 'production' or bool(os.environ.get('RENDER')):
                if 'Strict-Transport-Security' not in response.headers:
                    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
        return response

    @app.after_request
    def add_no_cache_headers(response):
        if response.content_type and response.content_type.startswith('text/html'):
            response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        return response


    # --- Global Routes (Optional, or moved to a core blueprint) ---
    @app.route('/')
    def index():
        from flask import render_template, redirect, url_for
        import os
        
        # Get hero carousel images
        hero_dir = os.path.join(app.static_folder, 'images', 'hero_carousel')
        carousel_images = []
        if os.path.exists(hero_dir):
            carousel_images = sorted([f for f in os.listdir(hero_dir) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))])
            
        if current_user.is_authenticated:
            app.logger.debug(
                "[auth] index redirecting authenticated user %s to dashboard",
                current_user.username,
            )
            try:
                return redirect(url_for('dashboard'))
            except Exception:
                return render_template('landing.html', carousel_images=carousel_images)
        return render_template('landing.html', carousel_images=carousel_images)

    @app.route('/dashboard')
    def dashboard():
        from flask import redirect, url_for, flash
        if not current_user.is_authenticated:
            app.logger.debug("[auth] dashboard redirecting unauthenticated user to login")
            return redirect(url_for('auth.login'))

        role = getattr(current_user, 'role', None)
        app.logger.debug(
            "[auth] dashboard loaded for user=%s, role=%s, is_superadmin=%s",
            current_user.username, role, getattr(current_user, 'is_superadmin', None),
        )
        try:
            if role == 'teacher':
                return redirect(url_for('teacher.teacher_dashboard'))
            elif role == 'student':
                return redirect(url_for('student.student_dashboard'))
            elif role == 'parent':
                return redirect(url_for('parent.parent_dashboard'))
            elif role == 'admin':
                return redirect(url_for('admin.admin_dashboard'))
        except Exception as e:
            app.logger.error("[auth] dashboard redirect failed for role %s: %s", role, e)
            flash("Dashboard is currently unavailable. Please try again later.", "error")

        app.logger.warning("[auth] dashboard falling through to index for role=%s", role)
        return redirect(url_for('index'))

    @app.route('/healthz')
    def healthz():
        """Health check endpoint for Render/Kubernetes."""
        try:
            from sqlalchemy import text
            db.session.execute(text('SELECT 1'))
            return {"status": "healthy", "service": "tutortrack-ai"}, 200
        except Exception as e:
            app.logger.error(f"Health check failed: {e}")
            return {"status": "unhealthy", "error": str(e)}, 500

    # Flask-WTF CSRF rejects with 400 + HTML by default. For /api/* this
    # fails the frontend's `await response.json()` and surfaces as
    # "Network error" — the exact symptom reported on dispatch + WhatsApp.
    from flask_wtf.csrf import CSRFError as _CSRFError
    from werkzeug.exceptions import HTTPException as _HTTPException
    from werkzeug.exceptions import MethodNotAllowed as _MethodNotAllowed
    @app.errorhandler(_CSRFError)
    def handle_csrf_error(e):
        from flask import request as _req, jsonify as _jsonify
        path = (_req.path or '')
        if path.startswith('/api/') or _req.is_json or 'application/json' in (_req.headers.get('Accept') or ''):
            return _jsonify({
                'success': False,
                'message': 'Your session expired. Please refresh the page and try again.',
            }), 400
        return (e.description or 'CSRF validation failed'), 400

    # Wrap any 4xx HTTPException raised inside an /api/* route (e.g. 404 from
    # `get_or_404`, 401/403 from auth, 405 from method mismatch) so the
    # response is JSON. Without this, `await response.json()` rejects and the
    # browser shows a generic 'Network error'.
    @app.errorhandler(_HTTPException)
    def handle_http_exception(e):
        from flask import request as _req, jsonify as _jsonify
        path = (_req.path or '')
        wants_json = (
            path.startswith('/api/')
            or _req.is_json
            or 'application/json' in (_req.headers.get('Accept') or '')
        )
        if wants_json and 400 <= (e.code or 500) < 600:
            resp = _jsonify({
                'success': False,
                'message': e.description or e.name or 'Request failed',
            })
            resp.status_code = e.code
            # RFC 9110 §15.5.6: 405 responses MUST include Allow header
            if e.code == 405:
                adapter = app.url_map.bind('')
                try:
                    adapter.match(_req.path)
                except _MethodNotAllowed as mna:
                    resp.headers['Allow'] = ', '.join(sorted(mna.valid_methods or []))
                except Exception:
                    resp.headers['Allow'] = 'GET, POST'
            return resp
        # Non-JSON 405 also needs Allow header (RFC compliance)
        if e.code == 405:
            response = e.get_response()
            adapter = app.url_map.bind('')
            try:
                adapter.match(_req.path)
            except _MethodNotAllowed as mna:
                response.headers['Allow'] = ', '.join(sorted(mna.valid_methods or []))
            except Exception:
                response.headers['Allow'] = 'GET, POST'
            return response
        return e  # default HTML response for non-API routes

    @app.errorhandler(500)
    def handle_500(e):
        """Diagnostic error handler for production.

        For /api/* requests we MUST return JSON. Otherwise the browser's
        `await response.json()` rejects with a SyntaxError and the user
        sees a generic 'Network error' — masking the real cause and
        producing the dispatch/WhatsApp-import bug that's been bouncing
        around for weeks.
        """
        import traceback
        from flask import request as _req, jsonify as _jsonify
        error_msg = traceback.format_exc()
        app.logger.error(f"Internal Server Error Traceback:\n{error_msg}")

        path = (_req.path or '')
        wants_json = (
            path.startswith('/api/')
            or _req.is_json
            or 'application/json' in (_req.headers.get('Accept') or '')
        )
        if wants_json:
            return _jsonify({
                'success': False,
                'message': 'Server error. Please try again or contact support if it persists.',
            }), 500

        if app.debug:
            return f"<h1>Internal Server Error</h1><pre>{error_msg}</pre>", 500
        return render_template('errors/500.html'), 500

    # --- Rate Limiting Fixups ---
    # Re-apply rate limits on routes that were originally decorated in app.py
    # but moved to blueprints. We re-attach via the limiter API here.
    def _attach_limit(endpoint: str, rule: str):
        view = app.view_functions.get(endpoint)
        if view:
            app.view_functions[endpoint] = limiter.limit(rule)(view)

    _attach_limit('auth.api_student_login', "5 per minute; 20 per hour")
    _attach_limit('auth.api_parent_request_otp', "3 per minute; 10 per hour")
    _attach_limit('auth.api_parent_verify_otp',  "5 per minute; 15 per hour")


    # Per-family-code shared limit for student PIN
    def _student_pin_limit(f):
        from flask_limiter.util import get_remote_address
        def key_func():
            return session.get('family_access_code') or get_remote_address()
        return limiter.shared_limit("5 per minute", scope="student_pin", key_func=key_func)(f)

    _login_view = app.view_functions.get('auth.login')
    if _login_view:
        app.view_functions['auth.login'] = _student_pin_limit(_login_view)

    from blueprints.payment import bp as payment_bp
    app.register_blueprint(payment_bp)

    from blueprints.n8n_internal import n8n_internal_bp
    app.register_blueprint(n8n_internal_bp)

    # --- Context Processors ---
    # Registers inject_teacher_courses (→ all_teacher_courses),
    # inject_teacher_notifications, inject_pending_approvals, and inject_globals
    # so they are available in every template render, including the global
    # "Schedule New Class" modal in base.html.
    register_context_processors(app)

    return app


# C3: the eager `app = create_app()` that lived here made every import of the
# package build a full app (schema guards, Sentry, Gemini client) even when
# wsgi.py was about to call create_app() itself. `from app import app` still
# works via the lazy __getattr__ near the top of this module.

