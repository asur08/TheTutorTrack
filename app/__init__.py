import os
import sys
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
    AIGeneratedSet, GeneratedQuestion, TeacherReferral  # noqa: F401
)
from app.helpers import (  # noqa: E402
    is_safe_url, send_smart_email, send_report_email, send_reset_email, send_email_async,  # noqa: F401
    calculate_teacher_bill, _generate_family_code, _generate_student_code,  # noqa: F401
    generate_upi_link, generate_qr_url, get_ai_service_config,  # noqa: F401
    format_ist_date  # noqa: F401
)
from app.utils import parse_ist, to_utc, to_ist  # noqa: E402, F401
from app.context_processors import check_teacher_onboarding, register_context_processors  # noqa: E402, F401

from google.genai import types as genai_types  # noqa: E402, F401
from itsdangerous import URLSafeTimedSerializer  # noqa: E402

# --- SQLite resilience (production runs on SQLite) ---------------------------
# Default SQLite journal mode (DELETE) serializes ALL access: a single writer
# blocks every reader and vice-versa, and the 5s default busy timeout turns lock
# contention into hard failures under concurrent gunicorn workers. WAL lets reads
# run concurrently with one writer; busy_timeout waits politely for a lock instead
# of erroring; synchronous=NORMAL is the safe, fast pairing with WAL.
# Registered at module scope (once per process) so repeated create_app() calls in
# tests don't stack duplicate listeners. No-op for Postgres connections.
import sqlite3 as _sqlite3  # noqa: E402
from sqlalchemy import event as _sa_event  # noqa: E402
from sqlalchemy.engine import Engine as _SAEngine  # noqa: E402


@_sa_event.listens_for(_SAEngine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):  # noqa: ANN001
    if isinstance(dbapi_connection, _sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA synchronous=NORMAL")
        finally:
            cursor.close()


# --- Sentry — Server-side error monitoring ---
# Initialized before the app is created so it captures ALL errors,
# including startup failures. Silently disabled if SENTRY_DSN is not set.
_sentry_dsn = os.environ.get('SENTRY_DSN')
_app_env = os.environ.get('APP_ENV', 'development')
_is_testing = (
    _app_env == 'testing'
    or 'pytest' in sys.modules
    or bool(os.environ.get('PYTEST_CURRENT_TEST'))
)

def _sentry_before_send(event, hint):
    """Filter out benign operational client errors and CLI warnings from polluting Sentry."""
    logger_name = event.get('logger', '')
    if logger_name == 'flask_migrate':
        return None

    # Check log message
    logentry = event.get('logentry', {})
    msg_text = str(logentry.get('message', '') or event.get('message', '')).lower()
    if 'target database is not up to date' in msg_text:
        return None
    if 'failed to backfill student access tokens' in msg_text or 'schema-guard' in msg_text:
        return None

    if 'exc_info' in hint:
        exc_type, exc_value, _ = hint['exc_info']
        if exc_type is not None:
            type_name = getattr(exc_type, '__name__', '')
            msg = str(exc_value).lower()
            # MismatchingStateError from OAuth back button/expired tab
            if type_name == 'MismatchingStateError' or 'mismatching_state' in msg:
                return None
            # Depleted Gemini API quota warnings
            if 'prepayment credits are depleted' in msg or '402' in msg or 'resource_exhausted' in msg:
                return None
            # Connection errors to external OAuth/identity providers
            if 'connection error to google openid endpoint' in msg:
                return None
    return event

if _sentry_dsn and not _is_testing:
    sentry_sdk.init(
        dsn=_sentry_dsn,
        environment=_app_env,
        before_send=_sentry_before_send,
        send_default_pii=False,         # never send PII to Sentry
        traces_sample_rate=1.0 if _app_env == 'production' else 0.1,
        profiles_sample_rate=1.0 if _app_env == 'production' else 0.1,
    )

# Global logger for blueprints
log = logging.getLogger('app')

# Token serializer for password resets
ts = URLSafeTimedSerializer(os.environ.get('FLASK_SECRET_KEY', 'dev-only-local-secret-key'))  # re-initialized in create_app with app.secret_key

# --- S12 compat re-exports: gemini guard-rails now live in app/gemini.py ---
from app.gemini import (  # noqa: E402, F401
    GEMINI_PROMPT_MAX_CHARS,
    GeminiPromptTooLarge,
    _gemini_prompt_len,
    gemini_generate,
    init_gemini_client,
)
from app.schema_guards import run_schema_guards  # noqa: E402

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

def create_app(test_config=None):
    root_path = os.path.dirname(os.path.abspath(__file__))
    app = Flask(__name__,
                static_folder=os.path.join(root_path, '..', 'static'),
                template_folder=os.path.join(root_path, '..', 'templates'))

    # --- Configuration ---
    # I2: declarative defaults come from Config; only env-divergent logic
    # (secret/DB checks with side effects) stays inline below.
    from app.config import Config
    app.config.from_object(Config)
    Config.validate()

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
    else:
        # Force absolute path to the root database to avoid instance/ confusion
        root_db = os.path.abspath(os.path.join(app.root_path, '..', 'tutortrack.db'))
        app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{root_db}'

    # SEC-H1: do NOT trust X-Forwarded-Host. nginx does not set or strip it, so a
    # visitor could choose the host used in password-reset and portal links.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=0)

    # S18 DEBUG: Print DB URI to console
    db_path = app.config['SQLALCHEMY_DATABASE_URI']
    if db_path.startswith('sqlite:///'):
        rel_path = db_path.replace('sqlite:///', '')
        abs_path = os.path.abspath(rel_path)
        file_size = os.path.getsize(abs_path) if os.path.exists(abs_path) else -1
        print(f" * Using Database: {db_path} (Absolute: {abs_path}, Size: {file_size} bytes)")
    else:
        print(f" * Using Database: {db_path}")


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

    # Mail, OAuth, Gemini, Supabase keys: now declared once in app/config.py
    app.config['ALLOWED_UPLOAD_EXTENSIONS'] = {'.pdf', '.doc', '.docx', '.ppt', '.pptx',
                                               '.xls', '.xlsx', '.png', '.jpg', '.jpeg',
                                               '.gif', '.webp', '.txt', '.csv', '.zip'}
    app.config['SUPABASE_HOMEWORK_BUCKET'] = os.environ.get('SUPABASE_HOMEWORK_BUCKET', 'homework-materials')
    app.config['RATELIMIT_STORAGE_URI'] = (
        os.environ.get('RATELIMIT_STORAGE_URI')
        or os.environ.get('REDIS_URL')
        or 'memory://'
    )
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

    # --- Runtime schema safety guard (see app/schema_guards.py + drift report) ---
    run_schema_guards(app)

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
                # I4: no 'unsafe-inline' — inline scripts carry the talisman
                # nonce (csp_nonce() in 50+ templates); modern browsers were
                # already ignoring unsafe-inline when a nonce is present.
                "'self'",
                "https://cdn.tailwindcss.com",
                # SEC-M6: only the one unpkg file we use, not all of unpkg
                # (anyone can publish there, which defeats the policy).
                "https://unpkg.com/lucide@0.321.0/",
                "https://accounts.google.com",
                "https://cdn.jsdelivr.net",
                "https://us-assets.i.posthog.com",
                "https://browser.sentry-cdn.com",
                "https://checkout.razorpay.com",
                "https://challenges.cloudflare.com",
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
                "https://us-assets.i.posthog.com",
                "https://unpkg.com",
                "https://api.razorpay.com",
                "https://lumberjack.razorpay.com",
            ],
            'frame-src': [
                "'self'",
                "https://accounts.google.com",
                "https://api.razorpay.com",
                "https://checkout.razorpay.com",
                "https://challenges.cloudflare.com",
            ],
            'object-src': "'none'",
            'base-uri': "'self'",
        }
        _is_production = (
            os.environ.get('FLASK_ENV') == 'production'
            or bool(os.environ.get('RENDER'))
            or bool(os.environ.get('IS_PRODUCTION'))
            or bool(os.environ.get('HETZNER'))
        )
        _nonce_in = ['script-src']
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

    init_gemini_client(app)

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
        user = db.session.get(User, int(user_id))
        # SEC-M3: a session is only valid while it carries the account's current
        # session_token. Changing or resetting the password rotates the token,
        # which signs out every other device.
        if user is not None and user.session_token:
            if session.get('_sess_tok') != user.session_token:
                return None
        return user

    from flask_login import user_logged_in

    @user_logged_in.connect_via(app)
    def _bind_session_token(sender, user, **extra):
        import secrets as _secrets
        if not user.session_token:
            user.session_token = _secrets.token_hex(16)
            try:
                db.session.commit()
            except Exception:
                db.session.rollback()
        session['_sess_tok'] = user.session_token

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

    # SEC-L8: the test-login pages never load on a production server, whatever
    # APP_ENV says.
    if (app.config.get('TESTING') or os.environ.get('APP_ENV') == 'development') and not (
        _is_prod and not app.config.get('TESTING')
    ):
        from blueprints.testing import bp as testing_bp
        app.register_blueprint(testing_bp)

    from blueprints.whatsapp_api import bp as whatsapp_api_bp
    app.register_blueprint(whatsapp_api_bp)
    csrf.exempt(whatsapp_api_bp)  # Gupshup webhook POSTs have no CSRF token
    from blueprints.uploads import bp as uploads_bp
    app.register_blueprint(uploads_bp)

    from blueprints.seo import bp as seo_bp
    app.register_blueprint(seo_bp)

    # --- Globals & Context Processors ---
    @app.context_processor
    def inject_globals():
        import datetime
        return {
            'now': datetime.datetime.now(),
            'asset_version': app.config.get('ASSET_VERSION', '2.2.0'),
            'cf_turnstile_site_key': app.config.get('CF_TURNSTILE_SITE_KEY', ''),
        }

    # SEC-H1: refuse requests for host names that aren't ours (nginx has a
    # catch-all server_name). Allowed: the BASE_APP_URL host, its subdomains
    # (www, previews), anything in ALLOWED_HOSTS, and localhost for health checks.
    _allowed_hosts = {h.strip().lower() for h in os.environ.get('ALLOWED_HOSTS', '').split(',') if h.strip()}
    _base_url = (os.environ.get('BASE_APP_URL') or '').strip()
    _base_domain = ''
    if _base_url:
        from urllib.parse import urlparse as _urlparse
        _base_domain = (_urlparse(_base_url).hostname or '').lower()
        if _base_domain.startswith('www.'):
            _base_domain = _base_domain[4:]

    @app.before_request
    def enforce_allowed_host():
        if not (_allowed_hosts or _base_domain) or app.config.get('TESTING'):
            return None
        host = (request.host or '').split(':')[0].lower()
        if host in ('localhost', '127.0.0.1') or host in _allowed_hosts:
            return None
        if _base_domain and (host == _base_domain or host.endswith('.' + _base_domain)):
            return None
        return ('Unknown host', 400)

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
                'dashboard',
                'index',
                'auth.onboarding',
                'auth.student_onboarding',
                'auth.parent_consent_verify',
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
    def add_cache_headers(response):
        # Static assets: long-lived cache
        if request.path.startswith('/static/'):
            if 'Cache-Control' not in response.headers:
                response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
            return response

        # HTML responses: protect private routes, allow public marketing pages to cache
        if response.content_type and response.content_type.startswith('text/html'):
            is_private = (
                current_user.is_authenticated
                or any(request.path.startswith(p) for p in (
                    '/dashboard', '/teacher', '/student', '/parent', '/institute',
                    '/batch', '/class', '/session', '/ledger', '/settings', '/api',
                    '/payment', '/upgrade'
                ))
            )
            if is_private:
                response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
            elif 'Cache-Control' not in response.headers:
                response.headers['Cache-Control'] = 'public, max-age=3600, stale-while-revalidate=86400'
        return response


    # --- Global Routes (Optional, or moved to a core blueprint) ---
    @app.route('/')
    def index():
        from flask import render_template, redirect, url_for
        from app.plan_limits import get_public_individual_plans

        plans = get_public_individual_plans()

        if current_user.is_authenticated:
            app.logger.debug(
                "[auth] index redirecting authenticated user %s to dashboard",
                current_user.username,
            )
            try:
                return redirect(url_for('dashboard'))
            except Exception:
                return render_template('landing.html', plans=plans)
        return render_template('landing.html', plans=plans)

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
            elif role == 'institute':
                return redirect(url_for('institute.dashboard'))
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

    @app.route('/favicon.ico')
    def favicon():
        from flask import send_from_directory
        return send_from_directory(
            app.static_folder,
            'favicon.ico',
            mimetype='image/x-icon'
        )

    @app.route('/healthz')
    def healthz():
        """Health check endpoint for Render/Kubernetes."""
        try:
            from sqlalchemy import text
            db.session.execute(text('SELECT 1'))
            return {"status": "healthy", "service": "tutortrack-ai"}, 200
        except Exception as e:
            app.logger.error(f"Health check failed: {e}")
            # SEC-L4: don't show database error text to the public.
            return {"status": "unhealthy"}, 500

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

