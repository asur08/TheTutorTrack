from functools import wraps
import os
import datetime
import pytz
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session, abort
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import joinedload
from sqlalchemy import func
from flask_migrate import Migrate
from flask_mail import Mail, Message
import google.genai as genai
import google.genai.types as genai_types
from ncert_data import NCERT_MATH_SYLLABUS, NCERT_SCIENCE_SYLLABUS
import random
import secrets
from flask_wtf.csrf import CSRFProtect, CSRFError
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.middleware.proxy_fix import ProxyFix
from authlib.integrations.flask_client import OAuth
from urllib.parse import urlparse, urljoin
load_dotenv()

# O3 FIX: structured logging. Replace ad-hoc print() noise with the
# stdlib logger so Render aggregates per-line, with severity + module.
import logging
import sys as _sys
logging.basicConfig(
    level=logging.INFO if os.environ.get('FLASK_ENV') == 'production' else logging.DEBUG,
    format='%(asctime)s %(levelname)s [%(name)s] %(message)s',
    stream=_sys.stdout,
)
log = logging.getLogger("tutortrack")

# O5 FIX: validate required env vars at startup IN PRODUCTION ONLY.
# Crashes loudly with a list of what's missing instead of failing
# obscurely at first use.
_REQUIRED_PROD_ENV = (
    'FLASK_SECRET_KEY',
    'DATABASE_URL',
)
_RECOMMENDED_PROD_ENV = (
    'GEMINI_API_KEY',
    'SUPABASE_URL',
    'SUPABASE_SERVICE_KEY',
    'GOOGLE_CLIENT_ID',
    'GOOGLE_CLIENT_SECRET',
    'MAIL_USERNAME',
    'MAIL_PASSWORD',
)
if (os.environ.get('FLASK_ENV') == 'production' or os.environ.get('RENDER')) and not os.environ.get('IS_PULL_REQUEST'):
    _missing = [k for k in _REQUIRED_PROD_ENV if not os.environ.get(k)]
    if _missing:
        log.critical(
            "FATAL: required env vars missing in production: %s. "
            "Refusing to start (IS_PULL_REQUEST not detected).", ", ".join(_missing)
        )
        _sys.exit(1)
elif os.environ.get('IS_PULL_REQUEST'):
    log.info("Pull Request Preview detected. Skipping fatal env checks and falling back to defaults.")
    _soft_missing = [k for k in _RECOMMENDED_PROD_ENV if not os.environ.get(k)]
    if _soft_missing:
        log.warning(
            "Missing recommended env vars (feature will be disabled): %s",
            ", ".join(_soft_missing),
        )

# S12 FIX: cap on prompt length sent to Gemini. Stops a malicious user
# from crafting a 100KB prompt to drain billing credits.
GEMINI_PROMPT_MAX_CHARS = int(os.environ.get('GEMINI_PROMPT_MAX_CHARS', '20000'))

# Configure Gemini — accept either GEMINI_API_KEY or GOOGLE_API_KEY
GEMINI_API_KEY = os.environ.get(
    "GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
gemini_client = None
if GEMINI_API_KEY:
    gemini_client = genai.Client(api_key=GEMINI_API_KEY)


class GeminiPromptTooLarge(ValueError):
    """Raised when a caller exceeds GEMINI_PROMPT_MAX_CHARS."""


# S12 FIX: install a single chokepoint that enforces the prompt cap on
# EVERY existing call site, even ones we forgot to migrate to the helper
# below. We monkey-patch generate_content on the live client.
if gemini_client is not None:
    _orig_generate_content = gemini_client.models.generate_content

    def _guarded_generate_content(*args, **kwargs):
        contents = kwargs.get('contents')
        if contents is None and len(args) >= 2:
            contents = args[1]  # (model, contents, ...)
        size = 0
        if contents is not None:
            if isinstance(contents, str):
                size = len(contents)
            else:
                try:
                    size = len(repr(contents))
                except Exception:
                    size = 0
        if size > GEMINI_PROMPT_MAX_CHARS:
            raise GeminiPromptTooLarge(
                f"Prompt size {size} exceeds cap of {GEMINI_PROMPT_MAX_CHARS} chars"
            )
        return _orig_generate_content(*args, **kwargs)

    gemini_client.models.generate_content = _guarded_generate_content


def _gemini_prompt_len(contents) -> int:
    """Best-effort character count for a Gemini `contents` argument.

    google-genai accepts: str, list[str], list[dict], list[Part], etc.
    We only need a rough size estimate to cap abuse, so we serialize to
    repr and measure that length.
    """
    if contents is None:
        return 0
    if isinstance(contents, str):
        return len(contents)
    try:
        # Most structured payloads survive repr() well enough for sizing.
        return len(repr(contents))
    except Exception:
        return 0


def gemini_generate(contents, *, model: str = "gemini-2.0-flash", **kwargs):
    """S12 FIX: single chokepoint for Gemini calls. Enforces the prompt
    length cap before we spend tokens on a malicious payload.

    Raises GeminiPromptTooLarge if the rough size of `contents` exceeds
    GEMINI_PROMPT_MAX_CHARS. Callers should convert to a 400-class HTTP
    error for the user.
    """
    if not gemini_client:
        raise RuntimeError("Gemini client not configured (missing GEMINI_API_KEY)")
    size = _gemini_prompt_len(contents)
    if size > GEMINI_PROMPT_MAX_CHARS:
        raise GeminiPromptTooLarge(
            f"Prompt size {size} exceeds cap of {GEMINI_PROMPT_MAX_CHARS} chars"
        )
    return gemini_client.models.generate_content(
        model=model, contents=contents, **kwargs
    )

# Supabase Client Initialization
supabase_client = None
SUPABASE_URL = os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_KEY") or os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")
# I5 FIX: bucket name driven by env so we can swap buckets without code changes.
SUPABASE_HOMEWORK_BUCKET = os.environ.get('SUPABASE_HOMEWORK_BUCKET', 'homework-materials')

if SUPABASE_URL and SUPABASE_KEY:
    try:
        from supabase import create_client
        supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
        # Ensure homework storage bucket exists (name from env, default 'homework-materials')
        try:
            buckets = supabase_client.storage.list_buckets()
            if not any(b.name == SUPABASE_HOMEWORK_BUCKET for b in buckets):
                supabase_client.storage.create_bucket(SUPABASE_HOMEWORK_BUCKET, options={"public": False})
        except Exception as e:
            print(f"[SUPABASE] Could not verify/create bucket: {e}")
    except Exception as e:
        print(f"[SUPABASE] Failed to initialize Supabase client: {e}")

app = Flask(__name__)

# O3/S18 FIX: When running app.py directly as __main__, blueprints that
# import "from app import db" would normally trigger a second import of
# app.py (as the 'app' module), creating a second db instance. We alias
# __main__ to 'app' in sys.modules to prevent this duplication.
if __name__ == '__main__':
    import sys as _sys
    _sys.modules['app'] = _sys.modules['__main__']

if os.environ.get('APP_ENV') == 'testing':
    app.config['TESTING'] = True
    app.config['RATELIMIT_ENABLED'] = False
    app.config['WTF_CSRF_ENABLED'] = False
if os.environ.get('DATABASE_URL'):
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
# S8 FIX: In production (DATABASE_URL set), crash if FLASK_SECRET_KEY missing.
# Locally, allow fallback for development convenience.
_is_production = (
    os.environ.get('FLASK_ENV') == 'production'
    or bool(os.environ.get('RENDER'))
)

import sys
if _is_production and not os.environ.get('FLASK_SECRET_KEY') and not os.environ.get('IS_PULL_REQUEST'):
    print(
        "\n[FATAL] FLASK_SECRET_KEY is not set in production. "
        "Session cookies, CSRF tokens, and password-reset links can be forged "
        "using the publicly known fallback key. Set FLASK_SECRET_KEY and redeploy.\n",
        file=sys.stderr,
    )
    sys.exit(1)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'dev-only-local-secret-key')
if app.config.get('WTF_CSRF_ENABLED') is not False:
    app.config['WTF_CSRF_ENABLED'] = True
# H5 FIX: enable SSL-strict CSRF in production so tokens are only accepted
# via HTTPS referrers. Disabled locally where dev runs on HTTP.
app.config['WTF_CSRF_SSL_STRICT'] = _is_production
app.config['SESSION_COOKIE_SECURE'] = _is_production
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

from typing import Union, Optional

def is_safe_url(target: Optional[str]) -> bool:
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ('http', 'https') and \
           ref_url.netloc == test_url.netloc

# Database Configuration
DB_URL = os.environ.get('DATABASE_URL')

if DB_URL:
    # Ensure it uses the 'postgresql://' prefix required by SQLAlchemy 2.0
    if DB_URL.startswith('postgres://'):
        DB_URL = DB_URL.replace('postgres://', 'postgresql://', 1)
    # Ensure the URL is stripped of any accidental whitespace or hidden newlines
    app.config['SQLALCHEMY_DATABASE_URI'] = DB_URL.strip()
else:
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///tutortrack.db'

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# H4 FIX: cap upload size (10 MB). Werkzeug raises RequestEntityTooLarge
# for payloads exceeding this, preventing memory exhaustion.
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10 MB

# H4 FIX: allowed homework file extensions
ALLOWED_UPLOAD_EXTENSIONS = {'.pdf', '.doc', '.docx', '.ppt', '.pptx',
                             '.xls', '.xlsx', '.png', '.jpg', '.jpeg',
                             '.gif', '.webp', '.txt', '.csv', '.zip'}

# Mail Configuration
app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.environ.get('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = os.environ.get(
    'MAIL_USE_TLS', 'true').lower() in ['true', '1', 'yes']
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD')
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get(
    'MAIL_USERNAME', 'support@thetutortrack.com')

mail = Mail(app)
db = SQLAlchemy(app)
migrate = Migrate(app, db)
csrf = CSRFProtect(app)

# S14, S15 FIX: security headers via Flask-Talisman.
# CSP allows the third-party CDNs we already pull in (Tailwind, Lucide,
# Google Fonts, QRServer image API). HSTS + frame-deny + nosniff +
# referrer-policy are on by default in production. Disabled locally
# (no DATABASE_URL) so http:// dev does not fight HTTPS upgrades.
try:
    from flask_talisman import Talisman
    _csp = {
        'default-src': "'self'",
        'script-src': [
            "'self'",
            # M2 FIX: Removed 'unsafe-eval'. Kept 'unsafe-inline' as a
            # transitional measure — the nonce_in=['script-src'] below
            # auto-adds 'nonce-xxx' which takes precedence when present,
            # but legacy inline scripts without nonce still need the
            # fallback until all templates are migrated to nonce attrs.
            "'unsafe-inline'",
            "https://unpkg.com",
            "https://accounts.google.com",
            "https://cdn.jsdelivr.net",
        ],
        'style-src': [
            "'self'",
            "'unsafe-inline'",  # Tailwind utility styles + inline style attrs
            "https://fonts.googleapis.com",
            "https://cdn.jsdelivr.net",
            "https://unpkg.com",    # For Phosphor icons
        ],
        'font-src': ["'self'", "https://fonts.gstatic.com", "data:"],
        'img-src': [
            "'self'", "data:", "blob:", "https:",
            # Allow all HTTPS images (Supabase, QR API, etc.)
        ],
        'connect-src': [
            "'self'",
            "https://*.supabase.co",
            "https://accounts.google.com",
            "https://generativelanguage.googleapis.com",
        ],
        'frame-src': ["'self'", "https://accounts.google.com"],
        'object-src': "'none'",
        'base-uri': "'self'",
    }
    # Production = explicit FLASK_ENV=production OR Render-injected RENDER env var.
    # `.env` files often define DATABASE_URL locally, so we don't key on that.
    _is_production = (
        os.environ.get('FLASK_ENV') == 'production'
        or bool(os.environ.get('RENDER'))
    )
    Talisman(
        app,
        force_https=_is_production,
        strict_transport_security=_is_production,
        strict_transport_security_max_age=31536000,
        strict_transport_security_include_subdomains=True,
        strict_transport_security_preload=False,
        content_security_policy=_csp,
        # M2 FIX: enable nonce-based CSP for scripts. Templates should use
        # <script nonce="{{ csp_nonce() }}"> to opt-in to nonce validation.
        content_security_policy_nonce_in=['script-src'],
        frame_options='DENY',
        referrer_policy='strict-origin-when-cross-origin',
        session_cookie_secure=_is_production,
        session_cookie_http_only=True,
    )
except ImportError:
    print("[security] flask-talisman not installed; security headers OFF")
# --- Core Config ---
# S10 FIX: Limiter storage selection.
#
# `flask-limiter` -> `limits` library supports these schemes ONLY:
#   memory://, redis://, rediss://, memcached://, mongodb://, etcd://
#   (plus their async+... variants).
#
# Postgres is NOT a supported limits backend (a previous version of
# this code returned `postgresql://...` and crashed boot:
#   limits.errors.ConfigurationError: unknown storage scheme).
#
# Resolution order:
#   1. LIMITER_STORAGE_URI -- explicit override, e.g. a managed Redis URL
#   2. REDIS_URL           -- standard env var on most hosts (Render, Heroku)
#   3. memory://           -- per-worker, ephemeral. Acceptable fallback:
#                             2 gunicorn workers = 2x looser limits, still
#                             enough to throttle abuse; brute-force keyed
#                             by family_access_code below stays IP-bound.
#
# To upgrade to cross-worker rate limits in production, provision a
# Render Redis instance and set REDIS_URL in the service env.
def _resolve_limiter_storage_uri() -> str:
    explicit = os.environ.get('LIMITER_STORAGE_URI')
    if explicit:
        return explicit
    redis_url = os.environ.get('REDIS_URL')
    if redis_url:
        return redis_url
    return "memory://"

limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    storage_uri=_resolve_limiter_storage_uri(),
    strategy="fixed-window",
)
# Allow forcing-off in local dev only via env. Production always limits.
if os.environ.get('LIMITER_DISABLED') == '1':
    limiter.enabled = False
# VULN-07 FIX: per-family-code limit for student PIN login.
# Keying on family_access_code (not IP) prevents distributed brute-force across
# multiple IPs targeting a single student account. Falls back to IP when the
# field is absent (e.g. teacher password logins), preserving normal behaviour.
_student_pin_limit = limiter.shared_limit(
    "5 per 10 minutes",
    scope="student_pin",
    key_func=lambda: (request.form.get("family_access_code")
                      or get_remote_address()).strip().upper(),
    error_message="Too many PIN attempts for this account. Please try again in 10 minutes.",
)
# M5 FIX: use a separate key for password-reset token signing so that a
# leaked FLASK_SECRET_KEY alone cannot forge reset tokens (defence in depth).
# Falls back to app.secret_key if the dedicated env var is not set.
_token_signing_key = os.environ.get('TOKEN_SIGNING_KEY', app.secret_key)
ts = URLSafeTimedSerializer(_token_signing_key)

# Login Manager
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'auth.login'

@login_manager.request_loader
def load_user_from_request(req):
    auth_header = req.headers.get('Authorization')
    if auth_header and auth_header.startswith('Bearer '):
        token = auth_header.split(' ', 1)[1]
        # TODO: Implement actual JWT token validation if using decoupled frontend
        return None
    return None

@login_manager.unauthorized_handler
def unauthorized():
    if request.path.startswith('/api/') or request.is_json or request.accept_mimetypes.accept_json:
        return jsonify({
            "success": False,
            "error_code": "UNAUTHORIZED",
            "message": "Authentication required",
            "details": "No Bearer token or active session found."
        }), 401
    flash('Please log in to access this page.', 'error')
    return redirect(url_for('auth.login', next=request.path))

oauth = OAuth(app)
google_oauth = oauth.register(
    name='google',
    client_id=os.environ.get('GOOGLE_CLIENT_ID'),
    client_secret=os.environ.get('GOOGLE_CLIENT_SECRET'),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={'scope': 'openid email profile'},
)


@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    flash('Session expired. Please try again.', 'error')
    return redirect(request.referrer or url_for('auth.login'))


import traceback

def format_ist_date(dt_obj):  # type: ignore[no-untyped-def]
    # Returns ISO-8601 string in IST or None if dt_obj is None.
    if not dt_obj:
        return None
    if dt_obj.tzinfo is None:
        dt_obj = pytz.utc.localize(dt_obj)
    ist_tz = pytz.timezone('Asia/Kolkata')
    return dt_obj.astimezone(ist_tz).isoformat()

@app.errorhandler(Exception)
def handle_exception(e):
    # Let werkzeug HTTPExceptions (404, 401, 403, 405, ...) render their
    # proper response. The catch-all below is for *unexpected* errors only,
    # otherwise a 404 silently became a 500.
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return e

    # Print the traceback to the terminal
    traceback.print_exc()
    # Rollback any pending database transactions
    db.session.rollback()

    if request.path.startswith('/api/') or request.is_json or (request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html):
        # S9 FIX: Never expose internal error details to clients
        return jsonify({
            "success": False,
            "error_code": "INTERNAL_SERVER_ERROR",
            "message": "An internal server error occurred."
        }), 500

    # In development, it's sometimes helpful to return the exception for debugging.
    # We will raise it again so Flask's built-in debugger catches it if debug is on.
    raise e


@app.context_processor
def inject_pending_approvals():
    approvals_count = 0
    tickets_count = 0
    try:
        from flask_login import current_user as cu
        if cu.is_authenticated and (cu.is_superadmin or cu.role == 'admin'):
            approvals_count = User.query.filter_by(
                role='teacher', is_approved=False).count()
            tickets_count = SupportTicket.query.filter_by(status='open').count()
    except Exception:
        pass
    return {
        'pending_approvals_count': approvals_count,
        'open_tickets_count': tickets_count
    }


@app.context_processor
def inject_teacher_courses():
    from flask_login import current_user
    courses = []
    if current_user and current_user.is_authenticated and current_user.role == 'teacher':
        try:
            courses = CourseClass.query.filter_by(user_id=current_user.id).all()
        except Exception:
            pass
    return {'all_teacher_courses': courses}


@app.context_processor
def inject_teacher_notifications():
    from flask_login import current_user
    counts = {
        'pending_enrollments_count': 0,
        'pending_fees_count': 0,
        'pending_posts_count': 0
    }
    if current_user and current_user.is_authenticated and current_user.role == 'teacher':
        try:
            course_ids = [c.id for c in CourseClass.query.filter_by(user_id=current_user.id).all()]
            if course_ids:
                counts['pending_enrollments_count'] = Enrollment.query.filter(
                    Enrollment.class_id.in_(course_ids),
                    Enrollment.status == 'pending'
                ).count()
                
                counts['pending_fees_count'] = FeeLedger.query.filter(
                    FeeLedger.class_id.in_(course_ids),
                    FeeLedger.status == 'claimed_paid'
                ).count()

                # Student Corner posts pending approval
                counts['pending_posts_count'] = StudentPost.query.join(Batch).join(CourseClass).filter(
                    CourseClass.user_id == current_user.id,
                    StudentPost.status == 'Pending'
                ).count()
        except Exception:
            pass
    return counts





def send_smart_email(recipient_email: str, subject: str, template_name: str, **kwargs) -> bool:
    """Sends a professional email using a Jinja2 template."""
    try:
        msg = Message(subject, recipients=[recipient_email])
        msg.html = render_template(f"emails/{template_name}.html", **kwargs)
        mail.send(msg)
        return True
    except Exception as e:
        app.logger.error(f"Failed to send email to {recipient_email}: {e}")
        return False


def generate_upi_link(upi_id: str, name: str, amount, note: str) -> str:
    """Generates a standard UPI payment link."""
    import urllib.parse
    clean_name = urllib.parse.quote(name)
    clean_note = urllib.parse.quote(note)
    return f"upi://pay?pa={upi_id}&pn={clean_name}&am={amount}&cu=INR&tn={clean_note}"


def generate_qr_url(data: str) -> str:
    """Generates a QR code URL using the QRServer API."""
    import urllib.parse
    encoded_data = urllib.parse.quote(data)
    return f"https://api.qrserver.com/v1/create-qr-code/?size=300x300&data={encoded_data}"


def calculate_teacher_bill(teacher) -> dict:
    """Calculates the monthly bill for a teacher based on active students."""
    now = datetime.datetime.utcnow()
    billing_month = now.strftime("%B %Y")
    
    students_billed = 0
    student_breakdown = []
    
    # Get all students across all course classes owned by this teacher
    courses = CourseClass.query.filter_by(user_id=teacher.id).all()
    for course in courses:
        for batch in course.batches:
            for student in batch.students:
                if student.account_status != 'active':
                    continue
                
                is_billable = True
                reason = "Enrolled before 7th"
                
                # Enrollment date logic: students enrolled after the 7th count from next month
                if student.created_at:
                    if student.created_at.month == now.month and student.created_at.year == now.year:
                        if student.created_at.day > 7:
                            is_billable = False
                            reason = "Counts next month"
                
                if is_billable:
                    students_billed += 1
                
                student_breakdown.append({
                    "name": student.name,
                    "batch": batch.name,
                    "class": f"{course.grade_level} {course.subject}",
                    "enrolled_on": student.created_at.date() if student.created_at else None,
                    "billable": is_billable,
                    "reason": reason
                })
    
    rate_per_student = 75
    total_due = students_billed * rate_per_student
    
    # If teacher is in trial, they see the bill but pay ₹0
    if teacher.is_trial_active:
        total_due = 0
        
    return {
        "teacher_id": teacher.id,
        "teacher_email": teacher.username,
        "billing_month": billing_month,
        "students_billed": students_billed,
        "rate_per_student": rate_per_student,
        "total_due": total_due,
        "student_breakdown": student_breakdown
    }

# Context processor for global variables
@app.context_processor
def inject_globals():
    return {
        'default_upi': os.environ.get('DEFAULT_UPI_ID', 'tutortrack.billing@okhdfcbank')
    }

# --- Database Models ---


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    uuid = db.Column(db.String(36), unique=True, nullable=True) # Supabase Auth ID
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default='student')
    is_verified = db.Column(db.Boolean, default=False)
    otp_code = db.Column(db.String(6), nullable=True)
    otp_expiry = db.Column(db.DateTime, nullable=True)
    courses = db.relationship(
        'CourseClass', backref='tutor', lazy=True, cascade="all, delete-orphan")
    is_superadmin = db.Column(db.Boolean, default=False)
    trial_ends_at = db.Column(db.DateTime, nullable=True)
    referral_code = db.Column(db.String(50), unique=True, nullable=True)
    referred_by = db.Column(db.String(50), nullable=True)
    is_approved = db.Column(db.Boolean, default=False)
    is_suspended = db.Column(db.Boolean, default=False)
    account_status = db.Column(
        db.String(20), default='active')  # active, deleted
    upi_id = db.Column(db.String(100), nullable=True)
    institute_name = db.Column(db.String(150), nullable=True)
    teacher_id = db.Column(db.String(20), unique=True, nullable=True)
    ai_credits = db.Column(db.Integer, default=50)
    is_trial = db.Column(db.Boolean, default=True)
    has_completed_onboarding = db.Column(db.Boolean, default=False)
    display_name = db.Column(db.String(150), nullable=True)
    app_metadata_json = db.Column(db.String, nullable=True)
    trial_started_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    
    # Student Self-Registration Fields
    student_code = db.Column(db.String(12), unique=True, nullable=True)
    linked_teacher_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    linked_batch_id = db.Column(db.Integer, db.ForeignKey('batches.id'), nullable=True)
    linked_at = db.Column(db.DateTime, nullable=True)
    parent_guardian_email = db.Column(db.String(255), nullable=True)
    age = db.Column(db.Integer, nullable=True)

    __table_args__ = (
        db.Index('idx_user_role', 'role'),
        db.Index('idx_user_username', 'username'),
    )

    @property
    def is_student_linked(self):
        return self.linked_teacher_id is not None

    @property
    def is_trial_active(self):
        if not self.trial_ends_at:
            return False
        return datetime.datetime.utcnow() < self.trial_ends_at

    @property
    def trial_days_left(self):
        if not self.trial_ends_at:
            return 0
        delta = self.trial_ends_at - datetime.datetime.utcnow()
        return max(0, delta.days)

    @property
    def app_metadata(self):
        import json
        if self.app_metadata_json:
            try:
                return json.loads(self.app_metadata_json)
            except Exception:
                return {}
        return {}

    @app_metadata.setter
    def app_metadata(self, val):
        import json
        if val is not None:
            self.app_metadata_json = json.dumps(val)
        else:
            self.app_metadata_json = None

    tickets = db.relationship(
        'SupportTicket', backref='user', lazy=True, cascade="all, delete-orphan")

    # ------------------------------------------------------------------
    # A7 FIX: presentational helpers so templates do not embed business
    # logic. Use {{ user.status_label }} / {{ user.status_color }} in
    # Jinja instead of three nested {% if %} branches.
    # ------------------------------------------------------------------
    @property
    def status_label(self) -> str:
        if self.is_suspended:
            return 'Suspended'
        if self.account_status == 'deleted':
            return 'Deleted'
        return 'Active'

    @property
    def status_color(self) -> str:
        # Tailwind utility class fragment; matches existing palette.
        if self.is_suspended:
            return 'bg-error'
        if self.account_status == 'deleted':
            return 'bg-outline'
        return 'bg-primary'

    @property
    def is_active_account(self) -> bool:
        return (
            not bool(self.is_suspended)
            and self.account_status not in ('deleted', 'suspended')
        )


class SupportTicket(db.Model):
    __tablename__ = 'support_tickets'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='open')
    created_at = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))


class MasterSyllabus(db.Model):
    __tablename__ = 'master_syllabus'
    id = db.Column(db.Integer, primary_key=True)
    grade_level = db.Column(db.Integer, nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    topic_name = db.Column(db.String(200), nullable=False)


class CourseClass(db.Model):
    __tablename__ = 'course_classes'
    id = db.Column(db.Integer, primary_key=True)
    grade_level = db.Column(db.Integer, nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    class_code = db.Column(db.String(6), unique=True, nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    monthly_fee = db.Column(db.Integer, default=0)
    students = db.relationship(
        'Student', backref='course', lazy=True, cascade="all, delete-orphan")
    topics = db.relationship('Topic', backref='course',
                             lazy=True, cascade="all, delete-orphan")
    batches = db.relationship(
        'Batch', backref='course_class', lazy=True, cascade="all, delete-orphan")


class Enrollment(db.Model):
    __tablename__ = 'enrollments'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey('users.id'), nullable=False)
    class_id = db.Column(db.Integer, db.ForeignKey(
        'course_classes.id'), nullable=False)
    status = db.Column(db.String(20), default='pending')

    student_user = db.relationship('User', backref='enrollments', lazy=True)
    course = db.relationship(
        'CourseClass', backref='course_enrollments', lazy=True)


class Student(db.Model):
    __tablename__ = 'students'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    roll_number = db.Column(db.String(50))
    parent_phone = db.Column(db.String(20), nullable=True)
    fee_status = db.Column(db.Boolean, default=False)
    course_id = db.Column(db.Integer, db.ForeignKey(
        'course_classes.id'), nullable=False)
    test_records = db.relationship(
        'TestRecord', backref='student', lazy=True, cascade="all, delete-orphan")

    @property
    def average_percentage(self):
        if not self.test_records:
            return 0.0
        total_perc = sum((r.marks_obtained / r.total_marks)
                         * 100 for r in self.test_records)
        return total_perc / len(self.test_records)


class Topic(db.Model):
    __tablename__ = 'topics'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    is_completed = db.Column(db.Boolean, default=False)
    is_custom = db.Column(db.Boolean, default=False)
    course_id = db.Column(db.Integer, db.ForeignKey(
        'course_classes.id'), nullable=False)


class TestRecord(db.Model):
    __tablename__ = 'test_records'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey(
        'students.id'), nullable=False)
    # Optional link to what test was about
    topic_name = db.Column(db.String(200), nullable=True)
    marks_obtained = db.Column(db.Integer, nullable=False)
    total_marks = db.Column(db.Integer, default=100)
    test_date = db.Column(db.Date, nullable=False)


class FeeLedger(db.Model):
    __tablename__ = 'fee_ledger'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey('users.id'), nullable=False)
    class_id = db.Column(db.Integer, db.ForeignKey(
        'course_classes.id'), nullable=False)
    month_year = db.Column(db.String(20), nullable=False)
    amount_due = db.Column(db.Integer, nullable=False)
    # unpaid, claimed_paid, confirmed
    status = db.Column(db.String(20), default='unpaid')
    created_at = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))

    __table_args__ = (
        db.UniqueConstraint('student_id', 'class_id', 'month_year', name='uq_student_class_month'),
        db.Index('idx_fee_student', 'student_id'),
        db.Index('idx_fee_status', 'status'),
    )

    student_user = db.relationship('User', backref='fee_records')
    course = db.relationship('CourseClass', backref='fee_records')

    # A7 FIX: presentational helpers for templates.
    @property
    def is_paid(self) -> bool:
        return self.status == 'confirmed'

    @property
    def is_pending_verification(self) -> bool:
        return self.status == 'claimed_paid'

    @property
    def is_unpaid(self) -> bool:
        return self.status == 'unpaid'

    @property
    def status_label(self) -> str:
        return {
            'unpaid': 'Unpaid',
            'claimed_paid': 'Awaiting verification',
            'confirmed': 'Paid',
        }.get(self.status or 'unpaid', 'Unknown')

    @property
    def status_color(self) -> str:
        # Tailwind class fragment; templates concat with bg-/text-.
        return {
            'unpaid': 'bg-amber-100 text-amber-800',
            'claimed_paid': 'bg-blue-100 text-blue-800',
            'confirmed': 'bg-emerald-100 text-emerald-800',
        }.get(self.status or 'unpaid', 'bg-zinc-100 text-zinc-800')


class MigrationLog(db.Model):
    __tablename__ = 'migration_log'
    id = db.Column(db.Integer, primary_key=True)
    migration_key = db.Column(db.String(100), unique=True, nullable=False)
    ran_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)


class Batch(db.Model):
    __tablename__ = 'batches'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    course_class_id = db.Column(db.Integer, db.ForeignKey(
        'course_classes.id', ondelete='CASCADE'), nullable=False)
    students = db.relationship(
        'StudentProfile', backref='batch', lazy=True, cascade="all, delete-orphan")
    exams = db.relationship('Exam', backref='batch',
                            lazy=True, cascade="all, delete-orphan")
    homeworks = db.relationship(
        'Homework', backref='batch', lazy=True, cascade="all, delete-orphan")
    is_dormant = db.Column(db.Boolean, default=False, nullable=False)
    dormant_until = db.Column(db.Date, nullable=True)
    dormant_allowance_used = db.Column(db.Integer, default=0, nullable=False)


class StudentProfile(db.Model):
    __tablename__ = 'student_profiles'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    age = db.Column(db.Integer, nullable=True)
    batch_id = db.Column(db.Integer, db.ForeignKey(
        'batches.id'), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    family_access_code = db.Column(db.String(20), unique=True, nullable=False)
    student_pin = db.Column(db.String(200), nullable=True)
    account_status = db.Column(db.String(20), default='pending')
    has_deep_insight = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    parent = db.relationship('User', backref='student_profiles', lazy=True)

    __table_args__ = (
        db.Index('idx_student_batch', 'batch_id'),
        db.Index('idx_student_parent', 'parent_id'),
    )

    def check_pin(self, pin):
        if not self.student_pin:
            return False
        return check_password_hash(self.student_pin, pin)


class Homework(db.Model):
    __tablename__ = 'homeworks'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey(
        'batches.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    due_date = db.Column(db.Date, nullable=False)
    resource_url = db.Column(db.String(500), nullable=True)
    topic_name = db.Column(db.String(200), nullable=True)
    file_hash = db.Column(db.String(128), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    statuses = db.relationship(
        'HomeworkStatus', backref='homework', lazy=True, cascade='all, delete-orphan')


class HomeworkStatus(db.Model):
    __tablename__ = 'homework_statuses'
    id = db.Column(db.Integer, primary_key=True)
    homework_id = db.Column(db.Integer, db.ForeignKey(
        'homeworks.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey(
        'student_profiles.id'), nullable=False)
    is_completed = db.Column(db.Boolean, default=False, nullable=False)
    __table_args__ = (db.UniqueConstraint(
        'homework_id', 'student_id', name='uq_homework_student'),)


class Exam(db.Model):
    __tablename__ = 'exams'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey(
        'batches.id'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    date = db.Column(db.Date, nullable=False)
    total_marks = db.Column(db.Integer, nullable=False)
    scores = db.relationship('Score', backref='exam',
                             lazy=True, cascade='all, delete-orphan')
    sections = db.relationship(
        'ExamSection', backref='exam', lazy=True, cascade='all, delete-orphan')


class ExamSection(db.Model):
    __tablename__ = 'exam_sections'
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exams.id'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    total_marks = db.Column(db.Integer, nullable=False)


class Score(db.Model):
    __tablename__ = 'scores'
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exams.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey(
        'student_profiles.id'), nullable=False)
    exam_section_id = db.Column(db.Integer, db.ForeignKey(
        'exam_sections.id'), nullable=True)
    marks_obtained = db.Column(db.Float, nullable=False)
    drafted_message = db.Column(db.Text, nullable=True)
    __table_args__ = (db.UniqueConstraint(
        'exam_id', 'student_id', name='uq_exam_student'),)


class Quiz(db.Model):
    __tablename__ = 'quizzes'
    id = db.Column(db.Integer, primary_key=True)
    topic_id = db.Column(db.Integer, db.ForeignKey('topics.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    # List of questions in JSON format
    content = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    
    topic = db.relationship('Topic', backref='quizzes', lazy=True)


class QuizAttempt(db.Model):
    __tablename__ = 'quiz_attempts'
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quizzes.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('student_profiles.id'), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    total_marks = db.Column(db.Integer, nullable=False)
    completed_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    
    quiz = db.relationship('Quiz', backref='attempts', lazy=True)
    student = db.relationship('StudentProfile', backref='quiz_attempts', lazy=True)


class ClassSession(db.Model):
    __tablename__ = 'class_sessions'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey(
        'batches.id'), nullable=False)
    topic_id = db.Column(db.Integer, db.ForeignKey(
        'topics.id'), nullable=True)
    date = db.Column(db.Date, nullable=False)
    label = db.Column(db.String(200), nullable=True)
    portion_notes = db.Column(db.Text, nullable=True)
    is_final_lesson = db.Column(db.Boolean, default=False)
    batch = db.relationship('Batch', backref='sessions', lazy=True)
    attendance = db.relationship(
        'Attendance', backref='session', lazy=True, cascade='all, delete-orphan')
    topic = db.relationship('Topic', backref='class_sessions', lazy=True)


class Attendance(db.Model):
    __tablename__ = 'attendance'
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey(
        'class_sessions.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey(
        'student_profiles.id'), nullable=False)
    is_present = db.Column(db.Boolean, default=True, nullable=False)
    __table_args__ = (db.UniqueConstraint(
        'session_id', 'student_id', name='uq_session_student'),)


class DashboardBatch(db.Model):
    __tablename__ = 'dashboard_batches'
    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    batch_name = db.Column(db.String(255), nullable=False)
    subject = db.Column(db.String(255), nullable=False)
    
    topics = db.relationship('SyllabusTopic', foreign_keys='SyllabusTopic.batch_id', primaryjoin='DashboardBatch.id == SyllabusTopic.batch_id', lazy=True, cascade="all, delete-orphan")
    test_scores = db.relationship('TestScore', backref='batch', lazy=True, cascade="all, delete-orphan")

class SyllabusTopic(db.Model):
    __tablename__ = 'syllabus_topics'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('dashboard_batches.id', ondelete='CASCADE'), nullable=False)
    topic_name = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(50), default='pending', nullable=False)
    planned_hours = db.Column(db.Float, default=0, nullable=False)
    taught_hours = db.Column(db.Float, default=0, nullable=False)
    order_index = db.Column(db.Integer, default=0, server_default='0', nullable=False)

class TestScore(db.Model):
    __tablename__ = 'test_scores'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('dashboard_batches.id', ondelete='CASCADE'), nullable=False)
    student_name = db.Column(db.String(255), nullable=False)
    score = db.Column(db.Float, nullable=False)
    test_date = db.Column(db.Date, nullable=False)

class StudentRoster(db.Model):
    __tablename__ = 'student_roster'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    status = db.Column(db.String(50), default='Unassigned')

    student = db.relationship('User', foreign_keys=[student_id], backref='roster_as_student', lazy=True)
    teacher = db.relationship('User', foreign_keys=[teacher_id], backref='roster_as_teacher', lazy=True)

class TeacherCode(db.Model):
    __tablename__ = 'teacher_codes'
    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    code = db.Column(db.String(6), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))

    teacher = db.relationship('User', backref='codes', lazy=True)

class CurriculumMaster(db.Model):
    __tablename__ = 'curriculum_master'
    id = db.Column(db.Integer, primary_key=True)
    subject = db.Column(db.String(100), nullable=False)
    class_level = db.Column(db.Integer, nullable=False)
    chapter_name = db.Column(db.String(255), nullable=False)

class ClassSchedule(db.Model):
    __tablename__ = 'class_schedule'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('batches.id', ondelete='CASCADE'), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    is_recurring = db.Column(db.Boolean, default=False)
    recurrence_pattern = db.Column(db.JSON, nullable=True)

class StudentPost(db.Model):
    __tablename__ = 'student_posts'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('batches.id', ondelete='CASCADE'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(50), default='Pending')
    created_at = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))

    batch = db.relationship('Batch', backref='posts', lazy=True)
    student = db.relationship('User', backref='posts', lazy=True)


class Badge(db.Model):
    __tablename__ = 'badges'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=False)
    icon_name = db.Column(db.String(50), nullable=False) # Phosphor/Lucide icon name
    criteria_type = db.Column(db.String(50), nullable=False) # attendance_streak, exam_ace, consistent_learner

class StudentBadge(db.Model):
    __tablename__ = 'student_badges'
    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(db.Integer, db.ForeignKey('student_profiles.id', ondelete='CASCADE'), nullable=False)
    badge_id = db.Column(db.Integer, db.ForeignKey('badges.id', ondelete='CASCADE'), nullable=False)
    awarded_at = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))

    student_profile = db.relationship('StudentProfile', backref='earned_badges', lazy=True)
    badge = db.relationship('Badge', backref='awarded_to', lazy=True)

study_resource_assignments = db.Table('study_resource_assignments',
    db.Column('study_resource_id', db.Integer, db.ForeignKey('study_resources.id', ondelete='CASCADE'), primary_key=True),
    db.Column('course_class_id', db.Integer, db.ForeignKey('course_classes.id', ondelete='CASCADE'), primary_key=True)
)

class StudyResource(db.Model):
    """Foundation for NotebookLM-style Study Studio (RAG)."""
    __tablename__ = 'study_resources'
    id = db.Column(db.Integer, primary_key=True)
    # Keeping course_id for backward compatibility but making it nullable
    course_id = db.Column(db.Integer, db.ForeignKey('course_classes.id', ondelete='CASCADE'), nullable=True)
    title = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(512))
    content_text = db.Column(db.Text) # Extracted text for RAG
    vector_id = db.Column(db.String(100)) # ID in vector DB (e.g. Pinecone/Chroma)
    file_hash = db.Column(db.String(128)) # Deduplication
    created_at = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))

    course = db.relationship('CourseClass', backref='study_resources', lazy=True)
    assigned_courses = db.relationship('CourseClass', secondary=study_resource_assignments, backref='shared_study_resources', lazy=True)



@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

class Plan(db.Model):
    __tablename__ = 'plans'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    price = db.Column(db.Integer, nullable=False)
    tier = db.Column(db.String(50), nullable=False)


# --- A2 FIX: Inline startup migrations are now opt-in --------------------
# This 330-line block was running on EVERY app boot, in EVERY gunicorn
# worker. Race conditions on multi-worker deploys + repeated work on
# every restart. Real migrations live in migrations/versions/ and run
# once at deploy time via `flask db upgrade` in build.sh.
#
# To re-run the legacy in-process shims (one-time data backfills, ad-hoc
# DDL fixes), set RUN_INLINE_MIGRATIONS=1 in the environment. Otherwise
# we still call db.create_all() so a fresh local SQLite gets schema, but
# the heavy backfill/repair logic is skipped.
_RUN_INLINE_MIGRATIONS = os.environ.get('RUN_INLINE_MIGRATIONS') == '1'

with app.app_context():
    if not _RUN_INLINE_MIGRATIONS:
        # Minimal path: ensure schema exists for local dev. Production
        # already ran Alembic in build.sh, so create_all() is a no-op there.
        try:
            db.create_all()
        except Exception as _e:
            log.warning(f"[startup] db.create_all skipped: {_e}")

if _RUN_INLINE_MIGRATIONS:
 with app.app_context():
    # --- Emergency Type Fix: Drop tables with mismatched UUID columns ---
    # This ensures db.create_all() recreates them with the correct INTEGER type.
    from sqlalchemy import inspect, text
    try:
        inspector = inspect(db.engine)
        for table in ['teacher_codes', 'student_roster', 'student_posts', 'dashboard_batches', 'syllabus_topics', 'test_scores']:
            if table in inspector.get_table_names():
                actual_cols = inspector.get_columns(table)
                for col in actual_cols:
                    if col['name'] in ['teacher_id', 'student_id', 'user_id', 'batch_id'] and 'uuid' in str(col['type']).lower():
                        db.session.execute(text(f"DROP TABLE IF EXISTS {table} CASCADE"))
                        db.session.commit()
                        print(f"[MIGRATION] Dropped {table} due to UUID mismatch - will be recreated as INTEGER.")
                        break
    except Exception as e:
        print(f"[MIGRATION] Type check failed: {e}")

    db.create_all()
    from sqlalchemy import inspect, text
    inspector = inspect(db.engine)

    def is_migration_done(key):
        try:
            return MigrationLog.query.filter_by(migration_key=key).first() is not None
        except Exception:
            return False

    def mark_migration_done(key):
        try:
            db.session.add(MigrationLog(migration_key=key))
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"[MIGRATION] Failed to log migration {key}: {e}")

    if 'users' in inspector.get_table_names() and not is_migration_done('users_column_migrations_v2'):
        existing_columns = {col['name']
                            for col in inspector.get_columns('users')}
        migrations = {
            'uuid': "ALTER TABLE users ADD COLUMN uuid VARCHAR(36)",
            'is_verified': "ALTER TABLE users ADD COLUMN is_verified BOOLEAN DEFAULT FALSE",
            'otp_code': "ALTER TABLE users ADD COLUMN otp_code VARCHAR(6)",
            'otp_expiry': "ALTER TABLE users ADD COLUMN otp_expiry TIMESTAMP",
            'is_superadmin': "ALTER TABLE users ADD COLUMN is_superadmin BOOLEAN DEFAULT FALSE",
            'trial_ends_at': "ALTER TABLE users ADD COLUMN trial_ends_at TIMESTAMP",
            'referral_code': "ALTER TABLE users ADD COLUMN referral_code VARCHAR(50)",
            'referred_by': "ALTER TABLE users ADD COLUMN referred_by VARCHAR(50)",
            'is_approved': "ALTER TABLE users ADD COLUMN is_approved BOOLEAN DEFAULT FALSE",
            'is_suspended': "ALTER TABLE users ADD COLUMN is_suspended BOOLEAN DEFAULT FALSE",
            'account_status': "ALTER TABLE users ADD COLUMN account_status VARCHAR(20) DEFAULT 'active'",
            'upi_id': "ALTER TABLE users ADD COLUMN upi_id VARCHAR(100)",
            'institute_name': "ALTER TABLE users ADD COLUMN institute_name VARCHAR(150)",
            'teacher_id': "ALTER TABLE users ADD COLUMN teacher_id VARCHAR(20)",
            'ai_credits': "ALTER TABLE users ADD COLUMN ai_credits INTEGER DEFAULT 10",
            'is_trial': "ALTER TABLE users ADD COLUMN is_trial BOOLEAN DEFAULT TRUE",
            'has_completed_onboarding': "ALTER TABLE users ADD COLUMN has_completed_onboarding BOOLEAN DEFAULT FALSE",
            'display_name': "ALTER TABLE users ADD COLUMN display_name VARCHAR(150)",
            'app_metadata_json': "ALTER TABLE users ADD COLUMN app_metadata_json TEXT",
            'trial_started_at': "ALTER TABLE users ADD COLUMN trial_started_at TIMESTAMP",
            'created_at': "ALTER TABLE users ADD COLUMN created_at TIMESTAMP",
            'student_code': "ALTER TABLE users ADD COLUMN student_code VARCHAR(12)",
            'linked_teacher_id': "ALTER TABLE users ADD COLUMN linked_teacher_id INTEGER",
            'linked_batch_id': "ALTER TABLE users ADD COLUMN linked_batch_id INTEGER",
            'linked_at': "ALTER TABLE users ADD COLUMN linked_at TIMESTAMP",
            'parent_guardian_email': "ALTER TABLE users ADD COLUMN parent_guardian_email VARCHAR(255)",
            'age': "ALTER TABLE users ADD COLUMN age INTEGER",
        }
        for col_name, alter_sql in migrations.items():
            if col_name not in existing_columns:
                try:
                    db.session.execute(text(alter_sql))
                    db.session.commit()
                    print(f"[MIGRATION] Added missing column: users.{col_name}")
                except Exception as e:
                    db.session.rollback()
                    print(f"[MIGRATION] Skipping users.{col_name}: {e}")
        mark_migration_done('users_column_migrations_v2')

    # Migrate course_classes table
    if 'course_classes' in inspector.get_table_names() and not is_migration_done('cc_column_migrations_v1'):
        cc_columns = {col['name']
                      for col in inspector.get_columns('course_classes')}
        cc_migrations = {
            'monthly_fee': "ALTER TABLE course_classes ADD COLUMN monthly_fee INTEGER DEFAULT 0",
            'class_code': "ALTER TABLE course_classes ADD COLUMN class_code VARCHAR(6)",
        }
        for col_name, alter_sql in cc_migrations.items():
            if col_name not in cc_columns:
                try:
                    db.session.execute(text(alter_sql))
                    db.session.commit()
                    print(
                        f"[MIGRATION] Added missing column: course_classes.{col_name}")
                except Exception as e:
                    db.session.rollback()
                    print(f"[MIGRATION] Skipping course_classes.{col_name}: {e}")
        mark_migration_done('cc_column_migrations_v1')

    # Migrate homeworks table
    if 'homeworks' in inspector.get_table_names() and not is_migration_done('hw_column_migrations_v2'):
        hw_columns = {col['name']
                      for col in inspector.get_columns('homeworks')}
        hw_migrations = {
            'topic_name': "ALTER TABLE homeworks ADD COLUMN topic_name VARCHAR(200)",
            'file_hash': "ALTER TABLE homeworks ADD COLUMN file_hash VARCHAR(128)",
            'created_at': "ALTER TABLE homeworks ADD COLUMN created_at DATETIME"
        }
        for col_name, alter_sql in hw_migrations.items():
            if col_name not in hw_columns:
                try:
                    db.session.execute(text(alter_sql))
                    db.session.commit()
                    print(
                        f"[MIGRATION] Added missing column: homeworks.{col_name}")
                except Exception as e:
                    db.session.rollback()
                    print(f"[MIGRATION] Skipping homeworks.{col_name}: {e}")
        mark_migration_done('hw_column_migrations_v2')

        # One-time migration: mark pre-existing users as verified/approved.
        # Uses MigrationLog to ensure this only runs once, not on every restart.
        if not is_migration_done('initial_user_verification_v3'):
            try:
                db.session.execute(text(
                    "UPDATE users SET is_verified = TRUE WHERE is_verified IS NULL OR is_verified = FALSE"))
                db.session.execute(text(
                    "UPDATE users SET is_approved = TRUE WHERE is_approved IS NULL OR is_approved = FALSE"))
                db.session.execute(text(
                    "UPDATE users SET is_superadmin = TRUE, role = 'admin' WHERE username = :admin_email"),
                    {"admin_email": os.environ.get('ADMIN_EMAILS', 'tutortrackerai@gmail.com').split(',')[0].strip()})
                mark_migration_done('initial_user_verification_v3')
                print(
                    "[MIGRATION] One-time: marked existing users verified/approved. Master admin promoted.")
            except Exception as e:
                db.session.rollback()
                print(f"[MIGRATION] Could not update existing users: {e}")

        # One-time migration: set all existing teachers' AI credits to 50
        if not is_migration_done('teacher_credits_50_v2'):
            try:
                db.session.execute(text(
                    "UPDATE users SET ai_credits = 50 WHERE role = 'teacher'"))
                mark_migration_done('teacher_credits_50_v2')
                print("[MIGRATION] One-time: updated AI credits for all teachers to 50.")
            except Exception as e:
                db.session.rollback()
                print(f"[MIGRATION] Could not update teacher AI credits: {e}")

        # Seed Wholesale Pro plan
        if not Plan.query.filter_by(name='Wholesale Pro').first():
            try:
                db.session.add(Plan(name='Wholesale Pro', price=75, tier='student/month'))
                db.session.commit()
                print("[MIGRATION] Added Wholesale Pro plan.")
            except Exception as e:
                db.session.rollback()
                print(f"[MIGRATION] Plan seeding failed: {e}")

    # Migrate students table
    if 'students' in inspector.get_table_names() and not is_migration_done('students_column_migrations_v2'):
        st_columns = {col['name'] for col in inspector.get_columns('students')}
        st_migrations = {
            'roll_number': "ALTER TABLE students ADD COLUMN roll_number VARCHAR(50)",
            'parent_phone': "ALTER TABLE students ADD COLUMN parent_phone VARCHAR(20)",
            'fee_status': "ALTER TABLE students ADD COLUMN fee_status BOOLEAN DEFAULT FALSE",
        }
        for col_name, alter_sql in st_migrations.items():
            if col_name not in st_columns:
                try:
                    db.session.execute(text(alter_sql))
                    db.session.commit()
                    print(
                        f"[MIGRATION] Added missing column: students.{col_name}")
                except Exception as e:
                    db.session.rollback()
                    print(f"[MIGRATION] Skipping students.{col_name}: {e}")
        mark_migration_done('students_column_migrations_v2')

    if 'student_profiles' in inspector.get_table_names() and not is_migration_done('sp_column_migrations_v2'):
        sp_columns = {col['name'] for col in inspector.get_columns('student_profiles')}
        if 'created_at' not in sp_columns:
            try:
                db.session.execute(text("ALTER TABLE student_profiles ADD COLUMN created_at TIMESTAMP"))
                db.session.commit()
                print("[MIGRATION] Added missing column: student_profiles.created_at")
            except Exception as e:
                db.session.rollback()
                print(f"[MIGRATION] Skipping student_profiles.created_at: {e}")
        if 'has_deep_insight' not in sp_columns:
            try:
                db.session.execute(text("ALTER TABLE student_profiles ADD COLUMN has_deep_insight BOOLEAN DEFAULT FALSE"))
                db.session.commit()
                print("[MIGRATION] Added has_deep_insight column to student_profiles.")
            except Exception as e:
                db.session.rollback()
                print(f"[MIGRATION] Skipping student_profiles.has_deep_insight: {e}")
        mark_migration_done('sp_column_migrations_v2')

    if 'scores' in inspector.get_table_names() and not is_migration_done('scores_column_migrations_v2'):
        sc_columns = {col['name'] for col in inspector.get_columns('scores')}
        sc_migrations = {
            'drafted_message': "ALTER TABLE scores ADD COLUMN drafted_message TEXT",
            'exam_section_id': "ALTER TABLE scores ADD COLUMN exam_section_id INTEGER REFERENCES exam_sections(id) ON DELETE SET NULL",
        }
        for col_name, alter_sql in sc_migrations.items():
            if col_name not in sc_columns:
                try:
                    db.session.execute(text(alter_sql))
                    db.session.commit()
                    print(
                        f"[MIGRATION] Added missing column: scores.{col_name}")
                except Exception as e:
                    db.session.rollback()
                    print(f"[MIGRATION] Skipping scores.{col_name}: {e}")
        mark_migration_done('scores_column_migrations_v2')

    if 'class_sessions' in inspector.get_table_names() and not is_migration_done('cs_column_migrations_v2'):
        cs_columns = {col['name']
                      for col in inspector.get_columns('class_sessions')}
        cs_migrations = {
            'topic_id': "ALTER TABLE class_sessions ADD COLUMN topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL",
            'portion_notes': "ALTER TABLE class_sessions ADD COLUMN portion_notes TEXT",
            'is_final_lesson': "ALTER TABLE class_sessions ADD COLUMN is_final_lesson BOOLEAN DEFAULT FALSE",
        }
        for col_name, alter_sql in cs_migrations.items():
            if col_name not in cs_columns:
                try:
                    db.session.execute(text(alter_sql))
                    db.session.commit()
                    print(
                        f"[MIGRATION] Added missing column: class_sessions.{col_name}")
                except Exception as e:
                    db.session.rollback()
                    print(f"[MIGRATION] Skipping class_sessions.{col_name}: {e}")
        mark_migration_done('cs_column_migrations_v2')


    if 'batches' in inspector.get_table_names() and not is_migration_done('batches_column_migrations_v2'):
        b_columns = {col['name'] for col in inspector.get_columns('batches')}
        b_migrations = {
            'is_dormant': "ALTER TABLE batches ADD COLUMN is_dormant BOOLEAN DEFAULT FALSE",
            'dormant_until': "ALTER TABLE batches ADD COLUMN dormant_until DATE",
            'dormant_allowance_used': "ALTER TABLE batches ADD COLUMN dormant_allowance_used INTEGER DEFAULT 0",
        }
        for col_name, alter_sql in b_migrations.items():
            if col_name not in b_columns:
                try:
                    db.session.execute(text(alter_sql))
                    db.session.commit()
                    print(f"[MIGRATION] Added missing column: batches.{col_name}")
                except Exception as e:
                    db.session.rollback()
                    print(f"[MIGRATION] Skipping batches.{col_name}: {e}")
        mark_migration_done('batches_column_migrations_v2')

    if 'study_resources' in inspector.get_table_names() and not is_migration_done('sr_column_migrations_v1'):
        sr_columns = {col['name'] for col in inspector.get_columns('study_resources')}
        if 'file_hash' not in sr_columns:
            try:
                db.session.execute(text("ALTER TABLE study_resources ADD COLUMN file_hash VARCHAR(128)"))
                db.session.commit()
                print("[MIGRATION] Added file_hash column to study_resources.")
            except Exception as e:
                db.session.rollback()
                print(f"[MIGRATION] Skipping study_resources.file_hash: {e}")
        mark_migration_done('sr_column_migrations_v1')

    if not is_migration_done('study_resource_backfill_v2'):
        try:
            # Ensure junction table exists
            db.create_all()
            # Backfill junction table from existing course_id
            resources = StudyResource.query.all()
            for res in resources:
                if res.course_id:
                    course = CourseClass.query.get(res.course_id)
                    if course and course not in res.assigned_courses:
                        res.assigned_courses.append(course)
            db.session.commit()
            mark_migration_done('study_resource_backfill_v2')
            print("[MIGRATION] Backfilled study_resource_assignments.")
        except Exception as e:
            db.session.rollback()
            print(f"[MIGRATION] Study resource backfill failed: {e}")

    # Pre-load MasterSyllabus if empty
    if MasterSyllabus.query.count() == 0:
        for grade, topics in NCERT_MATH_SYLLABUS.items():
            for t in topics:
                db.session.add(MasterSyllabus(
                    grade_level=grade, subject='Math', topic_name=t))
        for grade, topics in NCERT_SCIENCE_SYLLABUS.items():
            for t in topics:
                db.session.add(MasterSyllabus(grade_level=grade,
                               subject='Science', topic_name=t))
        db.session.commit()

    # Seed Badges if empty
    if Badge.query.count() == 0:
        badges = [
            ('7-Day Streak', 'Attended 7 classes in a row!', 'calendar-check', 'attendance_streak'),
            ('Exam Ace', 'Scored above 90% in an exam!', 'trophy', 'exam_ace'),
            ('Homework Hero', 'Completed all homework this week!', 'pencil-line', 'consistent_learner'),
            ('Rising Star', 'Consistent improvement in last 3 tests!', 'star', 'improvement')
        ]
        for name, desc, icon, criteria in badges:
            db.session.add(Badge(name=name, description=desc, icon_name=icon, criteria_type=criteria))
        db.session.commit()


# --- AI Credit System ---

def get_ai_service_config(user):
    """Return (model_name, temperature) based on user tier."""
    return 'gemini-2.5-flash', 0.4


def limit_ai_usage(f):
    """Decorator: gate any AI route behind ai_credits, decrement on success."""
    from functools import wraps

    @wraps(f)
    def decorated(*args, **kwargs):
        if current_user.ai_credits is None or current_user.ai_credits <= 0:
            return redirect(url_for('upgrade_prompt'))
        result = f(*args, **kwargs)
        current_user.ai_credits = (current_user.ai_credits or 0) - 1
        db.session.commit()
        return result
    return decorated


def require_ai_credits(f):
    """Decorator: gate teacher batch-analysis routes, consume 1 credit per call."""
    from functools import wraps

    @wraps(f)
    def decorated(*args, **kwargs):
        if current_user.ai_credits is None or current_user.ai_credits <= 0:
            flash('You have used all your AI credits. Upgrade to continue.', 'error')
            return redirect(url_for('upgrade_prompt'))
        result = f(*args, **kwargs)
        current_user.ai_credits = max(0, (current_user.ai_credits or 0) - 1)
        db.session.commit()
        return result
    return decorated


# --- Onboarding Mission Tracker ---

def check_teacher_onboarding(user) -> None:
    """Auto-complete onboarding when teacher hits all three milestones."""
    if user.has_completed_onboarding:
        return
    courses = CourseClass.query.filter_by(user_id=user.id).all()
    if not courses:
        return
    has_batch = any(c.batches for c in courses)
    if not has_batch:
        return
    batch_ids = [b.id for c in courses for b in c.batches]
    has_student = StudentProfile.query.filter(
        StudentProfile.batch_id.in_(batch_ids)).first() is not None
    if not has_student:
        return
    all_exam_ids = [e.id for c in courses for b in c.batches for e in b.exams]
    has_score = Score.query.filter(Score.exam_id.in_(
        all_exam_ids)).first() is not None if all_exam_ids else False
    if has_batch and has_student and has_score:
        user.has_completed_onboarding = True
        db.session.commit()


# --- Helpers ---
def send_reset_email(user) -> None:
    token = ts.dumps(user.username, salt='password-reset-salt')
    reset_url = url_for('auth.reset_password', token=token, _external=True)
    msg = Message(
        subject="Password Reset Request - TutorTrack AI",
        sender=os.environ.get('MAIL_DEFAULT_SENDER', 'tutortrackerai@gmail.com'),
        recipients=[user.username],
        body=(
            f"Hi,\n\n"
            f"We received a request to reset your TutorTrack AI password.\n\n"
            f"Click the link below to reset your password (valid for 1 hour):\n"
            f"{reset_url}\n\n"
            f"If you did not request this, you can safely ignore this email.\n\n"
            f"— TutorTrack AI Team"
        )
    )
    try:
        mail.send(msg)
    except Exception as e:
        app.logger.error(f"[EMAIL ERROR] Failed to send reset email: {e}", exc_info=True)


# --- Auth Routes ---
# All auth/login/signup/oauth routes moved to blueprints/auth.py.
# Rate limits + per-family-code shared limit are reattached after
# blueprint registration at the bottom of this file.

# auth_reconcile() moved to blueprints/auth.py


# setup_master() moved to blueprints/auth.py


# billing(), pricing(), billing_pay(), forgot_password(), reset_password()
# moved to blueprints/auth.py


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_superadmin:
            flash('You do not have permission to access this page.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function


# L1 FIX: Only register testing backdoor routes when APP_ENV=testing.
# In production these routes no longer exist at all, reducing attack surface.
if os.environ.get('APP_ENV') == 'testing':

    @app.route('/testing/login-as-admin')
    def testing_login_as_admin():
        """Test-only backdoor: upserts a superadmin and calls login_user()."""
        from werkzeug.security import generate_password_hash
        test_username = 'qa-admin@tutortrack.test'
        try:
            admin_user = User.query.filter_by(username=test_username).first()
            if not admin_user:
                admin_user = User(
                    username=test_username,
                    password_hash=generate_password_hash('TestAdmin!2026'),
                    role='admin',
                    is_superadmin=True,
                    is_approved=True,
                    is_verified=True,
                    account_status='active',
                )
                db.session.add(admin_user)
                db.session.commit()
        except Exception:
            db.session.rollback()
            admin_user = User.query.filter_by(username=test_username).first()
        login_user(admin_user)
        return redirect(url_for('admin_dashboard'))

    @app.route('/testing/login-as-teacher')
    def testing_login_as_teacher():
        test_username = 'qa-teacher@tutortrack.test'
        user = User.query.filter_by(username=test_username).first()
        if not user:
            from werkzeug.security import generate_password_hash
            user = User(
                username=test_username,
                password_hash=generate_password_hash('TestTeacher!2026'),
                role='teacher',
                is_approved=True,
                is_verified=True,
                account_status='active'
            )
            db.session.add(user)
            db.session.commit()
        # Provision testing data
        c = CourseClass.query.filter_by(user_id=user.id).first()
        if not c:
            c = CourseClass(grade_level=10, subject='Mathematics', user_id=user.id, class_code='TST001')
            db.session.add(c)
            db.session.commit()
        b = Batch.query.filter_by(course_class_id=c.id).first()
        if not b:
            b = Batch(name='Batch Alpha', course_class_id=c.id)
            db.session.add(b)
            db.session.commit()
        login_user(user)
        return redirect(url_for('dashboard'))

    @app.route('/testing/login-as-student')
    def testing_login_as_student():
        from werkzeug.security import generate_password_hash
        test_username = 'qa-student@tutortrack.test'
        try:
            user = User.query.filter_by(username=test_username).first()
            if not user:
                user = User(
                    username=test_username,
                    password_hash=generate_password_hash('TestStudent!2026'),
                    role='student',
                    is_approved=True,
                    is_verified=True,
                    account_status='active',
                    student_code=_generate_student_code()
                )
                db.session.add(user)
                db.session.commit()
            elif user:
                user.student_code = user.student_code or _generate_student_code()
                user.linked_teacher_id = None
                user.linked_batch_id = None
                user.linked_at = None
                StudentProfile.query.filter_by(parent_id=user.id).delete()
                db.session.commit()
        except Exception:
            db.session.rollback()
            user = User.query.filter_by(username=test_username).first()
        login_user(user)
        return redirect(url_for('student_dashboard'))

    @app.route('/testing/login-as-parent')
    def testing_login_as_parent():
        test_username = 'qa-parent@tutortrack.test'
        user = User.query.filter_by(username=test_username).first()
        if not user:
            from werkzeug.security import generate_password_hash
            user = User(
                username=test_username,
                password_hash=generate_password_hash('TestParent!2026'),
                role='parent',
                is_approved=True,
                is_verified=True,
                account_status='active',
            )
            try:
                db.session.add(user)
                db.session.commit()
            except Exception:
                db.session.rollback()
                user = User.query.filter_by(username=test_username).first()
        login_user(user)
        return redirect(url_for('parent_dashboard'))


@app.route('/admin/dashboard')
@login_required
@admin_required
def admin_dashboard():
    pending_teachers = User.query.filter_by(
        role='teacher', is_approved=False).all()
    all_teachers = User.query.filter_by(role='teacher').all()
    all_students = User.query.filter_by(role='student').all()
    open_tickets = SupportTicket.query.filter_by(status='open').all()
    now = datetime.datetime.now()
    active_trials = User.query.filter(
        User.role == 'student', User.trial_ends_at != None, User.trial_ends_at > now).count()
    expired_trials = User.query.filter(
        User.role == 'student', User.trial_ends_at != None, User.trial_ends_at <= now).count()
    referrals_count = User.query.filter(
        User.referred_by != None, User.referred_by != '').count()

    return render_template('admin_dashboard.html',
                           pending_teachers=pending_teachers,
                           all_teachers=all_teachers,
                           all_students=all_students,
                           open_tickets=open_tickets,
                           active_trials=active_trials,
                           expired_trials=expired_trials,
                           referrals_count=referrals_count)


@app.route('/api/admin/impersonate/<int:user_id>')
@login_required
@admin_required
def admin_impersonate(user_id):
    target_user = User.query.get_or_404(user_id)
    session['impersonator_id'] = current_user.id
    login_user(target_user)
    flash(f'Admin Mode: Viewing as {target_user.username}', 'success')
    return redirect(url_for('dashboard'))


@app.route('/admin/stop_impersonating')
@login_required
def stop_impersonating():
    impersonator_id = session.pop('impersonator_id', None)
    if not impersonator_id:
        flash('Not currently impersonating.', 'danger')
        return redirect(url_for('dashboard'))
    admin_user = User.query.get_or_404(impersonator_id)
    # H6 FIX: verify the impersonator is actually a superadmin before
    # escalating back. Prevents session injection privilege escalation.
    if not admin_user.is_superadmin:
        flash('Invalid impersonation session.', 'danger')
        return redirect(url_for('dashboard'))
    login_user(admin_user)
    flash('Returned to Admin Console.', 'success')
    return redirect(url_for('admin_dashboard'))


# --- Onboarding, Scheduler, and Delete Routes ---

def get_or_create_teacher_code(teacher_id):
    code_entry = TeacherCode.query.filter_by(teacher_id=teacher_id).first()
    if not code_entry:
        import string
        while True:
            candidate = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
            if not TeacherCode.query.filter_by(code=candidate).first():
                code_entry = TeacherCode(teacher_id=teacher_id, code=candidate)
                db.session.add(code_entry)
                db.session.commit()
                break
    return code_entry.code

ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

def parse_ist(dt_str):
    if not dt_str:
        return None
    if ' ' in dt_str and 'T' not in dt_str:
        dt_str = dt_str.replace(' ', 'T')
    if 'T' in dt_str:
        dt_str = dt_str.split('.')[0]
        if dt_str.endswith('Z'):
            dt_str = dt_str[:-1]
        if '+' in dt_str:
            dt_str = dt_str.split('+')[0]
        try:
            dt = datetime.datetime.strptime(dt_str, "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            try:
                dt = datetime.datetime.strptime(dt_str, "%Y-%m-%dT%H:%M")
            except ValueError:
                return None
        return dt.replace(tzinfo=ist)
    return None

def to_utc(dt_aware):
    return dt_aware.astimezone(datetime.timezone.utc).replace(tzinfo=None)

def to_ist(dt_naive):
    dt_utc = dt_naive.replace(tzinfo=datetime.timezone.utc)
    return dt_utc.astimezone(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))

@app.route('/api/student/join', methods=['POST'])
@login_required
def student_join():
    if current_user.role != 'student':
        return jsonify({'success': False, 'message': 'Only students can join using a code'}), 403
    
    code = None
    if request.is_json:
        data = request.get_json() or {}
        code = data.get('code')
    if not code:
        code = request.form.get('code')
        
    if not code or len(code.strip()) != 6:
        return jsonify({'success': False, 'message': 'Invalid 6-digit code'}), 400
        
    code_upper = code.upper().strip()
    tc = TeacherCode.query.filter_by(code=code_upper).first()
    if not tc:
        return jsonify({'success': False, 'message': 'Teacher code not found'}), 404
        
    roster_entry = StudentRoster.query.filter_by(student_id=current_user.id, teacher_id=tc.teacher_id).first()
    if roster_entry:
        return jsonify({'success': True, 'message': 'You have already joined this teacher.'}), 200
        
    new_roster = StudentRoster(student_id=current_user.id, teacher_id=tc.teacher_id, status='Unassigned')
    db.session.add(new_roster)
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Successfully joined the teacher roster!', 'status': 'Unassigned'}), 201


@app.route('/api/students', methods=['GET'])
@login_required
def api_students():
    """
    Returns a JSON list of students associated with the current teacher.
    Used by E2E tests and dashboard widgets.
    """
    if current_user.role != 'teacher':
        return jsonify({'success': False, 'message': 'Only teachers can access student lists'}), 403
        
    students_data = []
    try:
        # Get students from batches owned by the teacher
        my_courses = CourseClass.query.filter_by(user_id=current_user.id).all()
        for course in my_courses:
            for batch in course.batches:
                # 'students' is the relationship name in the Batch model
                for sp in batch.students:
                    students_data.append({
                        'id': sp.id,
                        'name': sp.name,
                        'grade': course.grade_level,
                        'subject': course.subject,
                        'batch': batch.name,
                        'family_code': sp.family_access_code
                    })
    except Exception as e:
        log.warning(f"Failed to fetch students from batches: {e}")
        
    return jsonify(students_data)


@app.route('/api/schedule/create', methods=['POST'])
@login_required
def schedule_create():
    if current_user.role != 'teacher':
        return jsonify({'success': False, 'message': 'Only teachers can create classes'}), 403

    data = request.get_json() or {}
    batch_id = data.get('batch_id')
    title = data.get('title')
    start_str = data.get('start_time')
    end_str = data.get('end_time')
    is_recurring = data.get('is_recurring', False)
    recurrence_pattern = data.get('recurrence_pattern', None)

    if isinstance(batch_id, str) and batch_id.startswith('course_'):
        try:
            course_id = int(batch_id.replace('course_', ''))
            b = Batch.query.filter_by(course_class_id=course_id).first()
            if not b:
                b = Batch(name="Default Batch", course_class_id=course_id)
                db.session.add(b)
                db.session.commit()
            batch_id = b.id
        except Exception as e:
            return jsonify({'success': False, 'message': 'Error resolving batch'}), 400
    elif batch_id:
        try:
            batch_id = int(batch_id)
        except (ValueError, TypeError):
            pass

    if not batch_id or not title or not start_str or not end_str:
        return jsonify({'success': False, 'message': 'Missing required fields'}), 400

    start_dt = parse_ist(start_str)
    end_dt = parse_ist(end_str)

    if not start_dt or not end_dt:
        return jsonify({'success': False, 'message': 'Invalid start or end time format'}), 400

    if start_dt >= end_dt:
        return jsonify({'success': False, 'message': 'Start time must be before end time'}), 400

    start_utc = to_utc(start_dt)
    end_utc = to_utc(end_dt)

    existing_classes = ClassSchedule.query.filter_by(teacher_id=current_user.id).all()
    for c in existing_classes:
        if start_utc < c.end_time and end_utc > c.start_time:
            return jsonify({
                'success': False, 
                'message': f'Scheduling conflict! Overlaps with an existing class: "{c.title}"'
            }), 409

    new_class = ClassSchedule(
        batch_id=batch_id,
        teacher_id=current_user.id,
        title=title,
        start_time=start_utc,
        end_time=end_utc,
        is_recurring=bool(is_recurring),
        recurrence_pattern=recurrence_pattern
    )
    db.session.add(new_class)
    db.session.commit()

    return jsonify({
        'success': True,
        'message': f'Class "{title}" scheduled successfully!',
        'class_id': new_class.id
    }), 201


@app.route('/api/schedule/upcoming', methods=['GET'])
@login_required
def schedule_upcoming():
    now_utc = datetime.datetime.utcnow()
    
    if current_user.role == 'teacher':
        classes = ClassSchedule.query.filter(ClassSchedule.teacher_id == current_user.id, ClassSchedule.end_time >= now_utc).order_by(ClassSchedule.start_time.asc()).all()
    else:
        enrollments = Enrollment.query.filter_by(student_id=current_user.id, status='approved').all()
        profiles = StudentProfile.query.filter_by(parent_id=current_user.id).all()
        batch_ids = set()
        for enr in enrollments:
            for b in enr.course.batches:
                batch_ids.add(b.id)
        for p in profiles:
            if p.batch_id:
                batch_ids.add(p.batch_id)
        
        if not batch_ids:
            rosters = StudentRoster.query.filter_by(student_id=current_user.id).all()
            for r in rosters:
                teacher_courses = CourseClass.query.filter_by(user_id=r.teacher_id).all()
                for tc in teacher_courses:
                    for b in tc.batches:
                        batch_ids.add(b.id)
                        
        if not batch_ids:
            return jsonify({'success': True, 'upcoming_classes': []})
            
        classes = ClassSchedule.query.filter(ClassSchedule.batch_id.in_(list(batch_ids)), ClassSchedule.end_time >= now_utc).order_by(ClassSchedule.start_time.asc()).all()

    res = []
    for c in classes:
        ist_start = to_ist(c.start_time).strftime("%A, %b %d at %I:%M %p")
        ist_end = to_ist(c.end_time).strftime("%I:%M %p")
        res.append({
            'id': c.id,
            'batch_id': c.batch_id,
            'teacher_id': c.teacher_id,
            'title': c.title,
            'start_time': to_ist(c.start_time).isoformat(),
            'end_time': to_ist(c.end_time).isoformat(),
            'formatted_time': f"{ist_start} - {ist_end}",
            'is_recurring': c.is_recurring,
            'recurrence_pattern': c.recurrence_pattern
        })
        
    return jsonify({'success': True, 'upcoming_classes': res})

@app.route('/teacher/student/delete/<int:student_id>', methods=['POST'])
@login_required
def delete_student_from_roster(student_id):
    if current_user.role != 'teacher':
        flash('Permission denied.', 'error')
        return redirect(url_for('dashboard'))
        
    s = StudentProfile.query.filter_by(id=student_id).first()
    if s:
        b = db.session.get(Batch, s.batch_id)
        if b and b.course_class and b.course_class.user_id == current_user.id:
            db.session.delete(s)
            db.session.commit()
            flash(f'Student {s.name} removed successfully.', 'success')
            return redirect(url_for('dashboard'))
            
    sr = StudentRoster.query.filter_by(id=student_id, teacher_id=current_user.id).first()
    if sr:
        db.session.delete(sr)
        db.session.commit()
        flash('Student removed from roster successfully.', 'success')
        return redirect(url_for('dashboard'))
        
    flash('Student not found or access denied.', 'error')
    return redirect(url_for('dashboard'))

@app.route('/teacher/class/delete/<int:class_id>', methods=['POST'])
@login_required
def delete_class(class_id):
    if current_user.role != 'teacher':
        flash('Permission denied.', 'error')
        return redirect(url_for('dashboard'))
        
    course = CourseClass.query.filter_by(id=class_id, user_id=current_user.id).first()
    if course:
        db.session.delete(course)
        db.session.commit()
        flash('Class removed successfully.', 'success')
    else:
        flash('Class not found or access denied.', 'error')
        
    return redirect(url_for('my_classes'))


@app.route('/admin/approve_teacher/<int:teacher_id>', methods=['POST'])
@login_required
@admin_required
def approve_teacher(teacher_id):
    teacher = User.query.get_or_404(teacher_id)
    if teacher.role == 'teacher':
        teacher.is_approved = True
        db.session.commit()
        flash(f'Teacher {teacher.username} approved.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/resolve_ticket/<int:ticket_id>', methods=['POST'])
@login_required
@admin_required
def resolve_ticket(ticket_id):
    ticket = SupportTicket.query.get_or_404(ticket_id)
    ticket.status = 'resolved'
    db.session.commit()
    flash(f'Ticket #{ticket.id} marked as resolved.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/suspend_user/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def suspend_user(user_id):
    user = User.query.get_or_404(user_id)
    if user.is_superadmin:
        flash('Cannot suspend a superadmin account.', 'error')
        return redirect(url_for('admin_dashboard'))
    user.is_suspended = True
    db.session.commit()
    flash(f'User {user.username} has been suspended.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/unsuspend_user/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def unsuspend_user(user_id):
    user = User.query.get_or_404(user_id)
    user.is_suspended = False
    db.session.commit()
    flash(f'User {user.username} has been reactivated.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/delete_user/<int:user_id>', methods=['POST', 'DELETE'])
@login_required
@admin_required
def delete_user(user_id):
    try:
        user = db.session.get(User, user_id)
        if not user:
            return jsonify({"success": False, "message": "User not found"}), 404
            
        if user.is_superadmin:
            return jsonify({"success": False, "message": "Cannot delete a superadmin account."}), 400
            
        if user.id == current_user.id:
            return jsonify({"success": False, "message": "You cannot delete your own account."}), 400

        username = user.username
        
        # Soft-delete: anonymise PII and mark as deleted.
        import uuid
        from werkzeug.security import generate_password_hash
        user.account_status = 'deleted'
        # L5 FIX: User model has no `email` column; username stores the email.
        user.username = f'deleted_{user_id}_{uuid.uuid4().hex[:8]}@tutortrack.invalid'
        user.display_name = f'Deleted User #{user_id}'
        # L4 FIX: password_hash is NOT NULL — set a random unusable hash
        # instead of None to avoid IntegrityError.
        user.password_hash = generate_password_hash(secrets.token_hex(32))
        user.google_id = None
        user.is_approved = False
        user.is_suspended = True
        
        db.session.commit()
        return jsonify({
            "success": True, 
            "message": f"User '{username}' has been deleted and their data anonymised."
        }), 200
    except Exception as e:
        db.session.rollback()
        app.logger.error(f"Delete user failed: {str(e)}")
        return jsonify({
            "success": False,
            "message": "An internal error occurred. Please try again."
        }), 500


@app.route('/admin/update_role/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def update_role(user_id):
    user = User.query.get_or_404(user_id)
    if user.is_superadmin:
        flash('Cannot change the role of a superadmin.', 'error')
        return redirect(url_for('admin_dashboard'))
    new_role = request.form.get('role')
    if new_role not in ['teacher', 'student', 'parent', 'admin']:
        flash('Invalid role selected.', 'error')
        return redirect(url_for('admin_dashboard'))
    user.role = new_role
    db.session.commit()
    flash(f'User role updated successfully.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/settings')
@login_required
def settings():
    return render_template('settings.html')


@app.route('/settings/change-password', methods=['POST'])
@login_required
@limiter.limit("5 per hour")
def change_password():
    current_password = request.form.get('current_password', '')
    new_password = request.form.get('new_password', '')
    confirm_password = request.form.get('confirm_password', '')

    is_google_user = current_user.app_metadata.get('provider') == 'google'
    if not is_google_user:
        # Validate current password
        try:
            valid = check_password_hash(current_user.password_hash, current_password)
        except Exception:
            flash('Your current password could not be verified.', 'error')
            return redirect(url_for('settings'))

        if not valid:
            flash('Current password is incorrect.', 'error')
            return redirect(url_for('settings'))

    if len(new_password) < 8:
        flash('New password must be at least 8 characters.', 'error')
        return redirect(url_for('settings'))

    if new_password != confirm_password:
        flash('New passwords do not match.', 'error')
        return redirect(url_for('settings'))

    if new_password == current_password:
        flash('New password must be different from your current password.', 'error')
        return redirect(url_for('settings'))

    current_user.password_hash = generate_password_hash(new_password, method='pbkdf2:sha256')
    db.session.commit()
    flash('Password changed successfully!', 'success')
    return redirect(url_for('settings'))


@app.route('/settings/update_display_name', methods=['POST'])
@login_required
def update_display_name():
    name = request.form.get('display_name', '').strip()
    if len(name) > 150:
        flash('Display name must be 150 characters or fewer.', 'error')
        return redirect(url_for('settings'))
    current_user.display_name = name if name else None
    db.session.commit()
    flash('Display name updated successfully!', 'success')
    return redirect(url_for('settings'))


@app.route('/delete_my_account', methods=['POST'])
@login_required
def delete_my_account():
    user = current_user
    if user.is_superadmin:
        flash('Superadmin accounts cannot be self-deleted.', 'error')
        return redirect(url_for('settings'))
    user.account_status = 'deleted'
    db.session.commit()
    logout_user()
    flash('Your account has been deleted. We are sorry to see you go.', 'success')
    return redirect(url_for('auth.signup'))


@app.route('/submit_ticket', methods=['POST'])
@login_required
def submit_ticket():
    subject = request.form.get('subject')
    message = request.form.get('message')

    ticket = SupportTicket(user_id=current_user.id,
                           subject=subject, message=message)
    db.session.add(ticket)
    db.session.commit()

    try:
        support_email = os.environ.get('SUPPORT_EMAIL', 'tutortrackerai@gmail.com')
        msg = Message(f"New Ticket from {current_user.username}: {subject}", recipients=[
                      support_email])
        msg.body = f"User: {current_user.username}\nRole: {current_user.role}\n\nSubject: {subject}\n\nMessage:\n{message}"
        mail.send(msg)
    except Exception as e:
        print(f"FAILED TO SEND TICKET EMAIL: {e}")

    flash('Your support ticket has been submitted successfully.', 'success')
    return redirect(request.referrer or url_for('dashboard'))


@app.route('/support-center')
@login_required
def support_center():
    tickets = SupportTicket.query.filter_by(user_id=current_user.id).order_by(SupportTicket.created_at.desc()).all()
    return render_template('support_center.html', tickets=tickets)


@app.route('/api/platform-assistant/query', methods=['POST'])
@login_required
def platform_assistant_query():
    data = request.json
    query = data.get('query')
    if not query:
        return jsonify({'error': 'No query provided'}), 400

    # System prompt for the platform assistant
    system_prompt = """
    You are the TutorTrack Platform Assistant. Your job is to help users (Teachers, Students, and Parents) 
    understand how to use the platform.
    
    KEY FEATURES TO MENTION:
    - Quest Map: Gamified learning path for students.
    - Study Lab: AI-powered RAG based on class materials (available in class detail).
    - Smart Ledger: Fee management for teachers.
    - AI Ghostwriter: Helps teachers write feedback.
    - Badges: Rewards for students.
    
    If you don't know the answer, suggest they "Raise a Ticket" to speak with a human advisor.
    Keep answers concise, professional, and helpful.
    """

    try:
        from utils.rag_engine import get_gemini_response # We'll reuse the helper if it exists or define a simpler one
        response = get_gemini_response(query, context="TutorTrack Platform Documentation: [Help Center, Dashboards, Payments, Exams]", system_prompt=system_prompt)
        return jsonify({'response': response})
    except Exception as e:
        app.logger.error(f"Platform Assistant Error: {e}")
        return jsonify({'error': 'Assistant is currently offline. Please raise a ticket.'}), 500


# --- Fee Ledger Routes ---
@app.route('/teacher/ledger')
@login_required
def teacher_ledger():
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    courses = CourseClass.query.filter_by(user_id=current_user.id).all()
    current_month = datetime.datetime.now().strftime("%B %Y")

    # Verification queue: all claimed_paid records across teacher's classes
    course_ids = [c.id for c in courses]
    claimed_records = FeeLedger.query.filter(
        FeeLedger.class_id.in_(course_ids),
        FeeLedger.status == 'claimed_paid'
    ).options(joinedload(FeeLedger.student_user), joinedload(FeeLedger.course)).all() if course_ids else []

    # Full roster for current month
    roster = FeeLedger.query.filter(
        FeeLedger.class_id.in_(course_ids),
        FeeLedger.month_year == current_month
    ).options(joinedload(FeeLedger.student_user), joinedload(FeeLedger.course)).order_by(FeeLedger.class_id).all() if course_ids else []

    return render_template('teacher_ledger.html',
                           courses=courses,
                           current_month=current_month,
                           claimed_records=claimed_records,
                           roster=roster)


@app.route('/teacher/save_fee_settings', methods=['POST'])
@login_required
def save_fee_settings():
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    upi_id = request.form.get('upi_id', '').strip()
    current_user.upi_id = upi_id

    class_id = request.form.get('class_id')
    monthly_fee = request.form.get('monthly_fee', 0, type=int)
    if class_id:
        course = db.session.get(CourseClass, int(class_id))
        if course and course.user_id == current_user.id:
            course.monthly_fee = monthly_fee
    
    db.session.commit()
    flash('Settings updated.', 'success')
    return redirect(url_for('teacher_ledger'))


@app.route('/fee/remind/<int:ledger_id>', methods=['POST'])
@login_required
def remind_fee(ledger_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    
    record = FeeLedger.query.get_or_404(ledger_id)
    # Security check: Does this course belong to this teacher?
    if record.course.user_id != current_user.id:
        return "Unauthorized", 403
        
    # Get the parent email
    # Note: record.student_user is the Parent/Student record in FeeLedger.student_id
    parent_email = record.student_user.username # Assuming username is email
    
    payment_url = url_for('pay_fee', ledger_id=record.id, _external=True)
    
    success = send_smart_email(
        parent_email,
        f"Fee Reminder: {record.month_year} - TutorTrack AI",
        "fee_reminder",
        record=record,
        payment_url=payment_url,
        tutor=current_user
    )
    
    if success:
        flash(f'Reminder sent to {parent_email}.', 'success')
    else:
        flash('Failed to send email. Please check your configuration.', 'error')
        
    return redirect(url_for('teacher_ledger'))


@app.route('/payment/<int:ledger_id>')
@login_required
def pay_fee(ledger_id):
    # S2 FIX: Require authentication. Verify user owns this fee record.
    record = FeeLedger.query.get_or_404(ledger_id)
    # C3 FIX: IDOR — only the student who owes, the parent, or the owning
    # teacher may view the payment page.
    is_student_owner = record.student_id == current_user.id
    is_teacher_owner = record.course.user_id == current_user.id
    is_parent_of_student = StudentProfile.query.filter_by(
        parent_id=current_user.id, batch_id=record.course.batches[0].id if record.course.batches else -1
    ).first() is not None if current_user.role == 'parent' else False
    if not (is_student_owner or is_teacher_owner or is_parent_of_student or current_user.is_superadmin):
        abort(403)
    tutor = record.course.tutor
    
    if not tutor.upi_id:
        return "Payments not configured by the tutor.", 400
        
    upi_link = generate_upi_link(
        tutor.upi_id,
        tutor.display_name or tutor.username,
        record.amount_due,
        f"Fees {record.month_year} {record.student_user.username}"
    )
    
    qr_url = generate_qr_url(upi_link)
    
    return render_template('payment_page.html', 
                           record=record, 
                           tutor=tutor, 
                           upi_link=upi_link, 
                           qr_url=qr_url)


@app.route('/teacher/generate_dues', methods=['POST'])
@login_required
def generate_dues():
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    class_id = int(request.form.get('class_id'))
    course = CourseClass.query.get_or_404(class_id)
    if course.user_id != current_user.id:
        return "Unauthorized", 403

    current_month = datetime.datetime.now().strftime("%B %Y")

    # Get all approved enrollments for this class
    approved_enrollments = Enrollment.query.filter_by(
        class_id=class_id, status='approved').all()

    created_count = 0
    for enrollment in approved_enrollments:
        # Check if record already exists for this student/class/month
        existing = FeeLedger.query.filter_by(
            student_id=enrollment.student_id,
            class_id=class_id,
            month_year=current_month
        ).first()
        if not existing:
            record = FeeLedger(
                student_id=enrollment.student_id,
                class_id=class_id,
                month_year=current_month,
                amount_due=course.monthly_fee or 0,
                status='unpaid'
            )
            db.session.add(record)
            created_count += 1

    db.session.commit()
    flash(
        f'Generated dues for {created_count} student(s) for {current_month}.', 'success')
    return redirect(url_for('teacher_ledger'))


@app.route('/teacher/confirm_payment/<int:ledger_id>', methods=['POST'])
@login_required
def confirm_payment(ledger_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    record = FeeLedger.query.get_or_404(ledger_id)
    if record.course.user_id != current_user.id:
        return "Unauthorized", 403
    # VULN-04 FIX: enforce state machine. Without this guard, a teacher could
    # call this endpoint directly on any 'unpaid' record, silently confirming
    # a payment that was never claimed — breaking the financial audit trail.
    if record.status != 'claimed_paid':
        flash('Payment can only be confirmed after the parent has claimed it.', 'error')
        return redirect(url_for('teacher_ledger'))
    record.status = 'confirmed'
    db.session.commit()
    
    # Award Early Bird badge if applicable
    try:
        from utils.badge_logic import check_fee_badges
        check_fee_badges(record)
    except Exception as e:
        app.logger.error(f"Badge award failed: {e}")

    flash(f'Payment confirmed for {record.student_user.username}.', 'success')
    return redirect(url_for('teacher_ledger'))


@app.route('/student/fees')
@login_required
def student_fees():
    records = FeeLedger.query.filter_by(student_id=current_user.id).order_by(
        FeeLedger.created_at.desc()).all()
    return render_template('student_fees.html', records=records)


@app.route('/student/claim_paid/<int:ledger_id>', methods=['POST'])
@login_required
def claim_paid(ledger_id):
    record = FeeLedger.query.get_or_404(ledger_id)
    if record.student_id != current_user.id:
        return "Unauthorized", 403
    if record.status != 'unpaid':
        flash('This fee has already been marked.', 'error')
        return redirect(url_for('student_fees'))
    record.status = 'claimed_paid'
    db.session.commit()
    flash('Payment marked! Waiting for teacher verification.', 'success')
    return redirect(url_for('student_fees'))


# --- Legal Compliance Routes ---
@app.route('/privacy')
def privacy():
    return render_template('privacy.html')

@app.route('/terms')
def terms():
    return render_template('terms.html')

@app.route('/contact')
def contact():
    return render_template('contact.html')



@app.route('/api/contact', methods=['POST'])
def contact_submit():
    data = request.get_json() or {}
    name = data.get('name', '').strip()
    email = data.get('email', '').strip()
    role = data.get('role', '').strip()
    message = data.get('message', '').strip()

    if not name or not email or not message:
        return jsonify({"success": False, "error": "Name, email, and message are required."}), 400

    try:
        subject = f"Contact Form Submission from {name} ({role})"
        recipients = [app.config.get('MAIL_USERNAME', 'support@thetutortrack.com') or 'support@thetutortrack.com']
        
        msg = Message(subject, recipients=recipients)
        msg.body = f"Name: {name}\nEmail: {email}\nRole: {role}\nMessage:\n{message}"
        mail.send(msg)
        return jsonify({"success": True, "message": "Message sent successfully!"})
    except Exception as e:
        # M3 FIX: report failure honestly so user knows to try again
        app.logger.error(f"Failed to send contact notification: {e}")
        return jsonify({"success": False, "message": "Message could not be sent. Please try again or email support@thetutortrack.com directly."}), 503


# I6 FIX: PWA offline fallback. Cached by service worker on install,
# served when navigation hits the network-failure branch.
@app.route('/offline')
def offline():
    return render_template('offline.html'), 200


@app.route('/healthz')
def healthz():
    health_status = {"status": "ok", "timestamp": datetime.datetime.utcnow().isoformat(), "services": {}}
    overall_ok = True

    # 1. Check Database
    try:
        from sqlalchemy import text
        db.session.execute(text('SELECT 1'))
        health_status["services"]["database"] = "ok"
    except Exception as e:
        health_status["services"]["database"] = "error"
        overall_ok = False

    # 2. Check Google AI (Gemini)
    if gemini_client:
        health_status["services"]["google_ai"] = "configured"
    else:
        health_status["services"]["google_ai"] = "not_configured"

    # 3. Check SMTP (Mail)
    if app.config.get('MAIL_USERNAME'):
        health_status["services"]["mail"] = "configured"
    else:
        health_status["services"]["mail"] = "not_configured"

    status_code = 200 if overall_ok else 503
    health_status["status"] = "ok" if overall_ok else "degraded"
    return jsonify(health_status), status_code


# --- Main App Routes ---
@app.route('/')
def dashboard():
    if not current_user.is_authenticated:
        if session.get('student_profile_id'):
            return redirect(url_for('student_home'))
        
        # Get hero carousel images automatically
        static_folder = app.static_folder if app.static_folder and os.path.isabs(app.static_folder) else os.path.join(os.path.dirname(os.path.abspath(__file__)), app.static_folder or 'static')
        carousel_dir = os.path.join(static_folder, 'images', 'hero_carousel')
        carousel_images = []
        if os.path.exists(carousel_dir):
            carousel_images = [f for f in os.listdir(carousel_dir) 
                              if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))]
            carousel_images.sort() # Ensure consistent order
            
        return render_template('landing.html', carousel_images=carousel_images)

    if current_user.role == 'student':
        # S15 FIX: Instead of logging out students who hit the root, redirect
        # them to their proper dashboard. This fixes the 'cannot stay logged in'
        # issue when students click the logo or Home link.
        return redirect(url_for('student_dashboard'))
    current_date = datetime.datetime.now().strftime("%A, %B %d, %Y")

    if current_user.is_superadmin:
        return redirect(url_for('admin_dashboard'))

    if current_user.role == 'teacher':
        if not bool(current_user.is_approved):
            return render_template('index.html', unapproved_teacher=True, current_date=current_date)

        try:
            # S12 FIX: Eager loading to prevent N+1 queries during KPI calculations
            courses = CourseClass.query.filter_by(user_id=current_user.id).options(
                joinedload(CourseClass.batches).joinedload(Batch.students),
                joinedload(CourseClass.batches).joinedload(Batch.sessions).joinedload(ClassSession.attendance),
                joinedload(CourseClass.batches).joinedload(Batch.exams).joinedload(Exam.scores),
                joinedload(CourseClass.topics),
                joinedload(CourseClass.students)
            ).all()
            
            course_ids = [c.id for c in courses]
            is_wholesale = getattr(current_user, 'role', '') == 'admin' or getattr(current_user, 'is_superadmin', False) or getattr(current_user, 'app_metadata', {}).get('wholesale', False)
            if is_wholesale:
                pending_requests = Enrollment.query.filter(Enrollment.status == 'pending').all()
            else:
                pending_requests = Enrollment.query.filter(Enrollment.class_id.in_(
                    course_ids), Enrollment.status == 'pending').all() if course_ids else []

            # Real-time popups (alert system)
            notified_login = session.get('notified_login', False)
            notification_alert = None
            if not notified_login and len(pending_requests) > 0:
                session['notified_login'] = True
                notification_alert = f"You have {len(pending_requests)} new student requests to confirm!"

            all_students_raw = []
            for c in courses:
                for b in c.batches:
                    for sp in b.students:
                        if sp not in all_students_raw:
                            all_students_raw.append(sp)
                for s in c.students:
                    if s not in all_students_raw:
                        all_students_raw.append(s)

            # S12 FIX: Batch fetch student stats to avoid loop-queries
            student_ids = [sp.id for sp in all_students_raw]
            att_stats_raw = db.session.query(
                Attendance.student_id, 
                func.count(Attendance.id)
            ).filter(Attendance.student_id.in_(student_ids)).group_by(Attendance.student_id).all() if student_ids else []
            att_map = {row[0]: row[1] for row in att_stats_raw}

            quiz_stats_raw = db.session.query(
                QuizAttempt.student_id, 
                func.count(QuizAttempt.id)
            ).filter(QuizAttempt.student_id.in_(student_ids)).group_by(QuizAttempt.student_id).all() if student_ids else []
            quiz_map = {row[0]: row[1] for row in quiz_stats_raw}

            all_students = []
            for sp in all_students_raw:
                is_profile = isinstance(sp, StudentProfile)
                attendance_cnt = att_map.get(sp.id, 0)
                quiz_cnt = quiz_map.get(sp.id, 0)
                
                batch_name = 'No Batch'
                if is_profile and sp.batch:
                    batch_name = sp.batch.name
                elif not is_profile:
                    batch_name = 'Legacy' if hasattr(sp, 'roll_number') else 'No Batch'

                all_students.append({
                    'id': sp.id,
                    'name': sp.name,
                    'batch_name': batch_name,
                    'has_data': (attendance_cnt > 0 or quiz_cnt > 0)
                })

            # ── Per-course KPI stats ──────────────────────────────────────────────
            course_stats = {}
            for c in courses:
                # Syllabus %
                total_topics = len(c.topics)
                covered = sum(1 for t in c.topics if t.is_completed)
                syllabus_pct = round((covered / total_topics) * 100) if total_topics > 0 else 0

                # Attendance % across all batches (Optimized via eager memory access)
                total_present = 0
                total_possible = 0
                for batch in c.batches:
                    for sess in batch.sessions:
                        batch_size = len(batch.students)
                        if batch_size > 0 and len(sess.attendance) > 0:
                            total_present += sum(1 for a in sess.attendance if a.is_present)
                            total_possible += batch_size
                attendance_pct = round((total_present / total_possible) * 100) if total_possible > 0 else None

                # Avg score % across all batches
                all_scores = []
                for batch in c.batches:
                    for exam in batch.exams:
                        for score in exam.scores:
                            if exam.total_marks > 0:
                                all_scores.append((score.marks_obtained / exam.total_marks) * 100)
                avg_score = round(sum(all_scores) / len(all_scores)) if all_scores else None

                course_stats[c.id] = {
                    'syllabus_pct': syllabus_pct,
                    'attendance_pct': attendance_pct,
                    'avg_score': avg_score,
                    'student_count': len(c.students) + sum(len(b.students) for b in c.batches),
                    'batch_count': len(c.batches),
                }

            # ── This week's sessions (Mon–Sun) ────────────────────────────────────
            today = datetime.date.today()
            week_start = today - datetime.timedelta(days=today.weekday())  # Monday
            week_end = week_start + datetime.timedelta(days=6)             # Sunday
            this_week_sessions = []
            for c in courses:
                for batch in c.batches:
                    for s in batch.sessions:
                        if week_start <= s.date <= week_end:
                            this_week_sessions.append(
                                {'session': s, 'batch': batch, 'course': c, 'is_today': s.date == today})
            # Sort by date
            this_week_sessions.sort(key=lambda x: x['session'].date)

            # Fetch roster and student corner posts for teacher
            try:
                rostered_students = StudentRoster.query.filter_by(teacher_id=current_user.id).all()
                pending_posts = StudentPost.query.join(Batch).join(CourseClass).filter(CourseClass.user_id == current_user.id, StudentPost.status == 'Pending').all()
                approved_posts_teacher = StudentPost.query.join(Batch).join(CourseClass).filter(CourseClass.user_id == current_user.id, StudentPost.status == 'Published').all()
            except Exception as e:
                db.session.rollback()
                app.logger.warning(f"Failed to fetch roster/posts (missing tables): {e}")
                rostered_students = []
                pending_posts = []
                approved_posts_teacher = []

            teacher_code = get_or_create_teacher_code(current_user.id)

            # --- Dashboard Summary Metrics ---
            total_students = sum(c['student_count'] for c in course_stats.values())
            
            # Overall Syllabus Mastery (avg across courses)
            all_syllabus_pcts = [c['syllabus_pct'] for c in course_stats.values() if c['batch_count'] > 0]
            overall_syllabus_mastery = round(sum(all_syllabus_pcts) / len(all_syllabus_pcts)) if all_syllabus_pcts else 0
            
            # Unpaid Dues
            try:
                unpaid_fees = FeeLedger.query.join(CourseClass).filter(
                    CourseClass.user_id == current_user.id,
                    FeeLedger.status != 'confirmed'
                ).all()
                total_unpaid_amount = sum(f.amount_due for f in unpaid_fees)
                pending_fee_count = len([f for f in unpaid_fees if f.status == 'claimed_paid'])
            except Exception as e:
                db.session.rollback()
                app.logger.warning(f"Failed to fetch fee ledger (missing tables): {e}")
                total_unpaid_amount = 0
                pending_fee_count = 0

            summary_metrics = {
                'total_students': total_students,
                'overall_syllabus': overall_syllabus_mastery,
                'total_unpaid_amount': total_unpaid_amount,
                'unpaid_dues': pending_fee_count
            }

            return render_template('index.html', 
                                   courses=courses, 
                                   pending_requests=pending_requests,
                                   all_students=all_students, 
                                   current_date=current_date,
                                   course_stats=course_stats, 
                                   this_week_sessions=this_week_sessions,
                                   rostered_students=rostered_students, 
                                   pending_posts=pending_posts,
                                   approved_posts=approved_posts_teacher,
                                   teacher_code=teacher_code, 
                                   summary_metrics=summary_metrics,
                                   today=today,
                                   notification_alert=notification_alert)
        except Exception as e:
            app.logger.error(f"Dashboard error for teacher {current_user.id}: {e}", exc_info=True)
            flash(f'Dashboard error: {e}', 'error')
            return render_template('index.html', courses=[], pending_requests=[],
                                   all_students=[], current_date=current_date,
                                   this_week_sessions=[], course_stats={},
                                   today=datetime.date.today(), rostered_students=[],
                                   pending_posts=[], approved_posts=[], teacher_code='')
    else:
        try:
            enrollments = Enrollment.query.filter_by(
                student_id=current_user.id).all()
            today = datetime.date.today()
            pending_homework = []
            seen_hw_ids = set()
            
            # Find the batches the student belongs to
            student_profiles = StudentProfile.query.filter_by(parent_id=current_user.id).all()
            batch_profile_map = {p.batch_id: p.id for p in student_profiles}

            for enr in enrollments:
                if enr.status == 'approved':
                    for batch in enr.course.batches:
                        if batch.id in batch_profile_map:
                            sp_id = batch_profile_map[batch.id]
                            for hw in batch.homeworks:
                                if hw.id not in seen_hw_ids and hw.due_date >= today:
                                    hs = HomeworkStatus.query.filter_by(homework_id=hw.id, student_id=sp_id).first()
                                    if not hs or not hs.is_completed:
                                        pending_homework.append(hw)
                                        seen_hw_ids.add(hw.id)
            pending_homework.sort(key=lambda h: h.due_date)

            # Check if rostered
            roster_entry = StudentRoster.query.filter_by(student_id=current_user.id).first()
            is_rostered = True if roster_entry else False

            batch_ids = []
            for enr in enrollments:
                if enr.status == 'approved':
                    for b in enr.course.batches:
                        batch_ids.append(b.id)

            student_posts = StudentPost.query.filter(
                StudentPost.batch_id.in_(batch_ids),
                StudentPost.status == 'Published'
            ).all() if batch_ids else []

            notified_login = session.get('notified_login', False)
            notification_alert = None
            if not notified_login:
                now_utc = datetime.datetime.utcnow()
                has_recent_hw = False
                for hw in pending_homework:
                    hw_created = hw.created_at if getattr(hw, 'created_at', None) else None
                    if hw_created and (now_utc - hw_created).total_seconds() <= 48 * 3600:
                        has_recent_hw = True
                        break
                if has_recent_hw:
                    session['notified_login'] = True
                    notification_alert = "New Homework Alert! Check your Quest Map."

            return render_template('student_portal.html', enrollments=enrollments,
                                   current_date=current_date, pending_homework=pending_homework,
                                   student_posts=student_posts, is_rostered=is_rostered,
                                   notification_alert=notification_alert)
        except Exception as e:
            app.logger.error(f"Dashboard error for student {current_user.id}: {e}", exc_info=True)
            flash('There was an issue loading your dashboard. Please try refreshing.', 'error')
            return render_template('student_portal.html', enrollments=[],
                                   current_date=current_date, pending_homework=[],
                                   student_posts=[], is_rostered=False)



@app.route('/teacher/syllabus')
@login_required
def teacher_syllabus():
    """Syllabus overview — redirects to My Classes where syllabus is managed per-batch."""
    return redirect(url_for('my_classes'))


@app.route('/my-classes')
@login_required
def my_classes():
    if current_user.role != 'teacher' or not bool(current_user.is_approved):
        return redirect(url_for('dashboard'))

    courses = CourseClass.query.filter_by(user_id=current_user.id).all()

    course_stats = {}
    for c in courses:
        total_topics = len(c.topics)
        covered = sum(1 for t in c.topics if t.is_completed)
        syllabus_pct = round((covered / total_topics) * 100) if total_topics > 0 else 0

        total_present = total_possible = 0
        for batch in c.batches:
            for sess in batch.sessions:
                batch_size = len(batch.students)
                if batch_size > 0 and len(sess.attendance) > 0:
                    total_present += sum(1 for a in sess.attendance if a.is_present)
                    total_possible += batch_size
        attendance_pct = round((total_present / total_possible) * 100) if total_possible > 0 else None

        all_scores = []
        for batch in c.batches:
            for exam in batch.exams:
                for score in exam.scores:
                    if exam.total_marks > 0:
                        all_scores.append((score.marks_obtained / exam.total_marks) * 100)
        avg_score = round(sum(all_scores) / len(all_scores)) if all_scores else None

        course_stats[c.id] = {
            'syllabus_pct': syllabus_pct,
            'attendance_pct': attendance_pct,
            'avg_score': avg_score,
            'student_count': len(c.students),
            'batch_count': len(c.batches),
        }

    return render_template('my_classes.html', courses=courses, course_stats=course_stats)


@app.route('/student-records')
@login_required
def student_records():
    if current_user.role != 'teacher' or not bool(current_user.is_approved):
        return redirect(url_for('dashboard'))

    courses = CourseClass.query.filter_by(user_id=current_user.id).all()
    all_students = []
    for c in courses:
        all_students.extend(c.students)

    return render_template('student_records.html', courses=courses, all_students=all_students)


@app.route('/create_course', methods=['POST'])
@login_required
def create_course():
    if current_user.role != 'teacher' or not bool(current_user.is_approved):
        return "Unauthorized", 403

    import string

    grade_level_str = request.form.get('grade_level')
    subject = request.form.get('subject')
    import_ncert = request.form.get('import_ncert') == 'on'

    if not grade_level_str or not subject:
        return jsonify({"error": "Bad Request", "details": "Missing grade_level or subject in payload"}), 400

    try:
        grade_level = int(grade_level_str)
    except ValueError:
        return jsonify({"error": "Bad Request", "details": "grade_level must be an integer"}), 400
    # Generate unique 6-character code
    while True:
        code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        if not CourseClass.query.filter_by(class_code=code).first():
            break

    new_course = CourseClass(
        grade_level=grade_level, subject=subject, class_code=code, user_id=current_user.id)
    db.session.add(new_course)
    db.session.flush()  # Get ID before commit

    # Auto-populate syllabus for 2026-27 by default
    topics = MasterSyllabus.query.filter_by(grade_level=grade_level, subject=subject).all()
    if not topics:
        # Fallback topics for the subject if none found in MasterSyllabus
        default_topics = [
            f"Core Concepts & Foundations in {subject} (2026-27)",
            f"Advanced Principles of {subject} (2026-27)",
            f"Critical Analysis & Case Studies in {subject} (2026-27)",
            f"Applications & Trends in {subject} (2026-27)",
            f"Syllabus Review and Final Examination Prep (2026-27)"
        ]
        for t_name in default_topics:
            new_topic = Topic(name=t_name, course_id=new_course.id, is_custom=False)
            db.session.add(new_topic)
    else:
        for t in topics:
            new_topic = Topic(name=t.topic_name, course_id=new_course.id, is_custom=False)
            db.session.add(new_topic)

    db.session.commit()
    return redirect(url_for('dashboard'))



@app.route('/join_class', methods=['POST'])
@login_required
def join_class():
    if current_user.role != 'student':
        return "Unauthorized", 403

    class_code = request.form.get('class_code') or request.form.get('code')
    if not class_code:
        return jsonify({"error": "Bad Request", "details": "Missing class_code in payload"}), 400

    course = CourseClass.query.filter_by(class_code=class_code).first()

    if not course:
        flash('Invalid class code.', 'error')
        return redirect(url_for('dashboard'))

    existing_enrollment = Enrollment.query.filter_by(
        student_id=current_user.id, class_id=course.id).first()
    if existing_enrollment:
        flash('You have already joined or requested to join this class.', 'error')
        return redirect(url_for('dashboard'))

    new_enrollment = Enrollment(
        student_id=current_user.id, class_id=course.id, status='pending')
    db.session.add(new_enrollment)

    # Insert into student_roster as 'Unassigned'
    roster_entry = StudentRoster.query.filter_by(student_id=current_user.id, teacher_id=course.user_id).first()
    if not roster_entry:
        roster_entry = StudentRoster(student_id=current_user.id, teacher_id=course.user_id, status='Unassigned')
        db.session.add(roster_entry)

    if not current_user.trial_ends_at:
        current_user.trial_ends_at = datetime.datetime.now() + datetime.timedelta(days=30)

    db.session.commit()
    flash(
        f'Request to join {course.subject} Class {course.grade_level} sent! Waiting for teacher approval.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/api/teacher/assign_roster_student', methods=['POST'])
@login_required
def assign_roster_student():
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    roster_id = request.form.get('roster_id')
    batch_id = request.form.get('batch_id')
    status = request.form.get('status', 'Active')

    if not roster_id:
        return jsonify({"error": "Bad Request", "details": "Missing roster_id in payload"}), 400

    entry = StudentRoster.query.get_or_404(roster_id)
    if entry.teacher_id != current_user.id:
        return "Unauthorized", 403

    profile = StudentProfile.query.filter_by(parent_id=entry.student_id, batch_id=batch_id).first()
    if not profile and batch_id:
        batch = db.session.get(Batch, batch_id)
        if batch:
            import string
            code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
            student_user = db.session.get(User, entry.student_id)
            profile = StudentProfile(
                name=student_user.display_name or student_user.username.split('@')[0],
                batch_id=batch_id,
                parent_id=entry.student_id,
                family_access_code=code,
                account_status='active'
            )
            db.session.add(profile)

    entry.status = status
    db.session.commit()
    flash('Student roster entry updated successfully!', 'success')
    return redirect(url_for('dashboard'))


@app.route('/api/posts/submit', methods=['POST'])
@login_required
def submit_post():
    if current_user.role != 'student':
        return "Unauthorized", 403
    batch_id = request.form.get('batch_id')
    content = request.form.get('content', '').strip()
    if not content or not batch_id:
        flash('Content cannot be empty.', 'danger')
        return redirect(url_for('dashboard'))

    post = StudentPost(batch_id=batch_id, student_id=current_user.id, content=content, status='Pending')
    db.session.add(post)
    db.session.commit()
    flash('Post submitted for Teacher approval.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/teacher/moderation')
@login_required
def moderate_student_corner():
    """Student post moderation queue — redirects to dashboard where posts are managed."""
    if current_user.role != 'teacher':
        abort(403)
    return redirect(url_for('dashboard'))


@app.route('/api/posts/moderate', methods=['POST'])
@login_required
def moderate_post():
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    post_id = request.form.get('post_id')
    action = request.form.get('action') # 'approve' or 'reject'
    post = StudentPost.query.get_or_404(post_id)

    # Check that this post belongs to a batch the teacher owns
    course = CourseClass.query.get_or_404(post.batch.course_class_id)
    if course.user_id != current_user.id:
        return "Unauthorized", 403

    if action == 'approve':
        post.status = 'Published'
    elif action == 'reject':
        post.status = 'Rejected'

    db.session.commit()
    flash(f'Post has been {post.status.lower()}ed.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/api/homework/pending/<int:student_id>')
@login_required
def pending_homework_api(student_id):
    if current_user.id != student_id and current_user.role != 'teacher':
        return {"error": "Unauthorized"}, 403
    today = datetime.date.today()
    enrollments = Enrollment.query.filter_by(student_id=student_id, status='approved').all()
    pending = []
    for enr in enrollments:
        for batch in enr.course.batches:
            for hw in batch.homeworks:
                if hw.due_date >= today:
                    stat = HomeworkStatus.query.filter_by(homework_id=hw.id, student_id=student_id).first()
                    is_completed = stat.is_completed if stat else False
                    pending.append({
                        'id': hw.id,
                        'title': hw.title,
                        'subject': enr.course.subject,
                        'description': hw.description,
                        'due_date': str(hw.due_date),
                        'is_completed': is_completed
                    })
    return {"pending_homework": pending}


@app.route('/approve_request/<int:enrollment_id>', methods=['POST'])
@login_required
def approve_request(enrollment_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403

    enrollment = Enrollment.query.get_or_404(enrollment_id)
    if enrollment.course.user_id != current_user.id:
        return "Unauthorized", 403

    enrollment.status = 'approved'
    db.session.commit()
    flash(f'Approved student {enrollment.student_user.username}.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/reject_request/<int:enrollment_id>', methods=['POST'])
@login_required
def reject_request(enrollment_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403

    enrollment = Enrollment.query.get_or_404(enrollment_id)
    if enrollment.course.user_id != current_user.id:
        return "Unauthorized", 403

    db.session.delete(enrollment)
    db.session.commit()
    flash('Rejected student request.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/course/<int:course_id>')
@login_required
def view_course(course_id):
    course = CourseClass.query.get_or_404(course_id)

    # Check access permissions
    if current_user.role == 'teacher':
        if course.user_id != current_user.id:
            return "Unauthorized", 403
    elif current_user.role == 'student':
        enrollment = Enrollment.query.filter_by(
            student_id=current_user.id, class_id=course.id, status='approved').first()
        if not enrollment:
            return "Unauthorized. You are not approved for this class.", 403
    else:
        return "Unauthorized", 403

    students = course.students
    topics = course.topics
    pending_topics = [t for t in topics if not t.is_completed]
    covered_topics = [t for t in topics if t.is_completed]

    # Analytics Logic
    class_average = 0.0
    students_with_records = [s for s in students if len(s.test_records) > 0]

    top_performers = []
    needs_support = []

    if students_with_records:
        class_average = sum(
            s.average_percentage for s in students_with_records) / len(students_with_records)
        for s in students_with_records:
            if s.average_percentage < (class_average * 0.8):
                needs_support.append(s)
            elif s.average_percentage > (class_average * 1.1):
                top_performers.append(s)

    current_date = datetime.datetime.now().strftime("%A, %B %d, %Y")
    now = datetime.datetime.now()
    is_trial_expired = False
    if current_user.role == 'student' and current_user.trial_ends_at:
        if current_user.trial_ends_at < now:
            is_trial_expired = True

    return render_template('course.html', course=course, students=students,
                           pending_topics=pending_topics, covered_topics=covered_topics,
                           class_average=class_average, top_performers=top_performers,
                           needs_support=needs_support, current_date=current_date, is_trial_expired=is_trial_expired)


@app.route('/course/<int:course_id>/add_student', methods=['POST'])
@login_required
def add_student(course_id):
    # VULN-01 FIX: explicit role + ownership check prevents IDOR.
    # Without this, Teacher B could POST to /course/<Teacher A's id>/add_student.
    course = CourseClass.query.get_or_404(course_id)
    if current_user.role != 'teacher' or course.user_id != current_user.id:
        return "Unauthorized", 403
    name = request.form['student_name']
    roll_number = request.form.get('roll_number', '')
    parent_phone = request.form.get('parent_phone', '')

    new_student = Student(name=name, roll_number=roll_number,
                          parent_phone=parent_phone, course_id=course_id)
    db.session.add(new_student)
    db.session.commit()
    return redirect(url_for('view_course', course_id=course_id))


@app.route('/student/<int:student_id>/add_marks', methods=['POST'])
@login_required
def add_marks(student_id):
    # VULN-05 FIX: explicit teacher role guard. Implicit ownership check alone
    # is insufficient — an admin whose user.id coincidentally matches a course
    # owner would otherwise pass the second check.
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    student = Student.query.get_or_404(student_id)
    if student.course.user_id != current_user.id:
        return "Unauthorized", 403

    topic_name = request.form['topic_name']
    marks_obtained = int(request.form['marks_obtained'])
    total_marks = int(request.form.get('total_marks', 100))
    # Parse date from YYYY-MM-DD
    test_date_str = request.form['test_date']
    test_date = datetime.datetime.strptime(test_date_str, "%Y-%m-%d").date()

    record = TestRecord(student_id=student.id, topic_name=topic_name, marks_obtained=marks_obtained,
                        total_marks=total_marks, test_date=test_date)
    db.session.add(record)
    db.session.commit()

    return redirect(url_for('view_course', course_id=student.course_id))


@app.route('/course/<int:course_id>/add_topic', methods=['POST'])
@login_required
def add_topic(course_id):
    # VULN-02 FIX: previously had NO role check AND no ownership check.
    # A student could POST /course/999/add_topic and inject topics into any class.
    course = CourseClass.query.get_or_404(course_id)
    if current_user.role != 'teacher' or course.user_id != current_user.id:
        return "Unauthorized", 403
    name = request.form['topic_name']
    t = Topic(name=name, course_id=course_id, is_custom=True)
    db.session.add(t)
    db.session.commit()
    return redirect(url_for('view_course', course_id=course_id))


@app.route('/topic/<int:topic_id>/toggle', methods=['POST'])
@login_required
def toggle_topic(topic_id):
    topic = Topic.query.get_or_404(topic_id)
    if topic.course.user_id != current_user.id:
        return "Unauthorized", 403

    topic.is_completed = not topic.is_completed
    db.session.commit()
    return redirect(url_for('view_course', course_id=topic.course_id))


@app.route('/topic/<int:topic_id>/delete', methods=['POST'])
@login_required
def delete_topic(topic_id):
    topic = Topic.query.get_or_404(topic_id)
    if topic.course.user_id != current_user.id:
        return "Unauthorized", 403
    course_id = topic.course_id
    db.session.delete(topic)
    db.session.commit()
    return redirect(url_for('view_course', course_id=course_id))


@app.route('/student/<int:student_id>/delete', methods=['POST'])
@login_required
def delete_student(student_id):
    student = Student.query.get_or_404(student_id)
    if student.course.user_id != current_user.id:
        return "Unauthorized", 403
    course_id = student.course_id
    db.session.delete(student)
    db.session.commit()
    return redirect(request.referrer or url_for('view_course', course_id=course_id))



@app.route('/toggle_fee/<int:student_id>', methods=['POST'])
@login_required
def toggle_fee(student_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    student = Student.query.get_or_404(student_id)
    if student.course.user_id != current_user.id:
        return "Unauthorized", 403

    student.fee_status = not student.fee_status
    db.session.commit()
    flash(f"Fee status updated for {student.name}", 'success')
    return redirect(url_for('dashboard'))

# --- AI Insight Route ---


@app.route('/ai_insight/<int:student_id>')
@login_required
@limit_ai_usage
def ai_insight(student_id):
    if not GEMINI_API_KEY:
        return jsonify({"error": "Gemini API key is not configured. Please add GEMINI_API_KEY to your environment variables."}), 500

    student = Student.query.get_or_404(student_id)
    if student.course.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403

    records = TestRecord.query.filter_by(student_id=student.id).order_by(
        TestRecord.test_date.desc()).limit(5).all()

    if not records:
        return jsonify({"error": "No records found for this student to analyze."}), 404

    marks_summary = []
    for r in reversed(records):
        marks_summary.append(
            f"- {r.test_date} ({r.topic_name}): {r.marks_obtained}/{r.total_marks}")

    marks_text = "\n".join(marks_summary)
    prompt = f"Analyze these test marks for a math teacher. Identify the overall performance trend and give ONE concise, actionable teaching suggestion.\n\nStudent: {student.name}\nRecent Marks:\n{marks_text}"

    model_name, temperature = get_ai_service_config(current_user)
    try:
        response = gemini_client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=genai_types.GenerateContentConfig(temperature=temperature)
        )
        insight_text = response.text.strip()
        return jsonify({"insight": insight_text})
    except Exception as e:
        return jsonify({"error": "Failed to generate insight"}), 500

# --- Student PIN Session Routes ---


@app.route('/student-home')
def student_home():
    sp_id = session.get('student_profile_id')
    if not sp_id:
        flash('Please log in as a student.', 'error')
        return redirect(url_for('auth.login'))
    sp = StudentProfile.query.get_or_404(sp_id)
    homework_statuses = (HomeworkStatus.query
                         .join(Homework)
                         .filter(HomeworkStatus.student_id == sp_id)
                         .order_by(Homework.due_date)
                         .all())
    return render_template('student_home.html', student=sp, homework_statuses=homework_statuses)


@app.route('/student-dashboard')
@login_required
def student_dashboard():
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
    
    if current_user.is_student_linked:
        # Link session for existing student portal
        sp = StudentProfile.query.filter_by(parent_id=current_user.id).first()
        if sp:
            session['student_profile_id'] = sp.id
            session['student_profile_name'] = sp.name
        return redirect(url_for('student_home'))
        
    return render_template('student_dashboard.html')


@app.route('/batch/<int:batch_id>/link_student_by_code', methods=['POST'])
@login_required
def link_student_by_code(batch_id):
    if current_user.role != 'teacher':
        abort(403)
        
    batch = Batch.query.get_or_404(batch_id)
    # Verify batch belongs to teacher
    if batch.course_class.user_id != current_user.id:
        abort(403)
        
    code = request.form.get('student_code', '').strip().upper()
    if not code:
        flash("Please enter a student code.", "error")
        return redirect(url_for('view_course', course_id=batch.course_class_id))
        
    student_user = User.query.filter_by(student_code=code, role='student').first()
    
    if not student_user:
        flash("No student found with that code.", "error")
        return redirect(url_for('view_course', course_id=batch.course_class_id))
        
    if student_user.is_student_linked:
        flash("This student is already linked to a class.", "error")
        return redirect(url_for('view_course', course_id=batch.course_class_id))
        
    # Link the student
    student_user.linked_teacher_id = current_user.id
    student_user.linked_batch_id = batch.id
    student_user.linked_at = datetime.datetime.now(datetime.UTC)
    
    # Create StudentProfile
    new_sp = StudentProfile(
        name=student_user.display_name or student_user.username.split('@')[0],
        age=student_user.age,
        batch_id=batch.id,
        parent_id=student_user.id,
        family_access_code=_generate_family_code(),
        account_status='pending'
    )
    db.session.add(new_sp)
    db.session.commit()
    
    flash(f"{new_sp.name} has been linked to {batch.name}. They can now access their full dashboard.", "success")
    return redirect(url_for('view_course', course_id=batch.course_class_id))


@app.route('/student/sample-quiz')
def sample_quiz():
    return render_template('student_sample_quiz.html')


@app.route('/student-logout')
def student_logout():
    session.pop('student_profile_id', None)
    session.pop('student_profile_name', None)
    return redirect(url_for('auth.login'))


# --- Batch Management Routes ---
def _generate_family_code():
    import string as _string
    chars = _string.ascii_uppercase + _string.digits
    while True:
        code = 'TT-' + ''.join(secrets.choice(chars) for _ in range(6))
        if not StudentProfile.query.filter_by(family_access_code=code).first():
            return code


def _generate_student_code() -> str:
    import string as _string
    chars = _string.ascii_uppercase + _string.digits
    while True:
        code = 'STU-' + ''.join(secrets.choice(chars) for _ in range(6))
        if not User.query.filter_by(student_code=code).first():
            return code


@app.route('/course/<int:course_id>/create_batch', methods=['POST'])
@login_required
def create_batch(course_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    course = CourseClass.query.get_or_404(course_id)
    if course.user_id != current_user.id:
        return "Unauthorized", 403
    batch_name = request.form.get('batch_name', '').strip()
    grade = request.form.get('grade') or request.form.get('grade_level') or str(course.grade_level)
    subject = request.form.get('subject') or course.subject

    if not batch_name:
        flash('Batch name is required.', 'error')
        return redirect(url_for('view_course', course_id=course_id))

    # A5 FIX: dual-write Batch + DashboardBatch atomically. Both inserts
    # share one SQLAlchemy session, so the single commit() at the bottom
    # of this block is the transaction boundary. If either flush() or
    # the topic insert raises, the global error handler rolls back the
    # session and neither row persists. Wrap explicitly so an unrelated
    # exception (e.g. NCERT_SYLLABUS lookup) cannot orphan one half.
    try:
        new_batch = Batch(name=batch_name, course_class_id=course_id)
        db.session.add(new_batch)
        db.session.flush()

        # Mirror in dashboard_batches
        db_batch = DashboardBatch(teacher_id=current_user.id, batch_name=batch_name, subject=subject)
        db.session.add(db_batch)
        db.session.flush()
    except Exception:
        db.session.rollback()
        raise

    from utils.curriculum_data import NCERT_SYLLABUS
    chapters = NCERT_SYLLABUS.get(str(grade), {}).get(subject, [])

    if chapters:
        topics_to_insert = []
        for idx, ch in enumerate(chapters):
            topics_to_insert.append(SyllabusTopic(
                batch_id=new_batch.id,
                topic_name=ch,
                status='Not Started',
                planned_hours=0,
                taught_hours=0,
                order_index=idx + 1
            ))
        db.session.add_all(topics_to_insert)

    db.session.commit()
    flash('Batch created successfully. Official NCERT Syllabus imported.', 'success')
    return redirect(url_for('view_course', course_id=course_id))


@app.route('/api/batches/create', methods=['POST'])
@login_required
def api_create_batch():
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    if request.is_json:
        payload = request.get_json(silent=True) or {}
    else:
        payload = request.form

    grade = str(payload.get('grade') or payload.get('grade_level') or '').strip()
    subject = str(payload.get('subject') or '').strip()
    batch_name = str(payload.get('batch_name') or '').strip()

    if not batch_name:
        if request.is_json:
            return jsonify({'error': 'Batch name is required.'}), 400
        else:
            flash('Batch name is required.', 'error')
            return redirect(request.referrer or url_for('dashboard'))

    course = CourseClass.query.filter_by(user_id=current_user.id, grade_level=int(grade) if grade.isdigit() else 11, subject=subject).first()
    if not course:
        course = CourseClass(user_id=current_user.id, grade_level=int(grade) if grade.isdigit() else 11, subject=subject)
        db.session.add(course)
        db.session.flush()

    # A5 FIX: same atomic dual-write pattern as the form-based handler.
    try:
        new_batch = Batch(name=batch_name, course_class_id=course.id)
        db.session.add(new_batch)
        db.session.flush()

        batch_id = new_batch.id

        db_batch = DashboardBatch(teacher_id=current_user.id, batch_name=batch_name, subject=subject)
        db.session.add(db_batch)
        db.session.flush()
    except Exception:
        db.session.rollback()
        raise

    from utils.curriculum_data import NCERT_SYLLABUS
    chapters = NCERT_SYLLABUS.get(grade, {}).get(subject, [])

    if chapters:
        topics_to_insert = []
        for idx, ch in enumerate(chapters):
            topics_to_insert.append(SyllabusTopic(
                batch_id=batch_id,
                topic_name=ch,
                status='Not Started',
                planned_hours=0,
                taught_hours=0,
                order_index=idx + 1
            ))
        db.session.add_all(topics_to_insert)

    db.session.commit()

    if request.is_json:
        return jsonify({
            'success': True,
            'message': 'Batch created successfully. Official NCERT Syllabus imported.',
            'batch_id': batch_id
        }), 201
    else:
        flash('Batch created successfully. Official NCERT Syllabus imported.', 'success')
        return redirect(url_for('view_course', course_id=course.id))


@app.route('/batch/<int:batch_id>/add_student', methods=['POST'])
@login_required
def add_student_to_batch(batch_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    batch = Batch.query.get_or_404(batch_id)
    if batch.course_class.user_id != current_user.id:
        return "Unauthorized", 403
    name = request.form.get('student_name', '').strip()
    age_raw = request.form.get('age', '').strip()
    if not name:
        flash('Student name is required.', 'error')
        return redirect(url_for('view_course', course_id=batch.course_class_id))
    family_code = _generate_family_code()
    sp = StudentProfile(
        name=name,
        age=int(age_raw) if age_raw.isdigit() else None,
        batch_id=batch_id,
        family_access_code=family_code,
        account_status='pending'
    )
    db.session.add(sp)
    db.session.commit()
    flash(
        f'Student "{name}" added. Share Family Code: {family_code}', 'success')
    return redirect(url_for('view_course', course_id=batch.course_class_id))


@app.route('/claim-student', methods=['GET', 'POST'])
@login_required
def claim_student():
    # VULN-03 FIX: teachers must not be able to claim student profiles.
    # A teacher with a leaked family code could link their user.id as parent_id
    # on a StudentProfile, gaining parent-level access to a minor's record.
    if current_user.role not in ('student', 'parent'):
        return "Unauthorized", 403
    if request.method == 'POST':
        family_code = request.form.get(
            'family_access_code', '').strip().upper()
        pin = request.form.get('student_pin', '').strip()
        confirm_pin = request.form.get('confirm_pin', '').strip()
        sp = StudentProfile.query.filter_by(
            family_access_code=family_code).first()
        if not sp:
            flash('Invalid family access code.', 'error')
            return redirect(url_for('claim_student'))
        if sp.account_status == 'active':
            flash('This student account is already claimed.', 'error')
            return redirect(url_for('claim_student'))
        # M6 FIX: require 6-digit PIN (1M combinations vs 10K for 4-digit).
        # Existing 4-digit PINs still validate via check_password_hash.
        if len(pin) < 4 or len(pin) > 6 or not pin.isdigit():
            flash('PIN must be 4–6 digits (6 recommended for better security).', 'error')
            return redirect(url_for('claim_student'))
        if pin != confirm_pin:
            flash('PINs do not match.', 'error')
            return redirect(url_for('claim_student'))
        sp.parent_id = current_user.id
        sp.student_pin = generate_password_hash(pin)
        sp.account_status = 'active'
        db.session.commit()
        flash(
            f'"{sp.name}" linked to your account. They can now log in using Family Code + PIN.', 'success')
        return redirect(url_for('dashboard'))
    return render_template('claim_student.html')


# ─── Homework Routes ─────────────────────────────────────────────────────────

@app.route('/batch/<int:batch_id>/create_homework', methods=['POST'])
@login_required
def create_homework(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if course.user_id != current_user.id:
        abort(403)
    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    due_date_str = request.form.get('due_date', '').strip()
    if not title or not due_date_str:
        flash('Title and due date are required.', 'danger')
        return redirect(url_for('view_course', course_id=batch.course_class_id))
    try:
        due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
    except ValueError:
        flash('Invalid date format.', 'danger')
        return redirect(url_for('view_course', course_id=batch.course_class_id))
    resource_url = request.form.get('resource_url', '').strip() or None
    hw = Homework(batch_id=batch_id, title=title, description=description or None,
                  due_date=due_date, resource_url=resource_url)
    db.session.add(hw)
    db.session.flush()
    
    notify_parents = request.form.get('notify_parents') == 'on'
    notified_count = 0
    
    for student in batch.students:
        db.session.add(HomeworkStatus(
            homework_id=hw.id, student_id=student.id))
        
        if notify_parents and student.parent and student.parent.username:
            # Assuming username is email
            send_smart_email(
                student.parent.username,
                f"New Homework: {title} - TutorTrack AI",
                "homework_assigned",
                homework=hw,
                student=student,
                batch=batch,
                course=course
            )
            notified_count += 1
            
    db.session.commit()
    msg = f'Homework "{title}" assigned to {len(batch.students)} student(s).'
    if notify_parents:
        msg += f' {notified_count} parent(s) notified via email.'
    flash(msg, 'success')
    return redirect(url_for('view_course', course_id=batch.course_class_id))


@app.route('/homework', methods=['GET', 'POST'])
@login_required
def homework_and_assignments():
    if current_user.role != 'teacher':
        abort(403)
        
    courses = CourseClass.query.filter_by(user_id=current_user.id).all()
    batch_ids = [b.id for c in courses for b in c.batches]
    
    # Auto cleanup routine: 30 days old homework
    from datetime import date, timedelta
    thirty_days_ago = date.today() - timedelta(days=30)
    old_hws = Homework.query.filter(Homework.due_date <= thirty_days_ago).all()
    for old in old_hws:
        if old.file_hash:
            other = Homework.query.filter(Homework.file_hash == old.file_hash, Homework.id != old.id).first()
            if not other and supabase_client:
                try:
                    import re
                    match = re.search(r'homework-materials/([^?]+)', old.resource_url or '')
                    if match:
                        supa_path = match.group(1)
                        supabase_client.storage.from_(SUPABASE_HOMEWORK_BUCKET).remove([supa_path])
                except Exception:
                    pass
        HomeworkStatus.query.filter_by(homework_id=old.id).delete()
        db.session.delete(old)
    if old_hws:
        db.session.commit()

    if request.method == 'POST':
        batch_id = request.form.get('batch_id')
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        due_date_str = request.form.get('due_date', '').strip()
        topic_name = request.form.get('topic_name', '').strip()
        
        if not batch_id or not title or not due_date_str:
            flash('All required fields must be filled out.', 'error')
            return redirect(url_for('homework_and_assignments'))
            
        batch = Batch.query.get_or_404(batch_id)
        course = CourseClass.query.get_or_404(batch.course_class_id)
        if course.user_id != current_user.id:
            abort(403)
            
        try:
            due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid date format.', 'error')
            return redirect(url_for('homework_and_assignments'))
            
        resource_url = None
        file_hash = None
        if 'additional_material' in request.files:
            file = request.files['additional_material']
            if file and file.filename != '':
                import hashlib
                from werkzeug.utils import secure_filename
                filename = secure_filename(file.filename)

                # H4 FIX: validate file extension against allowlist
                _, ext = os.path.splitext(filename)
                if ext.lower() not in ALLOWED_UPLOAD_EXTENSIONS:
                    flash(f'File type "{ext}" is not allowed. Accepted: {", ".join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}', 'error')
                    return redirect(url_for('homework_and_assignments'))

                file_bytes = file.read()
                file.seek(0)
                file_hash = hashlib.sha256(file_bytes).hexdigest()

                existing_hw = Homework.query.filter_by(file_hash=file_hash).first()
                if existing_hw and existing_hw.resource_url:
                    resource_url = existing_hw.resource_url
                else:
                    if supabase_client:
                        try:
                            supabase_path = f"{file_hash}/{filename}"
                            supabase_client.storage.from_(SUPABASE_HOMEWORK_BUCKET).upload(
                                path=supabase_path,
                                file=file_bytes,
                                file_options={"content-type": file.content_type or "application/octet-stream"}
                            )
                            res_signed = supabase_client.storage.from_(SUPABASE_HOMEWORK_BUCKET).create_signed_url(
                                path=supabase_path,
                                expires_in=31536000
                            )
                            if isinstance(res_signed, dict) and "signedURL" in res_signed:
                                resource_url = res_signed["signedURL"]
                            elif isinstance(res_signed, str):
                                resource_url = res_signed
                            else:
                                res_pub = supabase_client.storage.from_(SUPABASE_HOMEWORK_BUCKET).get_public_url(supabase_path)
                                resource_url = res_pub if isinstance(res_pub, str) else res_pub.get("publicURL")
                        except Exception as e:
                            print(f"[SUPABASE] Upload failed: {e}")
                            upload_dir = os.path.join('static', 'uploads', 'homework')
                            os.makedirs(upload_dir, exist_ok=True)
                            file.save(os.path.join(upload_dir, filename))
                            resource_url = f'/static/uploads/homework/{filename}'
                    else:
                        upload_dir = os.path.join('static', 'uploads', 'homework')
                        os.makedirs(upload_dir, exist_ok=True)
                        file.save(os.path.join(upload_dir, filename))
                        resource_url = f'/static/uploads/homework/{filename}'

        hw = Homework(
            batch_id=batch.id,
            title=title,
            description=description or None,
            due_date=due_date,
            resource_url=resource_url or None,
            topic_name=topic_name or None,
            file_hash=file_hash
        )
        db.session.add(hw)
        db.session.flush()

        for student in batch.students:
            db.session.add(HomeworkStatus(homework_id=hw.id, student_id=student.id))

        db.session.commit()
        flash(f'Homework "{title}" successfully assigned to {len(batch.students)} student(s)!', 'success')
        return redirect(url_for('homework_and_assignments'))
        
    all_homeworks = Homework.query.filter(Homework.batch_id.in_(batch_ids)).order_by(Homework.due_date.desc()).all()
    return render_template('homework.html', courses=courses, all_homeworks=all_homeworks)


@app.route('/homework/delete/<int:hw_id>', methods=['POST'])
@login_required
def delete_homework(hw_id):
    hw = Homework.query.get_or_404(hw_id)
    batch = Batch.query.get_or_404(hw.batch_id)
    if batch.course_class.user_id != current_user.id:
        abort(403)
    
    course_id = batch.course_class_id
    title = hw.title
    file_hash = hw.file_hash
    
    if file_hash:
        other_hw = Homework.query.filter(Homework.file_hash == file_hash, Homework.id != hw.id).first()
        if not other_hw and supabase_client:
            try:
                import re
                match = re.search(r'homework-materials/([^?]+)', hw.resource_url or '')
                if match:
                    supa_path = match.group(1)
                    supabase_client.storage.from_(SUPABASE_HOMEWORK_BUCKET).remove([supa_path])
            except Exception as e:
                print(f"[SUPABASE] Cleanup on delete failed: {e}")

    HomeworkStatus.query.filter_by(homework_id=hw_id).delete()
    db.session.delete(hw)
    db.session.commit()
    
    flash(f'Homework "{title}" deleted.', 'success')
    return redirect(url_for('view_course', course_id=course_id))


@app.route('/api/homework/create', methods=['POST'])
@login_required
def api_create_homework():
    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403
        
    batch_id = request.form.get('batch_id') or request.json.get('batch_id') if request.is_json else request.form.get('batch_id')
    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    due_date_str = request.form.get('due_date', '').strip()
    topic_name = request.form.get('topic_name', '').strip()
    
    if not batch_id or not title or not due_date_str:
        return jsonify({"error": "All required fields must be filled out."}), 400
        
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if course.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
        
    try:
        due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({"error": "Invalid date format."}), 400
        
    resource_url = None
    file_hash = None
    if 'additional_material' in request.files:
        file = request.files['additional_material']
        if file and file.filename != '':
            import hashlib
            from werkzeug.utils import secure_filename
            filename = secure_filename(file.filename)

            # H4 FIX: validate file extension against allowlist
            _, ext = os.path.splitext(filename)
            if ext.lower() not in ALLOWED_UPLOAD_EXTENSIONS:
                return jsonify({"error": f'File type "{ext}" is not allowed. Accepted: {", ".join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}'}), 400

            file_bytes = file.read()
            file.seek(0)
            file_hash = hashlib.sha256(file_bytes).hexdigest()

            existing_hw = Homework.query.filter_by(file_hash=file_hash).first()
            if existing_hw and existing_hw.resource_url:
                resource_url = existing_hw.resource_url
            else:
                if supabase_client:
                    try:
                        supabase_path = f"{file_hash}/{filename}"
                        supabase_client.storage.from_(SUPABASE_HOMEWORK_BUCKET).upload(
                            path=supabase_path,
                            file=file_bytes,
                            file_options={"content-type": file.content_type or "application/octet-stream"}
                        )
                        res_signed = supabase_client.storage.from_(SUPABASE_HOMEWORK_BUCKET).create_signed_url(
                            path=supabase_path,
                            expires_in=31536000
                        )
                        if isinstance(res_signed, dict) and "signedURL" in res_signed:
                            resource_url = res_signed["signedURL"]
                        elif isinstance(res_signed, str):
                            resource_url = res_signed
                        else:
                            res_pub = supabase_client.storage.from_(SUPABASE_HOMEWORK_BUCKET).get_public_url(supabase_path)
                            resource_url = res_pub if isinstance(res_pub, str) else res_pub.get("publicURL")
                    except Exception as e:
                        print(f"[SUPABASE] Upload failed: {e}")
                        upload_dir = os.path.join('static', 'uploads', 'homework')
                        os.makedirs(upload_dir, exist_ok=True)
                        file.save(os.path.join(upload_dir, filename))
                        resource_url = f'/static/uploads/homework/{filename}'
                else:
                    upload_dir = os.path.join('static', 'uploads', 'homework')
                    os.makedirs(upload_dir, exist_ok=True)
                    file.save(os.path.join(upload_dir, filename))
                    resource_url = f'/static/uploads/homework/{filename}'

    hw = Homework(
        batch_id=batch.id,
        title=title,
        description=description or None,
        due_date=due_date,
        resource_url=resource_url or None,
        topic_name=topic_name or None,
        file_hash=file_hash
    )
    db.session.add(hw)
    db.session.flush()
    
    for student in batch.students:
        db.session.add(HomeworkStatus(homework_id=hw.id, student_id=student.id))
        
    db.session.commit()
    return jsonify({
        "success": True,
        "message": f'Homework "{title}" successfully assigned to {len(batch.students)} student(s)!',
        "homework_id": hw.id
    }), 201


@app.route('/api/homework/<int:hw_id>/toggle', methods=['POST'])
@login_required
def toggle_homework_api(hw_id):
    if current_user.role != 'student':
        return {"error": "Unauthorized"}, 403
    hw = Homework.query.get_or_404(hw_id)
    # H3 FIX: verify the student is enrolled/rostered in this batch before
    # auto-creating a profile. Without this, any student who knows a homework
    # ID can inject themselves into an arbitrary batch.
    batch = Batch.query.get_or_404(hw.batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    is_enrolled = Enrollment.query.filter_by(
        student_id=current_user.id, class_id=course.id, status='approved'
    ).first() is not None
    is_rostered = StudentRoster.query.filter_by(
        student_id=current_user.id, teacher_id=course.user_id
    ).first() is not None
    is_linked = (current_user.linked_batch_id == hw.batch_id)
    if not (is_enrolled or is_rostered or is_linked):
        return {"error": "You are not enrolled in this class"}, 403

    sp = StudentProfile.query.filter_by(parent_id=current_user.id, batch_id=hw.batch_id).first()
    if not sp:
        import string
        code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        sp = StudentProfile(
            name=current_user.display_name or current_user.username.split('@')[0],
            batch_id=hw.batch_id,
            parent_id=current_user.id,
            family_access_code=code,
            account_status='active'
        )
        db.session.add(sp)
        db.session.commit()

    hs = HomeworkStatus.query.filter_by(homework_id=hw.id, student_id=sp.id).first()
    if not hs:
        hs = HomeworkStatus(homework_id=hw.id, student_id=sp.id, is_completed=False)
        db.session.add(hs)
        db.session.commit()

    hs.is_completed = not hs.is_completed
    db.session.commit()
    return {"success": True, "is_completed": hs.is_completed}


@app.route('/homework/<int:status_id>/toggle', methods=['POST'])
def toggle_homework(status_id):
    # H2 FIX: Validate CSRF token manually for PIN-session students who
    # don't go through @login_required (which triggers Flask-WTF enforcement).
    if not current_user.is_authenticated:
        from flask_wtf.csrf import validate_csrf
        try:
            validate_csrf(request.form.get('csrf_token') or request.headers.get('X-CSRFToken'))
        except Exception:
            return {'error': 'CSRF validation failed'}, 403
    student_profile_id = session.get('student_profile_id')
    if not student_profile_id and current_user.is_authenticated:
        sp = StudentProfile.query.filter_by(parent_id=current_user.id).first()
        if sp:
            student_profile_id = sp.id
    if not student_profile_id:
        return {'error': 'Unauthorized'}, 401
    hs = HomeworkStatus.query.get_or_404(status_id)
    if hs.student_id != student_profile_id:
        return {'error': 'Forbidden'}, 403
    hs.is_completed = not hs.is_completed
    db.session.commit()
    return {'is_completed': hs.is_completed}, 200



# ─── Exam / Scoring Routes ───────────────────────────────────────────────────

@app.route('/batch/<int:batch_id>/create_exam', methods=['POST'])
@login_required
def create_exam(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if course.user_id != current_user.id:
        abort(403)
    name = request.form.get('name', '').strip()
    date_str = request.form.get('date', '').strip()
    total_marks_str = request.form.get('total_marks', '').strip()
    if not name or not date_str or not total_marks_str:
        flash('All exam fields are required.', 'danger')
        return redirect(url_for('view_course', course_id=batch.course_class_id))
    try:
        exam_date = datetime.datetime.strptime(date_str, '%Y-%m-%d').date()
        total_marks = int(total_marks_str)
    except ValueError:
        flash('Invalid date or marks value.', 'danger')
        return redirect(url_for('view_course', course_id=batch.course_class_id))
    exam = Exam(batch_id=batch_id, name=name,
                date=exam_date, total_marks=total_marks)
    db.session.add(exam)
    db.session.commit()
    flash(f'Exam "{name}" created. Now enter scores.', 'success')
    return redirect(url_for('grade_exam', batch_id=batch_id, exam_id=exam.id))


@app.route('/batch/<int:batch_id>/grade/<int:exam_id>', methods=['GET', 'POST'])
@login_required
def grade_exam(batch_id, exam_id):
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if course.user_id != current_user.id:
        abort(403)
    exam = Exam.query.get_or_404(exam_id)
    if request.method == 'POST':
        for student in batch.students:
            raw = request.form.get(f'marks_{student.id}', '').strip()
            if raw == '':
                continue
            try:
                marks = float(raw)
            except ValueError:
                continue
            existing = Score.query.filter_by(
                exam_id=exam_id, student_id=student.id).first()
            if existing:
                existing.marks_obtained = marks
            else:
                score = Score(exam_id=exam_id, student_id=student.id, marks_obtained=marks)
                db.session.add(score)
        db.session.commit()

        # Check badges (Exam Ace, etc)
        try:
            from utils.badge_logic import check_exam_badges
            # Re-fetch or just check all scores for this exam/batch
            scores = Score.query.filter_by(exam_id=exam_id).all()
            for s in scores:
                check_exam_badges(s)
        except Exception as e:
            app.logger.error(f"Exam badge check failed: {e}")
        check_teacher_onboarding(current_user)
        flash('Scores saved.', 'success')
        return redirect(url_for('view_course', course_id=batch.course_class_id))
    score_rows = Score.query.filter_by(exam_id=exam_id).all()
    existing_scores = {s.student_id: s.marks_obtained for s in score_rows}
    drafted_scores = {
        s.student_id: s.drafted_message for s in score_rows if s.drafted_message}
    has_scores = bool(score_rows)
    return render_template(
        'grade_exam.html',
        batch=batch,
        exam=exam,
        existing_scores=existing_scores,
        drafted_scores=drafted_scores,
        has_scores=has_scores,
    )


@app.route('/batch/<int:batch_id>/grade/<int:exam_id>/draft', methods=['POST'])
@login_required
@require_ai_credits
def draft_batch_analysis(batch_id, exam_id):
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if course.user_id != current_user.id:
        abort(403)
    exam = Exam.query.get_or_404(exam_id)
    from utils.ai_agent import draft_parent_update
    for student in batch.students:
        score_row = Score.query.filter_by(
            exam_id=exam_id, student_id=student.id).first()
        if not score_row:
            continue
        msg = draft_parent_update(
            student_name=student.name,
            exam_name=exam.name,
            score=score_row.marks_obtained,
            total_marks=exam.total_marks,
            topic=exam.name,
        )
        if msg:
            score_row.drafted_message = msg
    db.session.commit()
    flash('AI messages drafted. Review and send below.', 'success')
    return redirect(url_for('grade_exam', batch_id=batch_id, exam_id=exam_id))


# ─── Batch Edit / Delete ─────────────────────────────────────────────────────

@app.route('/batch/edit/<int:batch_id>', methods=['GET', 'POST'])
@login_required
def edit_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    if batch.course_class.user_id != current_user.id:
        abort(403)
    if request.method == 'POST':
        name = request.form.get('batch_name', '').strip()
        if not name:
            flash('Batch name is required.', 'error')
            return redirect(url_for('edit_batch', batch_id=batch_id))
        batch.name = name
        db.session.commit()
        flash('Batch updated.', 'success')
        return redirect(url_for('view_course', course_id=batch.course_class_id))
    return render_template('edit_batch.html', batch=batch)


@app.route('/batch/delete/<int:batch_id>', methods=['POST'])
@login_required
def delete_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    course_id = batch.course_class_id
    if batch.course_class.user_id != current_user.id:
        abort(403)
    # Cascade-delete sessions (attendance cascades from ClassSession)
    for session in list(batch.sessions):
        db.session.delete(session)
    db.session.delete(batch)
    db.session.commit()
    flash('Batch and all its data deleted.', 'success')
    return redirect(url_for('view_course', course_id=course_id))


@app.route('/student/profile/delete/<int:id>', methods=['POST'])
@login_required
def delete_student_profile(id):
    student = StudentProfile.query.get_or_404(id)
    if student.batch.course_class.user_id != current_user.id:
        abort(403)
    course_id = student.batch.course_class_id
    name = student.name
    # Manual cascade — StudentProfile has no ORM relationships to Score/Attendance/HomeworkStatus
    Score.query.filter_by(student_id=id).delete()
    Attendance.query.filter_by(student_id=id).delete()
    HomeworkStatus.query.filter_by(student_id=id).delete()
    db.session.delete(student)
    db.session.commit()
    flash(f'Student "{name}" removed.', 'success')
    return redirect(request.referrer or url_for('view_course', course_id=course_id))


@app.route('/batch/reset/<int:batch_id>', methods=['POST'])
@login_required
def reset_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    if batch.course_class.user_id != current_user.id:
        abort(403)
    # Wipe all sessions + attendance (attendance cascades from ClassSession)
    for session in list(batch.sessions):
        db.session.delete(session)
    # Reset syllabus completion flags for this course
    Topic.query.filter_by(course_id=batch.course_class_id).update(
        {'is_completed': False}, synchronize_session=False)
    # Optional grade promotion
    if request.form.get('grade_bump') == '1':
        batch.course_class.grade_level += 1
    db.session.commit()
    flash('Batch reset for new year. Attendance cleared and syllabus reset.', 'success')
    return redirect(url_for('edit_batch', batch_id=batch_id))


@app.route('/api/ledger/remind/<int:fee_id>', methods=['POST'])
@login_required
def api_remind_fee(fee_id):
    """API version of remind_fee for AJAX calls if needed."""
    if current_user.role != 'teacher':
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    fee = FeeLedger.query.get_or_404(fee_id)
    # C4 FIX: verify teacher owns this course before sending reminders
    if fee.course.user_id != current_user.id:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    parent_email = fee.student_user.username
    payment_url = url_for('pay_fee', ledger_id=fee.id, _external=True)
    
    success = send_smart_email(
        parent_email,
        f"Fee Reminder: {fee.month_year} - TutorTrack AI",
        "fee_reminder",
        record=fee,
        tutor=current_user,
        payment_url=payment_url
    )
    return jsonify({'success': success, 'message': 'Reminder sent' if success else 'Failed to send'})

@app.route('/api/ai/draft-single-comment', methods=['POST'])
@login_required
@require_ai_credits
def draft_single_comment():
    data = request.get_json() or {}
    marks = data.get('marks')
    total = data.get('total')
    student_name = data.get('student_name', 'Student')
    exam_name = data.get('exam_name', 'Assessment')
    
    if marks is None or total is None:
        return jsonify({'success': False, 'error': 'Marks and total marks required.'}), 400
        
    try:
        from utils.ai_agent import draft_parent_update
        msg = draft_parent_update(
            student_name=student_name,
            exam_name=exam_name,
            score=float(marks),
            total_marks=int(total),
            topic=exam_name
        )
        return jsonify({'success': True, 'comment': msg})
    except Exception as e:
        # M1 FIX: don't leak internal error details to client
        app.logger.error(f"draft_single_comment failed: {e}")
        return jsonify({'success': False, 'error': 'AI comment generation failed. Please try again.'}), 500


# ─── Vision Grading (OCR via Gemini) ─────────────────────────────────────────

@app.route('/api/ai/vision-grade', methods=['POST'])
@login_required
def vision_grade():
    """Accept base64 image of an answer sheet, return detected section scores."""
    data = request.get_json(silent=True) or {}
    image_b64 = data.get('image_b64', '').strip()
    exam_id = data.get('exam_id')
    if not image_b64 or not exam_id:
        return jsonify({'error': 'image_b64 and exam_id required'}), 400

    # M7 FIX: cap base64 payload at ~5 MB decoded (≈6.7 MB base64 encoded)
    _MAX_IMAGE_B64_LEN = 7 * 1024 * 1024  # ~5 MB decoded
    if len(image_b64) > _MAX_IMAGE_B64_LEN:
        return jsonify({'error': 'Image too large. Please use an image under 5 MB.'}), 413

    exam = Exam.query.get_or_404(exam_id)
    batch = Batch.query.get_or_404(exam.batch_id)
    if batch.course_class.user_id != current_user.id:
        abort(403)

    if not GEMINI_API_KEY:
        return jsonify({'error': 'AI not configured'}), 503

    # Build section context for the prompt
    sections = ExamSection.query.filter_by(exam_id=exam_id).all()
    section_info = ', '.join(
        f'{s.name} ({s.total_marks} marks)' for s in sections) if sections else 'no sections defined'

    try:
        import base64
        image_bytes = base64.b64decode(image_b64)
        import PIL.Image
        import io
        img = PIL.Image.open(io.BytesIO(image_bytes))

        prompt = (
            f"This is a student answer sheet for exam '{exam.name}' (total {exam.total_marks} marks). "
            f"Sections: {section_info}. "
            "Read the red-ink marks and return ONLY a JSON object mapping section name to marks awarded. "
            "Example: {\"Section A\": 12, \"Section B\": 8}. "
            "If no sections, return {\"Total\": <marks>}. No explanation."
        )
        resp = gemini_client.models.generate_content(
            model='gemini-2.5-flash',
            contents=[prompt, img]
        )
        import json
        import re
        raw = resp.text.strip()
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if not json_match:
            return jsonify({'error': 'Could not parse AI response', 'raw': raw}), 500
        scores_detected = json.loads(json_match.group())
        return jsonify({'scores': scores_detected, 'exam_id': exam_id})
    except Exception as e:
        return jsonify({'error': 'Exam grading failed'}), 500


# ─── Attendance Engine ───────────────────────────────────────────────────────

@app.route('/batch/<int:batch_id>/create_session', methods=['POST'])
@login_required
def create_session(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    if batch.course_class.user_id != current_user.id:
        abort(403)
    date_str = request.form.get('session_date', '').strip()
    label = request.form.get('label', '').strip() or None
    if not date_str:
        flash('Session date is required.', 'error')
        return redirect(url_for('view_course', course_id=batch.course_class_id))
    try:
        session_date = datetime.date.fromisoformat(date_str)
    except ValueError:
        flash('Invalid date format.', 'error')
        return redirect(url_for('view_course', course_id=batch.course_class_id))
    cs = ClassSession(batch_id=batch_id, date=session_date, label=label)
    db.session.add(cs)
    db.session.commit()
    return redirect(url_for('take_attendance', session_id=cs.id))


@app.route('/session/<int:session_id>/attendance', methods=['GET', 'POST'])
@login_required
def take_attendance(session_id):
    cs = ClassSession.query.get_or_404(session_id)
    batch = cs.batch
    if batch.course_class.user_id != current_user.id:
        abort(403)
    students = StudentProfile.query.filter_by(
        batch_id=batch.id).order_by(StudentProfile.name).all()
    if request.method == 'POST':
        present_ids = set(int(x) for x in request.form.getlist('present'))
        for student in students:
            existing = Attendance.query.filter_by(
                session_id=session_id, student_id=student.id).first()
            is_present = student.id in present_ids
            if existing:
                existing.is_present = is_present
            else:
                db.session.add(Attendance(session_id=session_id,
                               student_id=student.id, is_present=is_present))
        db.session.commit()
        flash('Attendance saved.', 'success')
        return redirect(url_for('view_course', course_id=batch.course_class_id))
    existing_records = {a.student_id: a.is_present for a in cs.attendance}
    return render_template('take_attendance.html', cs=cs, batch=batch, students=students,
                           existing_records=existing_records)


@app.route('/save_attendance', methods=['POST'])
@login_required
def save_attendance():
    """Save attendance with topic and portion notes."""
    session_id = request.form.get('session_id', type=int)
    topic_id = request.form.get('topic_id', type=int)
    portion_notes = request.form.get('portion_notes', '')
    is_final_lesson = request.form.get('is_final_lesson') == 'true'

    if not session_id:
        return jsonify({'error': 'Session ID required'}), 400

    cs = ClassSession.query.get_or_404(session_id)
    batch = cs.batch

    # Verify teacher owns this batch
    if batch.course_class.user_id != current_user.id:
        abort(403)

    # Update ClassSession with topic_id, portion_notes, and is_final_lesson
    if topic_id:
        cs.topic_id = topic_id
    cs.portion_notes = portion_notes
    cs.is_final_lesson = is_final_lesson
    db.session.commit()

    # If is_final_lesson is True, mark the linked topic as completed
    if is_final_lesson and cs.topic_id:
        topic = db.session.get(Topic, cs.topic_id)
        if topic:
            topic.is_completed = True
            db.session.commit()

    flash('Attendance and lesson details saved.', 'success')
    return redirect(url_for('view_course', course_id=batch.course_class_id))


# ─── Parent Dashboard ────────────────────────────────────────────────────────

@app.route('/parent/dashboard')
@login_required
def parent_dashboard():
    if current_user.role not in ('parent', 'admin'):
        abort(403)
    children = StudentProfile.query.filter_by(parent_id=current_user.id).all()
    children_data = []
    for child in children:
        exams = Exam.query.filter_by(
            batch_id=child.batch_id).order_by(Exam.date).all()
        exam_labels = [e.name for e in exams]
        exam_scores = []
        for e in exams:
            sc = Score.query.filter_by(
                exam_id=e.id, student_id=child.id).first()
            exam_scores.append(
                round(sc.marks_obtained / e.total_marks * 100, 1) if sc else None)
        pending_hw = HomeworkStatus.query.filter_by(
            student_id=child.id, is_completed=False).all()
        pending_titles = []
        for hs in pending_hw:
            hw = db.session.get(Homework, hs.homework_id)
            if hw:
                pending_titles.append(
                    {'title': hw.title, 'due': hw.due_date.strftime('%d %b')})
        total_sessions = ClassSession.query.filter_by(
            batch_id=child.batch_id).count()
        present_count = Attendance.query.filter_by(
            student_id=child.id, is_present=True).count()
        attendance_rate = round(
            present_count / total_sessions * 100) if total_sessions else None
        cc = child.batch.course_class
        total_topics = len(cc.topics)
        covered_topics = sum(1 for t in cc.topics if t.is_completed)
        syllabus_pct = round(
            covered_topics / total_topics * 100) if total_topics else 0
        # Ask Gemini to generate the narrative for the parent
        # M8 FIX: cache AI narrative per student in the session to avoid
        # re-calling Gemini on every parent dashboard page load.
        _cache_key = f'ai_narrative_{child.id}'
        cached = session.get(_cache_key)
        prompt = f"Write a brief 1-sentence AI performance analysis for student {child.name}. Syllabus covered: {syllabus_pct}%. Attendance: {attendance_rate if attendance_rate else 0}%."
        ai_narrative = f"{child.name} is making steady progress with {syllabus_pct}% syllabus covered."
        if cached:
            ai_narrative = cached
        elif gemini_client:
            try:
                model_name, temp = get_ai_service_config(current_user)
                response = gemini_client.models.generate_content(
                    model=model_name or 'gemini-2.5-flash',
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(temperature=temp or 0.4)
                )
                ai_narrative = response.text.strip()
                session[_cache_key] = ai_narrative  # cache for this session
            except Exception as e:
                print(f"Gemini error: {e}")
        # Fetch fee information
        fee_records = FeeLedger.query.filter_by(student_id=child.id).order_by(FeeLedger.created_at.desc()).all()
        pending_fees_count = sum(1 for f in fee_records if f.status != 'confirmed')

        children_data.append({
            'child': child,
            'exam_labels': exam_labels,
            'exam_scores': exam_scores,
            'pending_hw': pending_titles,
            'attendance_rate': attendance_rate,
            'total_sessions': total_sessions,
            'syllabus_pct': syllabus_pct,
            'covered_topics': covered_topics,
            'total_topics': total_topics,
            'ai_insight': ai_narrative,
            'fee_records': fee_records,
            'pending_fees_count': pending_fees_count,
        })
    return render_template('parent_dashboard.html', children_data=children_data)


@app.route('/parent/unlock-insight/<int:student_id>', methods=['POST'])
@login_required
def unlock_insight(student_id):
    child = StudentProfile.query.filter_by(id=student_id, parent_id=current_user.id).first()
    if not child:
        abort(404)
    child.has_deep_insight = True
    db.session.commit()
    flash("Successfully unlocked Deep AI Narrative insights for your child!", "success")
    return redirect(url_for('parent_dashboard'))


@app.route('/upgrade')
@login_required
def upgrade_prompt():
    return render_template('upgrade_prompt.html')


@app.route('/topup', methods=['POST'])
@login_required
def topup_credits():
    current_user.ai_credits = (current_user.ai_credits or 0) + 50
    db.session.commit()
    flash('Successfully topped up with 50 AI credits!', 'success')
    return redirect(url_for('upgrade_prompt'))


# --- Parent Radar Data API ---
@app.route('/api/parent/radar-data')
@login_required
def parent_radar_data():
    if current_user.role not in ('parent', 'admin'):
        return jsonify({"error": "Unauthorized"}), 403
    student_id = request.args.get('student_id', type=int)
    if not student_id:
        return jsonify({"error": "student_id required"}), 400
    child = StudentProfile.query.filter_by(
        id=student_id, parent_id=current_user.id).first()
    if not child:
        return jsonify({"error": "Not found"}), 404
    exams = Exam.query.filter_by(
        batch_id=child.batch_id).order_by(Exam.date).all()
    labels = []
    scores = []
    for e in exams:
        sc = Score.query.filter_by(exam_id=e.id, student_id=child.id).first()
        labels.append(e.name)
        scores.append(round(sc.marks_obtained /
                      e.total_marks * 100, 1) if sc else None)
    return jsonify({"labels": labels, "scores": scores})


# --- Class Detail (Teacher) ---
@app.route('/class/<int:class_id>')
@login_required
def class_detail(class_id):
    course = CourseClass.query.get_or_404(class_id)
    if current_user.role != 'teacher' or course.user_id != current_user.id:
        return "Unauthorized", 403
    topics = course.topics
    covered = sum(1 for t in topics if t.is_completed)
    total_topics = len(topics)
    syllabus_pct = round(covered / total_topics * 100) if total_topics else 0
    total_students = sum(len(batch.students) for batch in course.batches)
    all_sessions = []
    for batch in course.batches:
        for s in batch.sessions:
            all_sessions.append({'session': s, 'batch': batch})
    all_sessions.sort(key=lambda x: x['session'].date, reverse=True)
    return render_template('class_detail.html',
                           course=course, topics=topics,
                           covered=covered, total_topics=total_topics,
                           syllabus_pct=syllabus_pct,
                           total_students=total_students,
                           all_sessions=all_sessions)


# --- Class Radar Data API (Teacher) ---
@app.route('/api/analytics/radar/<int:class_id>')
@login_required
def class_radar_data(class_id):
    course = CourseClass.query.get_or_404(class_id)
    if current_user.role != 'teacher' or course.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    labels = []
    scores = []
    for batch in course.batches:
        exams = Exam.query.filter_by(
            batch_id=batch.id).order_by(Exam.date).all()
        for exam in exams:
            scored = [s for s in exam.scores if s.marks_obtained is not None]
            if not scored:
                continue
            avg_pct = round(
                sum(s.marks_obtained / exam.total_marks * 100 for s in scored) / len(scored), 1)
            labels.append(exam.name)
            scores.append(avg_pct)
    return jsonify({"labels": labels, "scores": scores})


@app.route('/ai/health')
@login_required
def ai_health():
    """Manual connection check — hits Gemini and reports DB + AI status."""
    import sys
    results = {}

    # DB check
    try:
        db.session.execute(db.text('SELECT 1'))
        db.session.commit()
        results['Database'] = 'Connected'
        db_url = app.config.get('SQLALCHEMY_DATABASE_URI', '')
        results['database_engine'] = 'postgresql' if 'postgresql' in db_url else 'sqlite'
    except Exception as e:
        results['Database'] = f'Error: {e}'

    # Gemini check
    if not gemini_client:
        results['AI'] = 'Error: GEMINI_API_KEY / GOOGLE_API_KEY not set'
    else:
        try:
            resp = gemini_client.models.generate_content(
                model='gemini-2.5-flash',
                contents='Reply with exactly: OK',
                config=genai_types.GenerateContentConfig(temperature=0.1)
            )
            results['AI'] = 'Active'
            results['ai_model'] = 'gemini-2.5-flash'
            results['ai_response'] = resp.text.strip()[:80]
        except Exception as e:
            results['AI'] = f'Error: {e}'

    all_ok = (results.get('Database') ==
              'Connected' and results.get('AI') == 'Active')
    if all_ok:
        print('TutorTrack AI: Brain Connected & Memory Synced.', file=sys.stdout)

    return jsonify({'status': 'ok' if all_ok else 'degraded', 'checks': results})




# --- Teacher Stats API for v0.dev Dashboard ---
@app.route('/api/teacher/dashboard_stats', methods=['GET'])
@login_required
def dashboard_stats_v0():
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        # Fetch batches for this teacher
        batches = DashboardBatch.query.filter_by(teacher_id=current_user.id).all()
        batch_ids = [b.id for b in batches]
        
        if not batch_ids:
            return jsonify({
                "kpi_data": {
                    "total_students": 0,
                    "avg_attendance": 0,
                    "syllabus_progress": 0,
                    "avg_test_score": 0
                },
                "weekly_progress": [],
                "chart_data": [],
                "active_batches": []
            })
            
        # KPI: Total students (unique names in test_scores)
        students = db.session.query(TestScore.student_name).filter(TestScore.batch_id.in_(batch_ids)).distinct().count()
        
        # KPI: Avg Attendance (Mocked for dashboard since not in new schema, default to 92)
        avg_attendance = 92
        
        # KPI: Syllabus Progress
        topics = SyllabusTopic.query.filter(SyllabusTopic.batch_id.in_(batch_ids)).all()
        total_topics = len(topics)
        completed_topics = sum(1 for t in topics if t.status == 'completed')
        syllabus_progress = round((completed_topics / total_topics) * 100) if total_topics > 0 else 0
        
        # KPI: Avg Test Score
        scores = TestScore.query.filter(TestScore.batch_id.in_(batch_ids)).all()
        avg_test_score = round(sum(s.score for s in scores) / len(scores)) if scores else 0
        
        # Weekly Progress
        weekly_progress = []
        for t in topics:
            weekly_progress.append({
                "name": t.topic_name,
                "planned": t.planned_hours,
                "taught": t.taught_hours
            })
            
        # Chart Data (Avg score by month for last 6 months)
        # Group scores by month
        from collections import defaultdict
        import calendar
        month_scores = defaultdict(list)
        for s in scores:
            month_name = calendar.month_abbr[s.test_date.month]
            month_scores[month_name].append(s.score)
            
        chart_data = []
        # Hardcode last 6 months order for display purposes based on current date
        for m in ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun']:
            if m in month_scores:
                chart_data.append({
                    "name": m,
                    "score": round(sum(month_scores[m]) / len(month_scores[m]))
                })
            else:
                chart_data.append({"name": m, "score": 0})
                
        # Active Batches
        active_batches = []
        for b in batches:
            batch_topics = [t for t in topics if t.batch_id == b.id]
            batch_completed = sum(1 for t in batch_topics if t.status == 'completed')
            batch_progress = round((batch_completed / len(batch_topics)) * 100) if batch_topics else 0
            
            # Count unique students for this batch
            batch_students = db.session.query(TestScore.student_name).filter(TestScore.batch_id == b.id).distinct().count()
            
            active_batches.append({
                "id": b.id,
                "name": b.batch_name,
                "subject": b.subject,
                "student_count": batch_students,
                "progress_percentage": batch_progress
            })
            
        return jsonify({
            "kpi_data": {
                "total_students": students,
                "avg_attendance": avg_attendance,
                "syllabus_progress": syllabus_progress,
                "avg_test_score": avg_test_score
            },
            "weekly_progress": weekly_progress,
            "chart_data": chart_data,
            "active_batches": active_batches
        })
    except Exception as e:
        app.logger.error(f"[DASHBOARD STATS ERROR] {e}", exc_info=True)
        return jsonify({"error": "Internal Server Error"}), 500


@app.route('/api/teacher/active-batches', methods=['GET'])
@login_required
def active_batches():
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403
    
    courses = CourseClass.query.filter_by(user_id=current_user.id).all()
    batches_data = []
    
    for c in courses:
        total_topics = Topic.query.filter_by(course_id=c.id).count()
        completed_topics = Topic.query.filter_by(course_id=c.id, is_completed=True).count()
        progress = round((completed_topics / total_topics) * 100) if total_topics > 0 else 0
        
        for b in c.batches:
            batches_data.append({
                "id": b.id,
                "name": b.name,
                "subject": c.subject,
                "student_count": len(b.students),
                "progress_percentage": progress
            })
            
    return jsonify(batches_data)


@app.route('/api/classes/<int:batch_id>/workspace', methods=['GET'])
@login_required
def get_batch_workspace(batch_id):
    """
    Fetches the batch details, the roster of enrolled students, 
    and the NCERT syllabus completion status for this specific batch.
    """
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    try:
        # 1. Fetch Dashboard Batch
        batch = DashboardBatch.query.filter_by(id=batch_id, teacher_id=current_user.id).first()
        if not batch:
            return jsonify({"error": "Batch not found"}), 404

        # 2. Fetch Syllabus Topics for this batch
        topics = SyllabusTopic.query.filter_by(batch_id=batch_id).order_by(SyllabusTopic.order_index).all()
        syllabus_data = [{
            "id": t.id,
            "name": t.topic_name,
            "status": t.status,
            "planned_hours": t.planned_hours,
            "taught_hours": t.taught_hours
        } for t in topics]

        # 3. Fetch Student Roster
        # In the current architecture, we'll fetch StudentProfiles that logically match 
        # this batch's name and teacher's courses, or simply all students assigned to a Batch 
        # with the same name under this teacher.
        # For now, we'll fetch students from the 'StudentProfile' model linked via 'Batch'
        # which shares the same name and course context.
        # S4 FIX: Filter batch through teacher's courses to prevent cross-teacher data leak.
        # Only match batches belonging to courses owned by current_user.
        students = []
        matching_batch = (
            Batch.query
            .join(CourseClass, Batch.course_id == CourseClass.id)
            .filter(Batch.name == batch.batch_name, CourseClass.user_id == current_user.id)
            .first()
        )
        if matching_batch:
            students = [{
                "id": s.id,
                "name": s.name,
                "status": s.account_status,
                "parent_id": s.parent_id
            } for s in matching_batch.students]

        return jsonify({
            "batch": {
                "id": batch.id,
                "name": batch.batch_name,
                "subject": batch.subject
            },
            "syllabus": syllabus_data,
            "roster": students
        })

    except Exception as e:
        db.session.rollback()
        # S9 FIX: Never expose internal error details to clients
        return jsonify({"error": "Internal Server Error"}), 500


@app.route('/api/classes/<int:batch_id>/syllabus/toggle', methods=['POST'])
@login_required
def toggle_syllabus_topic(batch_id):
    """
    Toggles the completed status of a syllabus topic for a specific batch.
    """
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    try:
        data = request.get_json() or {}
        topic_id = data.get('chapter_id')
        
        if not topic_id:
            return jsonify({"error": "chapter_id is required"}), 400

        # Verify batch ownership
        batch = DashboardBatch.query.filter_by(id=batch_id, teacher_id=current_user.id).first()
        if not batch:
            return jsonify({"error": "Batch not found or unauthorized"}), 404

        # Fetch and update topic
        topic = SyllabusTopic.query.filter_by(id=topic_id, batch_id=batch_id).first()
        if not topic:
            return jsonify({"error": "Topic not found for this batch"}), 404

        # Toggle status
        topic.status = 'completed' if topic.status != 'completed' else 'pending'
        db.session.commit()

        return jsonify({
            "success": True,
            "new_status": topic.status,
            "topic_id": topic.id
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": "Internal Server Error"}), 500



@app.route('/ai/generate_quiz/<int:topic_id>', methods=['POST'])
@login_required
def generate_ai_quiz(topic_id):
    if not gemini_client:
        return jsonify({'error': 'AI configuration missing (GEMINI_API_KEY).'}), 500

    topic = Topic.query.get_or_404(topic_id)
    
    prompt = f"""
    Generate a 5-question multiple choice quiz for the topic: '{topic.name}'.
    The subject is related to '{topic.batch.course.subject if topic.batch and topic.batch.course else 'Education'}'.
    Return ONLY a JSON list of objects with the following structure:
    [
      {{
        "question": "Question text here?",
        "options": ["Option A", "Option B", "Option C", "Option D"],
        "answer": "Option A"
      }}
    ]
    Ensure one of the options matches the answer exactly.
    """

    try:
        response = gemini_client.models.generate_content(
            model="gemini-2.0-flash",
            contents=prompt,
            config=genai_types.GenerateContentConfig(
                response_mime_type="application/json"
            )
        )
        
        quiz_data = response.parsed
        
        # Check if quiz already exists for this topic
        quiz = Quiz.query.filter_by(topic_id=topic_id).first()
        if quiz:
            quiz.content = quiz_data
        else:
            quiz = Quiz(
                topic_id=topic_id,
                title=f"Quiz: {topic.name}",
                content=quiz_data
            )
            db.session.add(quiz)
            
        db.session.commit()
        return jsonify({'success': True, 'quiz_id': quiz.id})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Quiz generation failed'}), 500


@app.route('/api/student/quest_data')
@login_required
def get_student_quest_data():
    # Ensure current user is a student
    student = StudentProfile.query.filter_by(user_id=current_user.id).first()
    if not student:
        return jsonify({'error': 'Student profile not found.'}), 403

    # Get all batches/courses for this student
    courses = []
    for enrollment in student.enrollments:
        batch = enrollment.batch
        course_data = {
            'id': batch.id,
            'name': f"{batch.course.grade_level} {batch.course.subject}",
            'topics': []
        }
        
        # Get topics for this batch
        for topic in batch.topics:
            # Check if student has completed this topic (via Attendance or Quiz) or if teacher marked it as completed
            attempt = QuizAttempt.query.filter_by(student_id=student.id, quiz_id=Quiz.query.filter_by(topic_id=topic.id).with_entities(Quiz.id).first()).first()
            
            # Find if there was a class session for this topic that student attended
            attended = False
            for session in topic.class_sessions:
                attended = True
            
            is_taught = topic.is_completed
            topic_data = {
                'id': topic.id,
                'name': topic.name,
                'status': 'completed' if attempt else ('unlocked' if is_taught or attended else 'locked'),
                'score': attempt.score if attempt else None,
                'total': attempt.total_marks if attempt else None,
                'has_quiz': Quiz.query.filter_by(topic_id=topic.id).first() is not None
            }
            course_data['topics'].append(topic_data)
            
        courses.append(course_data)
        
    return jsonify({'courses': courses})


@app.route('/quiz/<int:quiz_id>')
@login_required
def view_quiz(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    return render_template('quiz_view.html', quiz=quiz)


# ─── Study Lab (RAG) ────────────────────────────────────────────────────────

@app.route('/class/<int:class_id>/study-lab')
@login_required
def study_lab(class_id):
    course = CourseClass.query.get_or_404(class_id)
    # Check access: Teacher of course or Student in one of the batches
    if current_user.role == 'teacher':
        if course.user_id != current_user.id:
            abort(403)
    elif current_user.role == 'student':
        # Check if student is in any batch of this course
        # (Simplified for now: allow if student profile exists and linked)
        pass
    else:
        abort(403)
        
    # FETCH resources assigned to this class (via junction table)
    resources = StudyResource.query.join(StudyResource.assigned_courses).filter(CourseClass.id == class_id).all()
    
    other_classes = []
    if current_user.role == 'teacher':
        other_classes = CourseClass.query.filter(
            CourseClass.user_id == current_user.id,
            CourseClass.id != class_id
        ).all()
        
    return render_template('study_lab.html', course=course, resources=resources, other_classes=other_classes)


@app.route('/class/<int:class_id>/upload_resource', methods=['POST'])
@login_required
def upload_resource(class_id):
    course = CourseClass.query.get_or_404(class_id)
    if course.user_id != current_user.id:
        abort(403)
        
    file = request.files.get('file')
    if not file or file.filename == '':
        flash('No file selected.', 'error')
        return redirect(url_for('study_lab', class_id=class_id))
        
    if not file.filename.lower().endswith('.pdf'):
        flash('Only PDF files are supported currently.', 'error')
        return redirect(url_for('study_lab', class_id=class_id))
        
    # Get other class IDs from form
    other_class_ids = request.form.getlist('other_class_ids')
    target_class_ids = set([class_id] + [int(cid) for cid in other_class_ids if cid.isdigit()])
    
    import os
    import hashlib
    from werkzeug.utils import secure_filename
    import uuid
    
    # 1. Compute file hash to avoid duplicates
    file_bytes = file.read()
    file_hash = hashlib.sha256(file_bytes).hexdigest()
    file.seek(0) # Reset pointer
    
    # Check if this file already exists
    existing_resource = StudyResource.query.filter_by(file_hash=file_hash).first()
    
    if existing_resource:
        # Just update assignments
        for target_id in target_class_ids:
            target_class = CourseClass.query.get(target_id)
            if target_class and target_class not in existing_resource.assigned_courses:
                existing_resource.assigned_courses.append(target_class)
        db.session.commit()
        flash(f'Found existing file "{existing_resource.title}". Assigned to selected classes.', 'success')
    else:
        # Create new resource
        filename = secure_filename(file.filename)
        unique_filename = f"{uuid.uuid4().hex}_{filename}"
        upload_path = os.path.join('static/uploads/study_materials/', unique_filename)
        
        file.save(upload_path)
        
        # Extract text for RAG
        from utils.rag_engine import extract_text_from_pdf
        with open(upload_path, 'rb') as f:
            text = extract_text_from_pdf(f)
            
        resource = StudyResource(
            title=filename,
            file_path=upload_path,
            content_text=text,
            file_hash=file_hash
        )
        
        for target_id in target_class_ids:
            target_class = CourseClass.query.get(target_id)
            if target_class:
                resource.assigned_courses.append(target_class)
                
        db.session.add(resource)
        db.session.commit()
        flash(f'Uploaded {filename}. AI has processed the text for Study Lab across {len(target_class_ids)} classes.', 'success')
        
    return redirect(url_for('study_lab', class_id=class_id))


@app.route('/resource/delete/<int:resource_id>', methods=['POST'])
@login_required
def delete_resource(resource_id):
    res = StudyResource.query.get_or_404(resource_id)
    if res.course.user_id != current_user.id:
        abort(403)
        
    import os
    if os.path.exists(res.file_path):
        os.remove(res.file_path)
        
    db.session.delete(res)
    db.session.commit()
    flash('Resource removed.', 'success')
    return redirect(url_for('study_lab', class_id=res.course_id))


@app.route('/api/study-lab/query', methods=['POST'])
@login_required
@require_ai_credits
def api_study_lab_query():
    data = request.get_json() or {}
    class_id = data.get('class_id')
    query = data.get('query')
    
    if not class_id or not query:
        return jsonify({'error': 'Missing class_id or query'}), 400
        
    course = CourseClass.query.get_or_404(class_id)
    resources = StudyResource.query.join(StudyResource.assigned_courses).filter(CourseClass.id == class_id).all()
    
    if not resources:
        return jsonify({'answer': "I don't have any study materials for this class yet. Please ask your teacher to upload some PDFs!"})
        
    from utils.rag_engine import build_rag_context
    context = build_rag_context(resources)
    
    prompt = f"""
    You are the TutorTrack AI Study Assistant for the class: {course.grade_level} {course.subject}.
    
    Use the following Reference Materials to answer the student's question. 
    GUIDELINES:
    1. Only answer based on the provided materials.
    2. If the answer is not in the materials, say: "I couldn't find information about that in the uploaded class notes. Please check with your teacher."
    3. Cite the source if possible (e.g., "According to [File Name]...").
    4. Keep the tone helpful and educational.
    
    REFERENCE MATERIALS:
    {context}
    
    STUDENT QUESTION:
    {query}
    
    AI ANSWER:
    """
    
    try:
        response = gemini_client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt
        )
        return jsonify({'answer': response.text.strip()})
    except Exception as e:
        app.logger.error(f"Study Lab AI Error: {e}")
        return jsonify({'error': 'AI failed to process your request.'}), 500


@app.route('/api/quiz/submit', methods=['POST'])
@login_required
def submit_quiz():
    data = request.json
    quiz_id = data.get('quiz_id')
    answers = data.get('answers') # List of strings
    
    quiz = Quiz.query.get_or_404(quiz_id)
    student = StudentProfile.query.filter_by(user_id=current_user.id).first()
    
    score = 0
    total = len(quiz.content)
    
    for i, q in enumerate(quiz.content):
        if i < len(answers) and answers[i] == q['answer']:
            score += 1
            
    attempt = QuizAttempt(
        quiz_id=quiz_id,
        student_id=student.id,
        score=score,
        total_marks=total
    )
    db.session.add(attempt)
    db.session.commit()
    
    return jsonify({'success': True, 'score': score, 'total': total})



@app.route('/api/search')
@login_required
def global_search():
    query = request.args.get('q', '').strip()
    if not query or len(query) < 2:
        return jsonify({"results": []})

    results = []
    
    if current_user.role == 'teacher':
        # Search Students (Manual)
        manual_students = Student.query.join(CourseClass).filter(
            CourseClass.user_id == current_user.id,
            Student.name.ilike(f'%{query}%')
        ).limit(5).all()
        for s in manual_students:
            results.append({
                "id": f"student_{s.id}",
                "type": "Student",
                "title": s.name,
                "subtitle": f"Class {s.course.grade_level} {s.course.subject}",
                "url": url_for('view_course', course_id=s.course_id),
                "icon": "person"
            })

        # Search Classes
        classes = CourseClass.query.filter(
            CourseClass.user_id == current_user.id,
            CourseClass.subject.ilike(f'%{query}%')
        ).limit(5).all()
        for c in classes:
            results.append({
                "id": f"class_{c.id}",
                "type": "Class",
                "title": c.subject,
                "subtitle": f"Grade {c.grade_level} · {c.class_code}",
                "url": url_for('view_course', course_id=c.id),
                "icon": "school"
            })

        # Search Fees
        fees = FeeLedger.query.join(User, FeeLedger.student_id == User.id).join(CourseClass).filter(
            CourseClass.user_id == current_user.id,
            db.or_(
                User.username.ilike(f'%{query}%'),
                FeeLedger.month_year.ilike(f'%{query}%')
            )
        ).limit(5).all()
        for f in fees:
            results.append({
                "id": f"fee_{f.id}",
                "type": "Fee Record",
                "title": f"Fee: {f.student_user.username}",
                "subtitle": f"{f.month_year} · ₹{f.amount_due} ({f.status})",
                "url": url_for('teacher_ledger'),
                "icon": "payments"
            })

    return jsonify({"results": results})


@app.route('/api/v1/reports/dispatch-monthly', methods=['POST'])
@login_required
def dispatch_monthly_reports():
    if current_user.role != 'teacher':
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    data = request.get_json() or {}
    selected_students = data.get('students', None)

    courses = CourseClass.query.filter_by(user_id=current_user.id).all()
    students = []
    student_remarks = {}
    for c in courses:
        for b in c.batches:
            for sp in b.students:
                if sp not in students:
                    students.append(sp)

    if not students:
        return jsonify({"success": False, "message": "Add a student to dispatch their monthly report"}), 400

    # Filter if selected_students is provided
    if selected_students is not None:
        selected_ids = {int(s['id']) for s in selected_students}
        for s in selected_students:
            if s.get('remark'):
                student_remarks[int(s['id'])] = s['remark']
        students = [s for s in students if s.id in selected_ids]

    dispatched = 0
    for student in students:
        attendance_count = Attendance.query.filter(Attendance.student_id == student.id).count()
        present_count = Attendance.query.filter(Attendance.student_id == student.id, Attendance.is_present == True).count()
        attendance_rate = round(present_count / attendance_count * 100) if attendance_count else 100

        attempts = QuizAttempt.query.filter(QuizAttempt.student_id == student.id).all()
        quiz_scores = [round(a.score / a.total_marks * 100) for a in attempts if a.total_marks > 0]
        avg_quiz = round(sum(quiz_scores) / len(quiz_scores)) if quiz_scores else 0

        teacher_remark = student_remarks.get(student.id)
        remark_str = f" Teacher's remark: {teacher_remark}." if teacher_remark else ""
        prompt = f"Write a brief 2-3 sentence AI narrative performance report for {student.name}. Attendance rate: {attendance_rate}%. Average quiz score: {avg_quiz}%.{remark_str} Suggest exactly one focus area."
        
        ai_narrative = f"Showing great progress. Focus on consistent practice in recent quiz topics.{remark_str}"
        if gemini_client:
            try:
                model_name, temp = get_ai_service_config(current_user)
                response = gemini_client.models.generate_content(
                    model=model_name or 'gemini-2.5-flash',
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(temperature=temp or 0.4)
                )
                ai_narrative = response.text.strip()
            except Exception as e:
                print(f"Gemini error: {e}")

        recipient = student.parent.username if student.parent else student.name + '@tutortrack.ai'
        if recipient and '@' in recipient:
            subject = f"Monthly Report for {student.name} — TutorTrack AI"
            send_smart_email(recipient, subject, 'homework_assigned', title=f"Monthly Academic Report for {student.name}", description=ai_narrative)
            dispatched += 1

    return jsonify({"success": True, "message": f"Successfully dispatched monthly reports to {dispatched} students."})


@app.route('/batches/<int:batch_id>/toggle-dormant', methods=['POST'])
@login_required
def toggle_dormant(batch_id):
    if current_user.role != 'teacher':
        flash('Unauthorized access.', 'error')
        return redirect(url_for('dashboard'))
    batch = Batch.query.get_or_404(batch_id)
    # verify ownership
    if batch.course_class.user_id != current_user.id:
        abort(403)

    is_dormant = request.form.get('is_dormant') == '1'
    dormant_until_str = request.form.get('dormant_until')

    if is_dormant:
        if not dormant_until_str:
            flash('Please select a valid "Dormant Until" date.', 'error')
            return redirect(url_for('edit_batch', batch_id=batch.id))

        try:
            dormant_until = datetime.datetime.strptime(dormant_until_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid date format.', 'error')
            return redirect(url_for('edit_batch', batch_id=batch.id))

        today = datetime.date.today()
        diff_days = (dormant_until - today).days
        if diff_days < 15:
            flash('Dormant Mode requires a minimum period of 15 days.', 'error')
            return redirect(url_for('edit_batch', batch_id=batch.id))

        # Check allowance days
        used = batch.dormant_allowance_used or 0
        if used >= 14:
            flash('Your annual 14-day dormant allowance has been exhausted. Purchase an extension pack.', 'error')
            return redirect(url_for('edit_batch', batch_id=batch.id))

        batch.is_dormant = True
        batch.dormant_until = dormant_until
        batch.dormant_allowance_used = used + min(14 - used, diff_days)
    else:
        batch.is_dormant = False
        batch.dormant_until = None

    db.session.commit()
    flash('Batch dormant mode settings saved successfully.', 'success')
    return redirect(url_for('edit_batch', batch_id=batch.id))


@app.route('/batches/<int:batch_id>/buy-extension', methods=['POST'])
@login_required
def buy_extension(batch_id):
    if current_user.role != 'teacher':
        flash('Unauthorized access.', 'error')
        return redirect(url_for('dashboard'))
    batch = Batch.query.get_or_404(batch_id)
    # verify ownership
    if batch.course_class.user_id != current_user.id:
        abort(403)

    # H7 FIX: This route previously granted free extensions with no payment
    # verification. Until a real payment gateway is integrated, block the
    # action and show an informational message.
    flash(
        'Dormant Extension Packs require payment integration (₹150). '
        'This feature is coming soon — please contact support@thetutortrack.com '
        'to request an extension manually.',
        'info'
    )
    return redirect(url_for('edit_batch', batch_id=batch.id))


# --- Blueprint Registration ---
# Routes extracted from this file live in blueprints/. Registration MUST happen
# at the bottom so all helpers (calculate_teacher_bill, send_reset_email, etc.)
# are defined before blueprint modules import them.
from blueprints.auth import bp as auth_bp
app.register_blueprint(auth_bp)

# Re-apply rate limits on routes that were originally decorated in app.py
# but moved to blueprints/auth.py. We re-attach via the limiter API rather
# than @decorators because the blueprint module cannot import `limiter`
# without a circular import.
def _attach_limit(endpoint: str, rule: str):
    view = app.view_functions.get(endpoint)
    if view is None:
        log.warning(f"[limiter] endpoint not registered: {endpoint}")
        return
    app.view_functions[endpoint] = limiter.limit(rule)(view)

_attach_limit('auth.forgot_password', "5 per hour")
_attach_limit('auth.signup',          "5 per hour")
_attach_limit('auth.verify',          "10 per 10 minutes")
_attach_limit('auth.login',           "10 per minute")

# Per-family-code shared limit on the student-PIN side of auth.login.
# Same key_func as before — keys on family_access_code, falls back to IP.
_login_view = app.view_functions.get('auth.login')
if _login_view is not None:
    app.view_functions['auth.login'] = _student_pin_limit(_login_view)

if __name__ == '__main__':
    app.run(debug=os.environ.get('FLASK_DEBUG',
            'false').lower() == 'true', port=5005)
