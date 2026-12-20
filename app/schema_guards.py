"""Runtime schema guards (C4 transitional).

Idempotent boot-time DDL that papers over Alembic drift — see
docs/SCHEMA_DRIFT_REPORT.md for the full inventory and the plan to retire
these once reconciliation migration 0019 lands. Skipped entirely when
FLASK_SKIP_SCHEMA_GUARD=true.

Moved verbatim out of app/__init__.py (god-file split); behavior unchanged.
"""
import os

from app.extensions import db


import contextlib
import threading

# When a migration runs the guards, every statement must go through the
# migration's own connection (alembic runs all migrations in one transaction;
# a second connection would wait on its locks forever).
_local = threading.local()

# The migration that absorbed these guards. Once a database is at (or past)
# this revision, the boot-time guards are skipped (audit point 19).
GUARDS_MIGRATION = "0025_absorb_schema_guards"


def _bind():
    return getattr(_local, "conn", None) or db.engine


@contextlib.contextmanager
def _begin():
    conn = getattr(_local, "conn", None)
    if conn is None:
        with db.engine.begin() as c:
            yield c
        return
    if conn.dialect.name == "postgresql":
        # A savepoint, so one failed statement doesn't abort the migration.
        with conn.begin_nested():
            yield conn
    else:
        yield conn


@contextlib.contextmanager
def using_connection(conn):
    """Run guards on ``conn`` (an alembic migration connection)."""
    _local.conn = conn
    try:
        yield
    finally:
        _local.conn = None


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
        before = set(inspect(_bind()).get_table_names())
        db.create_all()
        after = set(inspect(_bind()).get_table_names())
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
        insp = inspect(_bind())
        existing_tables = set(insp.get_table_names())
        dialect = _bind().dialect.name  # 'postgresql' | 'sqlite' | ...

        targets = [
            ('study_resources', 'file_hash', 'VARCHAR(255)'),
            ('homeworks',       'file_hash', 'VARCHAR(255)'),
        ]
        for table, column, coltype in targets:
            if table not in existing_tables:
                continue
            cols_info = insp.get_columns(table)
            cols = {c['name'] for c in cols_info}
            try:
                with _begin() as conn:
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
                        # Resize column if it already exists and is not VARCHAR(255) in PostgreSQL
                        col_info = next(c for c in cols_info if c['name'] == column)
                        curr_type = str(col_info['type']).upper()
                        if "255" not in curr_type:
                            conn.execute(text(
                                f"ALTER TABLE {table} ALTER COLUMN {column} TYPE {coltype}"
                            ))
                            app.logger.warning(
                                "[schema-guard] Altered column type for %s.%s to %s.", table, column, coltype
                            )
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
        insp = inspect(_bind())
        existing_tables = set(insp.get_table_names())
        if 'users' not in existing_tables:
            return
        dialect = _bind().dialect.name
        cols = {c['name'] for c in insp.get_columns('users')}

        targets = [
            ('plan_type', "VARCHAR(20) NOT NULL DEFAULT 'starter'"),
            ('credits_reset_at', 'TIMESTAMP'),
        ]
        for column, coltype in targets:
            if column in cols:
                continue
            try:
                with _begin() as conn:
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
        insp = inspect(_bind())
        existing_tables = set(insp.get_table_names())
        if 'users' not in existing_tables:
            return
        dialect = _bind().dialect.name
        cols = {c['name'] for c in insp.get_columns('users')}

        targets = [
            ('consent_granted', "BOOLEAN NOT NULL DEFAULT FALSE"),
            ('consent_timestamp', 'TIMESTAMP'),
        ]
        for column, coltype in targets:
            if column in cols:
                continue
            try:
                with _begin() as conn:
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
        insp = inspect(_bind())
        existing_tables = set(insp.get_table_names())
        if 'users' not in existing_tables:
            return
        dialect = _bind().dialect.name
        cols = {c['name'] for c in insp.get_columns('users')}

        targets = [
            ('avatar_url', "VARCHAR(500)"),
            ('has_completed_profile_onboarding', "BOOLEAN NOT NULL DEFAULT FALSE"),
        ]
        for column, coltype in targets:
            if column in cols:
                continue
            try:
                with _begin() as conn:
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
        insp = inspect(_bind())
        existing_tables = set(insp.get_table_names())
        dialect = _bind().dialect.name

        if 'student_profiles' not in existing_tables:
            return

        # Enable uuid-ossp extension in PostgreSQL if needed
        if dialect == 'postgresql':
            try:
                with _begin() as conn:
                    conn.execute(text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"'))
            except Exception as ext_err:
                app.logger.error("[schema-guard] Failed to create uuid-ossp extension: %s", ext_err)

        cols = {c['name'] for c in insp.get_columns('student_profiles')}

        # Add access_token column if missing
        if 'access_token' not in cols:
            try:
                with _begin() as conn:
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
                with _begin() as conn:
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
                with _begin() as conn:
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

        # Backfill any existing students with missing tokens using raw SQL to avoid column mismatches
        try:
            with _begin() as conn:
                rows = conn.execute(text(
                    "SELECT id FROM student_profiles WHERE access_token IS NULL OR access_token = ''"
                )).fetchall()
                if rows:
                    for (sid,) in rows:
                        conn.execute(
                            text("UPDATE student_profiles SET access_token = :tok WHERE id = :id"),
                            {"tok": str(uuid.uuid4()), "id": sid}
                        )
                    app.logger.info("[schema-guard] Backfilled %d empty student access tokens.", len(rows))
        except Exception as fill_err:
            app.logger.warning("[schema-guard] Skipped student access token backfill: %s", fill_err)
    except Exception as e:
        app.logger.error("[schema-guard] Student token check skipped: %s", e)


def _ensure_institute_and_missing_columns(app):
    """Idempotent runtime guard: ensure all new multi-tenancy/institute columns
    and other missing columns exist on existing tables.
    """
    try:
        from sqlalchemy import inspect, text
        insp = inspect(_bind())
        existing_tables = set(insp.get_table_names())
        dialect = _bind().dialect.name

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
            ('users', 'phone_number', 'VARCHAR(20)', 'VARCHAR(20)'),
            ('users', 'phone_verified', 'BOOLEAN NOT NULL DEFAULT FALSE', 'BOOLEAN NOT NULL DEFAULT 0'),
            ('users', 'temp_phone', 'VARCHAR(20)', 'VARCHAR(20)'),
            ('users', 'otp_attempts', 'INTEGER NOT NULL DEFAULT 0', 'INTEGER NOT NULL DEFAULT 0'),
            ('users', 'otp_cooldown_ends_at', 'TIMESTAMP', 'TIMESTAMP'),
            ('users', 'whatsapp_usage_count', 'INTEGER NOT NULL DEFAULT 0', 'INTEGER NOT NULL DEFAULT 0'),
            ('users', 'whatsapp_extra_credits', 'INTEGER NOT NULL DEFAULT 0', 'INTEGER NOT NULL DEFAULT 0'),
            ('users', 'whatsapp_reset_at', 'TIMESTAMP', 'TIMESTAMP'),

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
                with _begin() as conn:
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
                with _begin() as conn:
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



def _column_guards(app):
    """Column/index guards, in dependency order. Used by both the boot path
    and migration 0025."""
    _ensure_file_hash_columns(app)
    _ensure_plan_columns(app)
    _ensure_consent_columns(app)
    _ensure_student_user_id_and_session_token(app)
    _ensure_student_access_token(app)
    _ensure_institute_and_missing_columns(app)
    _ensure_profile_onboarding_columns(app)
    _ensure_homework_extension_columns(app)
    _ensure_referral_schema(app)
    _ensure_fee_ledger_reconciliation_columns(app)


def run_guards_in_migration(app, conn):
    """Entry point for migration 0025: same changes, on the migration's
    connection. Missing tables are not created here (migrations own tables;
    the drift-gate test checks that)."""
    with using_connection(conn):
        _column_guards(app)


def _guards_already_migrated(app) -> bool:
    """True when the database is at or past GUARDS_MIGRATION, so the
    migrations already made every change the guards would make."""
    try:
        from sqlalchemy import inspect, text
        from alembic.script import ScriptDirectory

        if "alembic_version" not in inspect(db.engine).get_table_names():
            return False
        with db.engine.connect() as conn:
            versions = [r[0] for r in conn.execute(text("SELECT version_num FROM alembic_version"))]
        if not versions:
            return False
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        script = ScriptDirectory(os.path.join(root, "migrations"))
        for version in versions:
            for rev in script.walk_revisions(base="base", head=version):
                if rev.revision == GUARDS_MIGRATION:
                    return True
        return False
    except Exception as e:  # noqa: BLE001 — when unsure, run the guards
        app.logger.warning("[schema-guard] Could not read migration state (%s); running guards.", e)
        return False


def run_schema_guards(app):
    """Boot-time safety net for databases whose migrations have not run.

    Skipped when FLASK_SKIP_SCHEMA_GUARD=true, and skipped after one quick
    check once the database has migration 0025, which made these changes
    permanent. Before, ~11 schema inspections ran on every start.
    """
    if os.environ.get('FLASK_SKIP_SCHEMA_GUARD') == 'true':
        return
    with app.app_context():
        if _guards_already_migrated(app):
            return
        _ensure_model_tables(app)
        _column_guards(app)


def _ensure_referral_schema(app):
    """Idempotent runtime guard: ensure `referral_credits_months`, `referral_discount_cycles_remaining`, and `paid_until` on `users`."""
    try:
        from sqlalchemy import inspect, text
        insp = inspect(_bind())
        existing_tables = set(insp.get_table_names())
        dialect = _bind().dialect.name

        if 'users' in existing_tables:
            cols = {c['name'] for c in insp.get_columns('users')}
            with _begin() as conn:
                if 'referral_credits_months' not in cols:
                    if dialect == 'postgresql':
                        conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS referral_credits_months INTEGER DEFAULT 0 NOT NULL"))
                    else:
                        conn.execute(text("ALTER TABLE users ADD COLUMN referral_credits_months INTEGER DEFAULT 0 NOT NULL"))
                    app.logger.warning("[schema-guard] Added missing column users.referral_credits_months.")
                if 'referral_discount_cycles_remaining' not in cols:
                    if dialect == 'postgresql':
                        conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS referral_discount_cycles_remaining INTEGER DEFAULT 0 NOT NULL"))
                    else:
                        conn.execute(text("ALTER TABLE users ADD COLUMN referral_discount_cycles_remaining INTEGER DEFAULT 0 NOT NULL"))
                    app.logger.warning("[schema-guard] Added missing column users.referral_discount_cycles_remaining.")
                if 'paid_until' not in cols:
                    if dialect == 'postgresql':
                        conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS paid_until TIMESTAMP"))
                    else:
                        conn.execute(text("ALTER TABLE users ADD COLUMN paid_until TIMESTAMP"))
                    app.logger.warning("[schema-guard] Added missing column users.paid_until.")

            # Idempotent backfill: ensure all existing teachers have a referral code.
            # Uses the ORM session (another connection), so not inside a migration.
            try:
                if getattr(_local, "conn", None) is not None:
                    raise RuntimeError("inside a migration")
                from blueprints.auth import _generate_unique_referral_code
                from app.models.user import User
                teachers_without_code = User.query.filter(
                    User.role == 'teacher',
                    (User.referral_code.is_(None)) | (User.referral_code == '')
                ).all()
                if teachers_without_code:
                    for t in teachers_without_code:
                        t.referral_code = _generate_unique_referral_code()
                    db.session.commit()
                    app.logger.warning("[schema-guard] Backfilled %d teachers with unique referral codes.", len(teachers_without_code))
            except Exception as bf_err:
                app.logger.debug("[schema-guard] Teacher referral backfill check skipped: %s", bf_err)

        if 'teacher_referrals' in existing_tables:
            ref_cols = {c['name'] for c in insp.get_columns('teacher_referrals')}
            with _begin() as conn:
                if 'last_order_id' not in ref_cols:
                    if dialect == 'postgresql':
                        conn.execute(text("ALTER TABLE teacher_referrals ADD COLUMN IF NOT EXISTS last_order_id VARCHAR(100)"))
                    else:
                        conn.execute(text("ALTER TABLE teacher_referrals ADD COLUMN last_order_id VARCHAR(100)"))
                    app.logger.warning("[schema-guard] Added missing column teacher_referrals.last_order_id.")
    except Exception as e:
        app.logger.error("[schema-guard] Skipped referral schema check: %s", e)


def _ensure_homework_extension_columns(app):
    """Idempotent runtime guard: ensure `original_due_date` and `is_extended` on `homeworks`."""
    try:
        from sqlalchemy import inspect, text
        insp = inspect(_bind())
        existing_tables = set(insp.get_table_names())
        dialect = _bind().dialect.name

        if 'homeworks' in existing_tables:
            cols = {c['name'] for c in insp.get_columns('homeworks')}
            with _begin() as conn:
                if 'original_due_date' not in cols:
                    if dialect == 'postgresql':
                        conn.execute(text("ALTER TABLE homeworks ADD COLUMN IF NOT EXISTS original_due_date DATE"))
                    else:
                        conn.execute(text("ALTER TABLE homeworks ADD COLUMN original_due_date DATE"))
                    app.logger.warning("[schema-guard] Added missing column homeworks.original_due_date.")
                if 'is_extended' not in cols:
                    if dialect == 'postgresql':
                        conn.execute(text("ALTER TABLE homeworks ADD COLUMN IF NOT EXISTS is_extended BOOLEAN DEFAULT FALSE"))
                    else:
                        conn.execute(text("ALTER TABLE homeworks ADD COLUMN is_extended BOOLEAN DEFAULT 0"))
                    app.logger.warning("[schema-guard] Added missing column homeworks.is_extended.")
    except Exception as e:
        app.logger.error("[schema-guard] Skipped homework extension columns check: %s", e)


def _ensure_student_user_id_and_session_token(app):
    """Idempotent runtime guard: ensure `student_user_id` on `student_profiles` and `session_token` on `users`."""
    try:
        from sqlalchemy import inspect, text
        insp = inspect(_bind())
        existing_tables = set(insp.get_table_names())
        dialect = _bind().dialect.name

        if 'student_profiles' in existing_tables:
            cols = {c['name'] for c in insp.get_columns('student_profiles')}
            if 'student_user_id' not in cols:
                try:
                    with _begin() as conn:
                        if dialect == 'postgresql':
                            conn.execute(text("ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS student_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL"))
                        else:
                            conn.execute(text("ALTER TABLE student_profiles ADD COLUMN student_user_id INTEGER"))
                    app.logger.warning("[schema-guard] Added missing column student_profiles.student_user_id.")
                except Exception as ddl_err:
                    app.logger.error("[schema-guard] Failed to add student_profiles.student_user_id: %s", ddl_err)

        if 'users' in existing_tables:
            cols = {c['name'] for c in insp.get_columns('users')}
            if 'session_token' not in cols:
                try:
                    with _begin() as conn:
                        if dialect == 'postgresql':
                            conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS session_token VARCHAR(64)"))
                        else:
                            conn.execute(text("ALTER TABLE users ADD COLUMN session_token VARCHAR(64)"))
                    app.logger.warning("[schema-guard] Added missing column users.session_token.")
                except Exception as ddl_err:
                    app.logger.error("[schema-guard] Failed to add users.session_token: %s", ddl_err)
    except Exception as e:
        app.logger.error("[schema-guard] Skipped student_user_id / session_token guard: %s", e)


def _ensure_fee_ledger_reconciliation_columns(app):
    """Idempotent runtime guard: ensure `student_profile_id`, `paid_at`, `payment_method`, `transaction_ref` on `fee_ledger`."""
    try:
        from sqlalchemy import inspect, text
        insp = inspect(_bind())
        existing_tables = set(insp.get_table_names())
        dialect = _bind().dialect.name

        if 'fee_ledger' in existing_tables:
            cols = {c['name'] for c in insp.get_columns('fee_ledger')}
            with _begin() as conn:
                if 'student_profile_id' not in cols:
                    if dialect == 'postgresql':
                        conn.execute(text("ALTER TABLE fee_ledger ADD COLUMN IF NOT EXISTS student_profile_id INTEGER REFERENCES student_profiles(id) ON DELETE CASCADE"))
                    else:
                        conn.execute(text("ALTER TABLE fee_ledger ADD COLUMN student_profile_id INTEGER REFERENCES student_profiles(id) ON DELETE CASCADE"))
                    app.logger.warning("[schema-guard] Added missing column fee_ledger.student_profile_id.")
                if 'paid_at' not in cols:
                    if dialect == 'postgresql':
                        conn.execute(text("ALTER TABLE fee_ledger ADD COLUMN IF NOT EXISTS paid_at TIMESTAMP"))
                    else:
                        conn.execute(text("ALTER TABLE fee_ledger ADD COLUMN paid_at TIMESTAMP"))
                    app.logger.warning("[schema-guard] Added missing column fee_ledger.paid_at.")
                if 'payment_method' not in cols:
                    if dialect == 'postgresql':
                        conn.execute(text("ALTER TABLE fee_ledger ADD COLUMN IF NOT EXISTS payment_method VARCHAR(30)"))
                    else:
                        conn.execute(text("ALTER TABLE fee_ledger ADD COLUMN payment_method VARCHAR(30)"))
                    app.logger.warning("[schema-guard] Added missing column fee_ledger.payment_method.")
                if 'transaction_ref' not in cols:
                    if dialect == 'postgresql':
                        conn.execute(text("ALTER TABLE fee_ledger ADD COLUMN IF NOT EXISTS transaction_ref VARCHAR(100)"))
                    else:
                        conn.execute(text("ALTER TABLE fee_ledger ADD COLUMN transaction_ref VARCHAR(100)"))
                    app.logger.warning("[schema-guard] Added missing column fee_ledger.transaction_ref.")
    except Exception as e:
        app.logger.error("[schema-guard] Skipped fee_ledger reconciliation columns check: %s", e)
