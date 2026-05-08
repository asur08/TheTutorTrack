"""
Auth blueprint: billing, pricing, password reset, oauth reconcile.

Routes here are mounted WITHOUT a url_prefix so the public paths stay identical
(/billing, /pricing, /forgot-password, etc.). However, endpoint NAMES change
from `billing` to `auth.billing` etc., so all `url_for(...)` calls in templates
and Python code must use the prefixed form.

Dependencies are imported lazily inside route functions to avoid circular
imports with app.py (which itself imports this module to register the
blueprint).

Routes still in app.py (pending migration):
  - signup, verify, login, logout
  - auth_google, auth_google_callback
  - setup_master
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, abort, session, current_app,
)
from flask_login import login_required, current_user, login_user, logout_user
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import SignatureExpired, BadSignature
from flask_mail import Message
import datetime
import os
import random
import string

bp = Blueprint('auth', __name__)


def is_admin_email(email):
    """Check if an email is in the ADMIN_EMAILS environment variable."""
    if not email:
        return False
    admin_emails = os.environ.get('ADMIN_EMAILS', '').lower().split(',')
    # Clean up whitespace and empty strings
    admin_emails = [e.strip() for e in admin_emails if e.strip()]
    
    # Fallback to hardcoded legacy admin if no env var is set
    if not admin_emails and email.lower() == 'tutortrackerai@gmail.com':
        return True
        
    return email.lower() in admin_emails


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------

@bp.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('auth.login'))


# ---------------------------------------------------------------------------
# Admin: master setup (gated by env-token)
# ---------------------------------------------------------------------------

@bp.route('/admin/setup-master', methods=['POST'])
@login_required
def setup_master():
    from app import db

    token = request.form.get('token', '')
    master_token = os.environ.get('MASTER_SETUP_TOKEN', '')
    if not master_token or token != master_token:
        abort(403)
    current_user.is_superadmin = True
    current_user.role = 'admin'
    current_user.is_approved = True
    db.session.commit()
    flash('Superadmin privileges granted.', 'success')
    return redirect(url_for('dashboard'))


@bp.route('/api/auth/reconcile', methods=['POST'])
@login_required
def auth_reconcile():
    """S7 FIX: Added @login_required + user can only reconcile their own account."""
    from app import db

    data = request.get_json()
    email = (data or {}).get('email', '').lower().strip()
    uuid = (data or {}).get('uuid')

    if not email or not uuid:
        return jsonify({'error': 'Missing email or uuid'}), 400

    if current_user.username != email:
        return jsonify({'error': 'Forbidden'}), 403

    current_user.uuid = uuid
    db.session.commit()
    return jsonify({'status': 'success', 'role': current_user.role})


@bp.route('/billing')
@login_required
def billing():
    from app import calculate_teacher_bill

    if current_user.role != 'teacher':
        flash('Only teachers can access the billing dashboard.', 'error')
        return redirect(url_for('dashboard'))

    bill_data = calculate_teacher_bill(current_user)
    return render_template('billing.html', bill=bill_data)


@bp.route('/pricing')
def pricing():
    return render_template('pricing.html')


@bp.route('/billing/pay')
@login_required
def billing_pay():
    from app import calculate_teacher_bill

    if current_user.role != 'teacher':
        abort(403)
    bill_data = calculate_teacher_bill(current_user)
    return render_template('pay.html', bill=bill_data)


@bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """Send password reset email. Rate-limited at registration time."""
    from app import User, send_reset_email, supabase_client

    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        user = User.query.filter_by(username=email).first()
        if user:
            try:
                send_reset_email(user)
            except Exception:
                pass  # Don't leak mail errors to user

            if supabase_client:
                try:
                    supabase_client.auth.reset_password_for_email(user.username)
                except Exception as e:
                    print(f"Supabase recovery email failed: {e}")

        flash('If an account exists with that email, a reset link has been sent.', 'info')
        return redirect(url_for('auth.forgot_password'))
    return render_template('forgot_password.html')


@bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    from app import db, ts, User

    try:
        email = ts.loads(token, salt='password-reset-salt', max_age=3600)
    except SignatureExpired:
        flash('Reset link has expired. Please request a new one.', 'error')
        return redirect(url_for('auth.login'))
    except BadSignature:
        flash('Invalid reset link.', 'error')
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        new_password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        # VULN-08 FIX: enforce minimum length at reset as well, so the rule
        # cannot be bypassed by skipping normal signup.
        if not new_password or len(new_password) < 8:
            flash('Password must be at least 8 characters.', 'error')
            return render_template('reset_password.html', token=token)
        if new_password != confirm_password:
            flash('Passwords do not match.', 'error')
            return render_template('reset_password.html', token=token)
        user = User.query.filter_by(username=email).first()
        if not user:
            flash('Account not found.', 'error')
            return redirect(url_for('auth.login'))
        user.password_hash = generate_password_hash(
            new_password, method='pbkdf2:sha256')
        db.session.commit()
        flash('Password updated successfully. Please sign in.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('reset_password.html', token=token)


# ---------------------------------------------------------------------------
# Signup / verify / login / OAuth (extracted from app.py — A1)
# ---------------------------------------------------------------------------

def _generate_unique_referral_code():
    from app import User
    while True:
        code = 'TCH-' + ''.join(random.choices(
            string.ascii_uppercase + string.digits, k=6))
        if not User.query.filter_by(referral_code=code).first():
            return code


def _generate_unique_teacher_id():
    from app import User
    offset = User.query.filter_by(role='teacher').count() + 1001
    candidate = f'TCH-{offset}'
    while User.query.filter_by(teacher_id=candidate).first():
        offset += 1
        candidate = f'TCH-{offset}'
    return candidate


@bp.route('/signup', methods=['GET', 'POST'])
def signup():
    """User registration. Rate-limit attached at blueprint registration."""
    from app import db, mail, User, _generate_student_code, log

    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method != 'POST':
        return render_template('signup.html')

    username = request.form.get('username')
    password = request.form.get('password')

    # VULN-08 FIX: enforce minimum password length at registration.
    if not password or len(password) < 8:
        flash('Password must be at least 8 characters.', 'error')
        return redirect(url_for('auth.signup'))

    if User.query.filter_by(username=username).first():
        flash('Username/Email already exists.', 'error')
        return redirect(url_for('auth.signup'))

    hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
    role = request.form.get('role', 'student')
    # S1 FIX: block admin self-signup.
    if role not in ('teacher', 'student', 'parent'):
        role = 'student'

    is_superadmin = False
    is_approved = True
    referral_code = None
    referred_by = request.form.get('referred_by', None)

    if is_admin_email(username):
        role = 'admin'
        is_superadmin = True
        is_approved = True

    teacher_id = None
    student_code = None
    parent_guardian_email = None
    age = None
    display_name = request.form.get('display_name')

    if role == 'teacher':
        is_approved = False
        referral_code = _generate_unique_referral_code()
        teacher_id = _generate_unique_teacher_id()

    elif role == 'student':
        student_code = _generate_student_code()
        parent_guardian_email = request.form.get('parent_guardian_email')
        try:
            age = int(request.form.get('age', 0))
            if age < 10 or age > 20:
                flash('Please enter a valid age between 10 and 20.', 'error')
                return redirect(url_for('auth.signup', role='student'))
        except ValueError:
            flash('Please enter a valid age.', 'error')
            return redirect(url_for('auth.signup', role='student'))

    otp = str(random.randint(100000, 999999))
    expiry = datetime.datetime.now() + datetime.timedelta(minutes=10)

    ai_credits = 50 if role == 'teacher' else 10

    trial_started_at = None
    trial_ends_at = None
    if role == 'teacher':
        trial_started_at = datetime.datetime.utcnow()
        trial_ends_at = trial_started_at + datetime.timedelta(days=90)

    new_user = User(
        username=username, password_hash=hashed_password, role=role,
        otp_code=otp, otp_expiry=expiry,
        is_superadmin=is_superadmin, is_approved=is_approved,
        referral_code=referral_code, referred_by=referred_by,
        teacher_id=teacher_id, ai_credits=ai_credits,
        trial_started_at=trial_started_at, trial_ends_at=trial_ends_at,
        student_code=student_code, parent_guardian_email=parent_guardian_email,
        age=age, display_name=display_name,
    )
    db.session.add(new_user)
    db.session.commit()

    try:
        msg = Message("Your TutorTrack AI Verification Code",
                      recipients=[username])
        msg.body = f"Your verification code is: {otp}. It expires in 10 minutes."
        mail.send(msg)
        flash('Verification code sent to your email.', 'success')
    except Exception as e:
        log.warning(f"signup email failed for {username}: {e}")
        flash('Failed to send verification email. Please contact support.', 'error')

    return redirect(url_for('auth.verify', user_id=new_user.id))


@bp.route('/verify/<int:user_id>', methods=['GET', 'POST'])
def verify(user_id):
    """OTP verification. Rate-limit attached at blueprint registration."""
    from app import db, mail, User, log

    user = User.query.get_or_404(user_id)
    if user.is_verified:
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        otp_input = request.form.get('otp')
        if (user.otp_code == otp_input and user.otp_expiry
                and datetime.datetime.now() <= user.otp_expiry):
            user.is_verified = True
            user.otp_code = None
            user.otp_expiry = None
            db.session.commit()

            # Notify parent for self-registered students
            if user.role == 'student' and user.parent_guardian_email:
                try:
                    msg = Message(
                        subject=f"{user.display_name or 'Your child'} just joined TutorTrack",
                        recipients=[user.parent_guardian_email],
                    )
                    msg.body = (
                        f"Hi,\n\n"
                        f"{user.display_name or 'Your child'} created a free TutorTrack "
                        f"account. Their dashboard activates once their teacher links them "
                        f"to a class.\n\n"
                        f"Create a parent account to monitor progress at: "
                        f"{url_for('auth.signup', role='parent', _external=True)}\n\n"
                        f"— TutorTrack AI Team"
                    )
                    mail.send(msg)
                except Exception as e:
                    log.warning(f"parent notification email failed: {e}")

            flash('Account verified successfully! You can now log in.', 'success')
            return redirect(url_for('auth.login'))
        flash('Invalid or expired OTP. Please try again.', 'error')

    return render_template('verify.html', user_id=user_id)


@bp.route('/login', methods=['GET', 'POST'])
def login():
    """Email/password and student-PIN login. Rate-limits attached at registration."""
    from app import db, mail, User, StudentProfile, log, is_safe_url

    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    next_url = request.args.get('next')

    if request.method != 'POST':
        host = request.host.lower()
        is_render_pr = '-pr-' in host and '.onrender.com' in host
        mock_enabled = is_render_pr or str(os.environ.get('ENABLE_MOCK_OAUTH', 'false')).lower() == 'true'
        return render_template('login.html', next=next_url, mock_enabled=mock_enabled)


    # Student PIN login (family code + PIN)
    if request.form.get('login_type') == 'student':
        family_code = request.form.get('family_access_code', '').strip().upper()
        pin = request.form.get('student_pin', '').strip()
        sp = StudentProfile.query.filter_by(family_access_code=family_code).first()
        if sp and sp.account_status == 'active' and sp.check_pin(pin):
            session.clear()
            session['student_profile_id'] = sp.id
            session['student_profile_name'] = sp.name
            return redirect(url_for('student_home'))
        flash('Invalid family code or PIN.', 'error')
        return redirect(url_for('auth.login'))

    username = request.form.get('username')
    password = request.form.get('password')
    user = User.query.filter_by(username=username).first()

    try:
        password_valid = user and check_password_hash(user.password_hash, password)
    except Exception as e:
        # S18 FIX: Log the actual error to help diagnose hashing issues (e.g. missing scrypt)
        log.error(f"Password check failed for user {username}: {e}")
        # Hash created with scrypt etc; force reset.
        flash(
            'Your account requires a password reset. Please use "Forgot password?" to set a new one.',
            'error',
        )
        return redirect(url_for('auth.login'))

    if not password_valid:
        flash('Invalid username or password.', 'error')
        return render_template('login.html', next=next_url)

    # Block suspended/deleted accounts
    if bool(getattr(user, 'is_suspended', False)) or (
        getattr(user, 'account_status', None) == 'deleted'
    ):
        flash('This account has been suspended or deleted. Please contact support.', 'error')
        return redirect(url_for('auth.login'))

    if not bool(user.is_verified):
        otp = str(random.randint(100000, 999999))
        user.otp_code = otp
        user.otp_expiry = datetime.datetime.now() + datetime.timedelta(minutes=10)
        db.session.commit()
        try:
            msg = Message(
                "Your TutorTrack AI Verification Code", recipients=[username])
            msg.body = f"Your new verification code is: {otp}. It expires in 10 minutes."
            mail.send(msg)
        except Exception as e:
            log.warning(f"login resend OTP email failed: {e}")
        flash('Please verify your account first. A new code has been sent.', 'error')
        return redirect(url_for('auth.verify', user_id=user.id))

    try:
        session.clear()
        
        # S1 FIX: Automatically promote existing users to admin if their email is in ADMIN_EMAILS
        if is_admin_email(user.username):
            user.is_superadmin = True
            user.role = 'admin'
            user.is_approved = True
            db.session.commit()
            
        login_user(user)
    except Exception as e:
        log.error(f"Login session creation failed for user {user.id}: {e}")
        flash('Login failed due to a server error. Please try again.', 'error')
        return redirect(url_for('auth.login'))

    # Redirect to 'next' if safe, else role-based dashboard
    if next_url and is_safe_url(next_url):
        return redirect(next_url)

    if user.role == 'student':
        return redirect(url_for('student_dashboard'))
    if user.role == 'parent':
        return redirect(url_for('parent_dashboard'))
    return redirect(url_for('dashboard'))


# ---------------------------------------------------------------------------
# Google OAuth
# ---------------------------------------------------------------------------

@bp.route('/auth/google')
def auth_google():
    from app import google_oauth, is_safe_url, log

    role = request.args.get('role', 'teacher')
    if role not in ('teacher', 'parent'):
        role = 'teacher'
    session['oauth_role'] = role

    next_url = request.args.get('next')
    if next_url:
        if is_safe_url(next_url):
            session['oauth_next'] = next_url
        else:
            log.warning(f"Unsafe next URL blocked in OAuth start: {next_url}")

    # Mock OAuth for PR Previews to bypass Google Redirect URI mismatch
    host = request.host.lower()
    is_render_pr = '-pr-' in host and '.onrender.com' in host
    is_preview = str(os.environ.get('IS_PULL_REQUEST')).lower() == 'true'
    mock_enabled = str(os.environ.get('ENABLE_MOCK_OAUTH', 'false')).lower() == 'true'
    
    # Trigger mock if explicitly enabled OR if we're clearly on a Render PR preview
    if (mock_enabled and (is_preview or os.environ.get('RENDER'))) or is_render_pr:
        log.info(f"Mock OAuth triggered for host: {host}. Redirecting to mock callback.")
        return redirect(url_for('auth.auth_mock_callback'))

    redirect_uri = url_for('auth.auth_google_callback', _external=True)
    return google_oauth.authorize_redirect(redirect_uri)


@bp.route('/auth/mock/callback')
def auth_mock_callback():
    """Bypasses Google OAuth for testing in PR previews."""
    from app import db, User, is_safe_url, log
    
    host = request.host.lower()
    is_render_pr = '-pr-' in host and '.onrender.com' in host
    mock_enabled = str(os.environ.get('ENABLE_MOCK_OAUTH', 'false')).lower() == 'true'
    is_preview = str(os.environ.get('IS_PULL_REQUEST')).lower() == 'true'
    
    if not (is_render_pr or (mock_enabled and (is_preview or os.environ.get('RENDER')))):
        abort(403)

    email = "preview-test@thetutortrack.com"
    log.info(f"Mock OAuth callback triggered for {email}")
    
    user = User.query.filter_by(username=email).first()
    if not user:
        role = session.pop('oauth_role', 'teacher')
        user = User(
            username=email,
            password_hash=generate_password_hash(
                os.urandom(32).hex(), method='pbkdf2:sha256'),
            role=role,
            is_verified=True,
            is_approved=True,
            display_name="Preview Test User"
        )
        if role == 'teacher':
            user.referral_code = _generate_unique_referral_code()
            user.teacher_id = _generate_unique_teacher_id()
        
        db.session.add(user)
        db.session.commit()
    
    next_url = session.pop('oauth_next', None)
    session.clear()
    login_user(user)
    flash(f"Logged in as {user.display_name} (Mock OAuth)", "info")
    
    if next_url and is_safe_url(next_url):
        return redirect(next_url)
    
    return redirect(url_for('dashboard'))


@bp.route('/auth/google/callback')
def auth_google_callback():
    from app import db, google_oauth, User, is_safe_url, log

    try:
        token = google_oauth.authorize_access_token()
        user_info = token.get('userinfo') or google_oauth.userinfo()
        email = user_info.get('email', '').lower().strip()
        if not email:
            flash('Google did not return an email address.', 'error')
            return redirect(url_for('auth.login'))

        user = User.query.filter_by(username=email).first()
        if not user:
            role = session.pop('oauth_role', 'teacher')
            is_superadmin = False
            is_approved = True
            referral_code = None
            teacher_id = None

            if is_admin_email(email):
                role = 'admin'
                is_superadmin = True

            if role == 'teacher':
                is_approved = False
                referral_code = _generate_unique_referral_code()
                teacher_id = _generate_unique_teacher_id()

            ai_credits = 50 if role == 'teacher' else 10

            trial_started_at = None
            trial_ends_at = None
            if role == 'teacher':
                trial_started_at = datetime.datetime.utcnow()
                trial_ends_at = trial_started_at + datetime.timedelta(days=90)

            user = User(
                username=email,
                password_hash=generate_password_hash(
                    os.urandom(32).hex(), method='pbkdf2:sha256'),
                role=role,
                is_verified=True,
                is_superadmin=is_superadmin,
                is_approved=is_approved,
                referral_code=referral_code,
                teacher_id=teacher_id,
                ai_credits=ai_credits,
                trial_started_at=trial_started_at,
                trial_ends_at=trial_ends_at,
            )
            user.app_metadata = {'provider': 'google'}
            db.session.add(user)
            db.session.commit()
        else:
            session.pop('oauth_role', None)
            meta = user.app_metadata or {}
            if not meta.get('provider'):
                meta['provider'] = 'google'
                user.app_metadata = meta
                db.session.commit()
                
            # Promotion for existing users via Google OAuth as well
            if is_admin_email(email):
                user.is_superadmin = True
                user.role = 'admin'
                user.is_approved = True
                db.session.commit()

        if bool(getattr(user, 'is_suspended', False)):
            flash('Your account has been suspended.', 'error')
            return redirect(url_for('auth.login'))

        next_url = session.pop('oauth_next', None)
        session.clear()
        login_user(user)

        if next_url and is_safe_url(next_url):
            return redirect(next_url)

        if user.role == 'student':
            return redirect(url_for('student_dashboard'))
        if user.role == 'parent':
            return redirect(url_for('parent_dashboard'))
        return redirect(url_for('dashboard'))
    except Exception as e:
        log.error(f"Google OAuth callback failed: {e}", exc_info=True)
        flash('Google sign-in failed. Please try again.', 'error')
        return redirect(url_for('auth.login'))
