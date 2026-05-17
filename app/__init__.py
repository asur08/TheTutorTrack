import os
import sys
import logging
import sentry_sdk
from flask import Flask, session, request
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_login import current_user
from flask_mail import Message

from app.extensions import (
    db, migrate, csrf, limiter, mail, login_manager, 
    oauth, google_oauth, gemini_client, supabase_client
)
from app.models import (
    User, TeacherCode, Plan, CourseClass, Enrollment, Batch,
    ClassSchedule, DashboardBatch, Student, StudentProfile,
    StudentRoster, StudentPost, Badge, StudentBadge,
    MasterSyllabus, Topic, SyllabusTopic, CurriculumMaster,
    TestRecord, TestScore, Exam, ExamSection, Score, Quiz,
    QuizAttempt, Homework, HomeworkStatus, ClassSession,
    Attendance, FeeLedger, SupportTicket, MigrationLog,
    StudyResource, study_resource_assignments
)
from app.helpers import (
    is_safe_url, send_smart_email, send_reset_email,
    calculate_teacher_bill, _generate_family_code, _generate_student_code,
    generate_upi_link, generate_qr_url, get_ai_service_config,
    format_ist_date
)
from app.utils import parse_ist, to_utc, to_ist
from app.context_processors import check_teacher_onboarding

import google.genai as genai
from google.genai import types as genai_types
from itsdangerous import URLSafeTimedSerializer

# --- Sentry — Server-side error monitoring ---
# Initialized before the app is created so it captures ALL errors,
# including startup failures. Silently disabled if SENTRY_DSN is not set.
_sentry_dsn = os.environ.get('SENTRY_DSN')
if _sentry_dsn:
    sentry_sdk.init(
        dsn=_sentry_dsn,
        send_default_pii=True,          # captures user info, request headers
        traces_sample_rate=1.0,         # 100% of transactions for performance monitoring
        profiles_sample_rate=1.0,       # profiling (tune down in high-traffic prod)
    )

# Global logger for blueprints
log = logging.getLogger('app')

# Token serializer for password resets
ts = URLSafeTimedSerializer(os.environ.get('FLASK_SECRET_KEY', 'dev-only-local-secret-key'))



def create_app(test_config=None):
    root_path = os.path.dirname(os.path.abspath(__file__))
    app = Flask(__name__, 
                static_folder=os.path.join(root_path, '..', 'static'), 
                template_folder=os.path.join(root_path, '..', 'templates'))
    
    # --- Configuration ---
    # Load basic config from environment
    app.config['SECRET_KEY'] = os.environ.get('FLASK_SECRET_KEY', 'dev-only-local-secret-key')
    app.config['WTF_CSRF_ENABLED'] = os.environ.get('WTF_CSRF_ENABLED', 'true').lower() in ['true', '1', 'yes']
    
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

    if test_config:
        app.config.from_mapping(test_config)

    # --- Extensions ---
    db.init_app(app)
    
    # Auto-create tables in testing env to ensure CI stability
    if os.environ.get('APP_ENV') == 'testing':
        with app.app_context():
            db.create_all()

    migrate.init_app(app, db)
    csrf.init_app(app)
    limiter.init_app(app)
    mail.init_app(app)
    login_manager.init_app(app)
    oauth.init_app(app)

    # --- Clients ---
    global gemini_client, supabase_client
    
    gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if gemini_key:
        from app import extensions
        extensions.gemini_client = genai.Client(api_key=gemini_key)
        
    supa_url = os.environ.get("SUPABASE_URL")
    supa_key = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_KEY")
    if supa_url and supa_key:
        from app import extensions
        extensions.supabase_client = create_client(supa_url, supa_key)


    # --- Login Manager ---
    login_manager.login_view = 'auth.login'
    login_manager.login_message_category = 'info'
    
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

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

    from blueprints.testing import bp as testing_bp
    app.register_blueprint(testing_bp)
    
    from blueprints.whatsapp_api import bp as whatsapp_api_bp
    app.register_blueprint(whatsapp_api_bp)

    # --- Globals & Context Processors ---
    @app.context_processor
    def inject_now():
        import datetime
        return {'now': datetime.datetime.now()}

    # --- Global Routes (Optional, or moved to a core blueprint) ---
    @app.route('/')
    def index():
        from flask import render_template, redirect, url_for
        from flask_login import current_user
        import os
        
        # Get hero carousel images
        hero_dir = os.path.join(app.static_folder, 'images', 'hero_carousel')
        carousel_images = []
        if os.path.exists(hero_dir):
            carousel_images = sorted([f for f in os.listdir(hero_dir) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))])
            
        if current_user.is_authenticated:
            try:
                return redirect(url_for('dashboard'))
            except Exception:
                return render_template('landing.html', carousel_images=carousel_images)
        return render_template('landing.html', carousel_images=carousel_images)

    @app.route('/dashboard')
    def dashboard():
        from flask import redirect, url_for, flash
        from flask_login import current_user
        if not current_user.is_authenticated:
            return redirect(url_for('auth.login'))
            
        role = getattr(current_user, 'role', None)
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
            app.logger.error(f"Dashboard redirect failed for role {role}: {e}")
            flash("Dashboard is currently unavailable. Please try again later.", "error")
            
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

    @app.errorhandler(500)
    def handle_500(e):
        """Diagnostic error handler for production."""
        import traceback
        error_msg = traceback.format_exc()
        app.logger.error(f"Internal Server Error Traceback:\n{error_msg}")
        # DEBUG: Return traceback to browser for rapid troubleshooting
        return f"<h1>Internal Server Error</h1><pre>{error_msg}</pre>", 500

    # --- Rate Limiting Fixups ---
    # Re-apply rate limits on routes that were originally decorated in app.py
    # but moved to blueprints. We re-attach via the limiter API here.
    def _attach_limit(endpoint: str, rule: str):
        view = app.view_functions.get(endpoint)
        if view:
            app.view_functions[endpoint] = limiter.limit(rule)(view)

    _attach_limit('auth.forgot_password', "5 per hour")
    _attach_limit('auth.signup',          "5 per hour")
    _attach_limit('auth.verify',          "10 per 10 minutes")
    _attach_limit('auth.login',           "10 per minute")

    # Per-family-code shared limit for student PIN
    def _student_pin_limit(f):
        from flask import request, session
        from flask_limiter.util import get_remote_address
        def key_func():
            return session.get('family_access_code') or get_remote_address()
        return limiter.shared_limit("5 per minute", scope="student_pin", key_func=key_func)(f)

    _login_view = app.view_functions.get('auth.login')
    if _login_view:
        app.view_functions['auth.login'] = _student_pin_limit(_login_view)

    from blueprints.payment import bp as payment_bp
    app.register_blueprint(payment_bp)

    return app

