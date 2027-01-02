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
    url_for, flash, jsonify, abort, session, current_app, g,
)
from flask_login import login_required, current_user, login_user, logout_user
from sqlalchemy.orm.attributes import flag_modified
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import SignatureExpired, BadSignature
from flask_mail import Message
import datetime
import hashlib
import hmac
import logging
import os
import secrets
import string

from app.helpers import is_internal_address, normalise_phone, phone_holders, queue_analytics_event, safe_commit, same_phone, validate_password_strength
from app.extensions import db, limiter
from app.security import (
    client_ip,
    ALLOWED_SIGNUP_ROLES,
    AUTH_RECONCILE_ALLOWED_FIELDS,
    OAUTH_START_ALLOWED_FIELDS,
    ONBOARDING_ALLOWED_FIELDS,
    SIGNUP_ALLOWED_FIELDS,
    STUDENT_ONBOARDING_ALLOWED_FIELDS,
    enforce_allowlist,
)
from authlib.integrations.base_client.errors import MismatchingStateError
from app.helpers import public_base_url, public_url  # noqa: E402

log = logging.getLogger(__name__)

bp = Blueprint('auth', __name__)


# ---------------------------------------------------------------------------
# SEC-H2 / SEC-M1: per-account failure lockout, stored in the database so it
# holds across server processes and internet addresses (rate limits alone are
# per-address and per-process).
# ---------------------------------------------------------------------------
_SELF_SERVE_TRIAL_PLANS = frozenset({'starter', 'pro_lite', 'pro', 'pro_whatsapp'})


def _recent_failures(action: str, key: str, window_minutes: int, status: str = 'failed') -> int:
    from app.models import AuditLog
    since = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(minutes=window_minutes)
    return AuditLog.query.filter(
        AuditLog.action == action,
        AuditLog.status == status,
        AuditLog.details == key,
        AuditLog.timestamp >= since,
    ).count()


def _record_failure(action: str, key: str, user_id=None, status: str = 'failed') -> None:
    from app.models import AuditLog
    try:
        db.session.add(AuditLog(
            user_id=user_id, action=action, status=status, details=key,
            ip_address=(request.remote_addr or '')[:45],
        ))
        db.session.commit()
    except Exception:
        db.session.rollback()



# ---------------------------------------------------------------------------
# One way to finish a login (audit point 13)
# ---------------------------------------------------------------------------
# Password, Google, student-code and parent-code logins each had their own
# copy of these steps, and the copies had drifted: Google skipped the
# institute redirect and the active persona, password login skipped the
# minor-consent check, and every teacher login sent a paid WhatsApp welcome.

_DEVICE_COOKIE = 'tt_device'


def _known_on_this_device() -> list:
    """Accounts that signed in with their password or PIN in this browser."""
    from itsdangerous import BadData, URLSafeTimedSerializer
    try:
        names = URLSafeTimedSerializer(current_app.secret_key).loads(
            request.cookies.get(_DEVICE_COOKIE, ''), salt=_DEVICE_COOKIE, max_age=90 * 86400)
        return [str(n) for n in names][:10]
    except BadData:
        return []


def _remember_device(name: str) -> None:
    from flask import after_this_request
    from itsdangerous import URLSafeTimedSerializer
    names = [name, *(n for n in _known_on_this_device() if n != name)][:10]
    value = URLSafeTimedSerializer(current_app.secret_key).dumps(names, salt=_DEVICE_COOKIE)

    @after_this_request
    def _set(response):
        response.set_cookie(_DEVICE_COOKIE, value, max_age=90 * 86400, httponly=True, samesite='Lax',
                            secure=bool(current_app.config.get('SESSION_COOKIE_SECURE')))
        return response


def _guess_key(name: str) -> str:
    """Wrong tries are counted per account. A browser that signed in before
    has its own count, so a stranger's guesses can't lock the owner out."""
    return f'{name}|known' if name in _known_on_this_device() else name


def _start_session(user, extra=None):
    """Fresh session (no fixation), log in, set the active persona."""
    if not user.is_active_account:
        flash('Account requires update. Please check your email or contact support.', 'error')
        abort(redirect(url_for('auth.login')))
    session.clear()
    session.pop('impersonator_id', None)
    session.pop('impersonator_mark', None)
    login_user(user)
    session['active_persona'] = 'teacher' if user.role in ('teacher', 'admin') else user.role
    for key, value in (extra or {}).items():
        session[key] = value


def _join_page(user, join_code):
    """Page that asks the teacher whether to join, or None.

    A code can come from a link somebody else made, so signing in never sends
    a request by itself."""
    join_code = (join_code or '').strip().upper()
    from app.plan_limits import institutes_enabled
    if not institutes_enabled() or not join_code or user.role not in ('teacher', 'admin') or user.primary_institute_id:
        return None
    return url_for('institute.join_by_code', code=join_code)


def _google_owns(user_info, email) -> bool:
    """True if Google itself runs this address (Gmail or Google Workspace).

    For any other address Google only knows who owned it once."""
    domain = email.rpartition('@')[2]
    return domain in ('gmail.com', 'googlemail.com') or str(user_info.get('hd') or '').lower() == domain


def _send_teacher_welcome_once(user):
    """WhatsApp welcome on a teacher's first login only (it was every login,
    and each template message costs money)."""
    if user.role not in ('teacher', 'admin') or not user.phone_number:
        return
    meta = user.app_metadata or {}
    if meta.get('welcome_whatsapp_sent'):
        return
    try:
        from app.services.whatsapp_service import whatsapp_service
        if whatsapp_service.send_teacher_welcome(user.phone_number, user.display_name or "Educator"):
            meta['welcome_whatsapp_sent'] = True
            user.app_metadata = meta
            safe_commit()
    except Exception as wa_err:  # noqa: BLE001
        log.warning("Teacher login WhatsApp notification: %s", wa_err)


def _login_destination(user, next_url=None, login_type=None):
    """Where a freshly logged-in user goes, the same for every login type."""
    from app import is_safe_url

    if user.role == 'student':
        needs_age_gate = not getattr(user, 'has_completed_profile_onboarding', False)
        needs_minor_consent = (
            getattr(user, 'age', None) is not None
            and user.age < 18
            and not getattr(user, 'consent_granted', False)
        )
        if needs_age_gate or needs_minor_consent:
            return url_for('auth.student_onboarding')

    if next_url and is_safe_url(next_url):
        return next_url

    if user.role == 'student':
        return url_for('student.student_dashboard')
    if user.role == 'parent':
        return url_for('parent.parent_dashboard')

    from app.plan_limits import institutes_enabled
    if institutes_enabled() and (login_type == 'institute' or user.institute_admin_of is not None):
        if user.role not in ('teacher', 'admin'):
            flash('Only teachers or administrators can manage an institute.', 'error')
            return url_for('auth.login', tab='institute')
        if user.institute_admin_of is not None:
            return url_for('institute.dashboard')
        flash("Welcome! Let's get started by setting up your Institute.", 'success')
        return url_for('institute.create')

    return url_for('dashboard')


def is_admin_email(email):
    """Check if an email is in the ADMIN_EMAILS environment variable."""
    if not email:
        return False
    admin_emails = os.environ.get('ADMIN_EMAILS', '').lower().split(',')
    # Clean up whitespace and empty strings
    admin_emails = [e.strip() for e in admin_emails if e.strip()]

    # L3 FIX: removed hardcoded admin email fallback — all admins must
    # be declared via the ADMIN_EMAILS env var.
    return email.lower() in admin_emails


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------

@bp.route('/logout')
def logout():
    # A copy of this session must stop working too. Not while an admin is
    # looking at somebody else's account: that person stays signed in.
    if current_user.is_authenticated and not session.get('impersonator_id'):
        current_user.session_token = secrets.token_hex(16)
        safe_commit()
    logout_user()
    session.clear()
    flash('You have been logged out safely.', 'info')
    return redirect(url_for('auth.login', clear_cache=1))



# ---------------------------------------------------------------------------
# Admin: master setup (gated by env-token)
# ---------------------------------------------------------------------------

@bp.route('/admin/setup-master', methods=['POST'])
@login_required
@limiter.limit("5 per hour")
def setup_master():
    from app import db
    from app.models import AuditLog

    # SEC-L1: this is only for creating the very first admin. Once any
    # superadmin exists the page is gone, so it can't serve as a back door.
    from app.models import User as _User
    if _User.query.filter_by(is_superadmin=True).first() is not None:
        abort(404)

    token = request.form.get('token', '')
    master_token = os.environ.get('MASTER_SETUP_TOKEN', '')

    ip_addr = client_ip()
    user_agent = request.headers.get('User-Agent', '')

    if not master_token or not hmac.compare_digest(token, master_token):
        log_entry = AuditLog(
            user_id=current_user.id if current_user.is_authenticated else None,
            action="superadmin_privilege_escalation",
            ip_address=ip_addr,
            user_agent=user_agent,
            status="failed",
            details="Invalid master setup token supplied."
        )
        db.session.add(log_entry)
        safe_commit()
        abort(403)

    current_user.is_superadmin = True
    current_user.role = 'admin'
    current_user.is_approved = True
    # Sessions opened before the promotion must not become admin sessions.
    current_user.end_all_sessions()
    session['_sess_tok'] = current_user.session_token

    log_entry = AuditLog(
        user_id=current_user.id,
        action="superadmin_privilege_escalation",
        ip_address=ip_addr,
        user_agent=user_agent,
        status="success",
        details="Superadmin privileges granted via setup-master endpoint."
    )
    db.session.add(log_entry)

    if not safe_commit('Superadmin privileges granted.'):
        return redirect(url_for('dashboard'))
    return redirect(url_for('dashboard'))


@bp.route('/api/auth/reconcile', methods=['POST'])
@enforce_allowlist(AUTH_RECONCILE_ALLOWED_FIELDS, strict_json_unknown=True)
def auth_reconcile():
    """Harden auth reconcile with manual auth check and strict validation."""
    import re

    if not current_user.is_authenticated:
        return jsonify({'error': 'Unauthenticated'}), 401

    data = getattr(g, 'safe_payload', None) or {}
    email = str(data.get('email', '')).lower().strip()
    uuid = str(data.get('uuid', '')).strip()

    # Input Validation
    if not email or not uuid:
        return jsonify({'error': 'Missing email or uuid'}), 400

    if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
        return jsonify({'error': 'Invalid email format'}), 400

    if len(uuid) < 8: # Basic length check for UUID/Provider IDs
        return jsonify({'error': 'Invalid uuid format'}), 400

    if current_user.username != email:
        return jsonify({'error': 'Forbidden: You can only reconcile your own account'}), 403

    current_user.uuid = uuid
    if not safe_commit():
        return jsonify({'error': 'Database error'}), 500
    return jsonify({'status': 'success', 'role': current_user.role})


@bp.route('/billing')
@login_required
def billing():
    from app import calculate_teacher_bill
    from app.plan_limits import ai_credit_pack
    from services.whatsapp_quota_service import get_user_whatsapp_status
    from app.services.payment_service import payment_service

    if current_user.role != 'teacher':
        flash('Only teachers can access the billing dashboard.', 'error')
        return redirect(url_for('dashboard'))

    bill_data = calculate_teacher_bill(current_user)
    whatsapp_status = get_user_whatsapp_status(current_user)
    razorpay_key_id = payment_service.key_id or current_app.config.get('RAZORPAY_KEY_ID', '')
    return render_template(
        'billing.html',
        bill=bill_data,
        whatsapp_status=whatsapp_status,
        razorpay_key_id=razorpay_key_id,
        ai_pack=ai_credit_pack(),
    )


@bp.route('/pricing')
def pricing():
    return render_template('pricing.html')


@bp.route('/app/pricing')
@login_required
def app_pricing():
    """Authenticated pricing page with Razorpay checkout."""
    plan_param = request.args.get('plan')
    return render_template('app_pricing.html', requested_plan=plan_param)


@bp.route('/app/plan/start-free', methods=['POST'])
@login_required
def start_free_plan():
    """Use a paid plan now, without paying, while the account is free."""
    from app.plan_limits import PLAN_CONFIG, switch_plan_while_free

    plan = request.form.get('plan', '')
    if current_user.role != 'teacher':
        abort(403)
    if plan not in ('pro_lite', 'pro_whatsapp'):
        flash('Please choose a plan from the list.', 'error')
    elif not current_user.is_trial_eligible:
        flash('Your free time has ended. Pay for the plan to use it.', 'error')
    else:
        switch_plan_while_free(current_user, plan)
        if safe_commit():
            flash(f"You are on {PLAN_CONFIG[plan]['display_name']} now. There is nothing to pay.", 'success')
            return redirect(url_for('auth.billing'))
        flash('The plan did not change. Please try again.', 'error')
    return redirect(url_for('auth.app_pricing'))


@bp.route('/billing/pay')
@login_required
def billing_pay():
    from app import calculate_teacher_bill

    if current_user.role != 'teacher':
        abort(403)
    bill_data = calculate_teacher_bill(current_user)
    return render_template('pay.html', bill=bill_data)


@bp.route('/forgot-password', methods=['GET', 'POST'])
@limiter.limit("3 per hour")
def forgot_password():
    """Send password reset email. Rate-limited at registration time."""
    from app import User, send_reset_email, supabase_client

    if request.method == 'POST':
        from app.services.turnstile_service import verify_turnstile
        is_human, bot_err = verify_turnstile()
        if not is_human:
            flash(bot_err, 'error')
            return redirect(url_for('auth.forgot_password'))

        email = request.form.get('email', '').strip()
        user = User.query.filter(db.func.lower(User.username) == (email or '').strip().lower()).first()
        if user:
            try:
                send_reset_email(user)
            except Exception:
                pass  # Don't leak mail errors to user

            if supabase_client:
                try:
                    supabase_client.auth.reset_password_for_email(user.username)
                except Exception as e:
                    log.warning(f"Supabase recovery email failed: {e}")

        flash('If an account exists with that email, a reset link has been sent.', 'info')
        return redirect(url_for('auth.forgot_password'))
    return render_template('forgot_password.html')


@bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    from app import ts, User

    try:
        data = ts.loads(token, salt='password-reset-salt', max_age=3600)
    except SignatureExpired:
        flash('Reset link has expired. Please request a new one.', 'error')
        return redirect(url_for('auth.login'))
    except BadSignature:
        flash('Invalid reset link.', 'error')
        return redirect(url_for('auth.login'))

    # SEC-M3: single-use links. The token must match the account's current
    # password hash, so a used (or older) link no longer works.
    if not isinstance(data, dict):
        flash('This reset link is no longer valid. Please request a new one.', 'error')
        return redirect(url_for('auth.forgot_password'))
    email = data.get('e')
    reset_user = User.query.filter(db.func.lower(User.username) == (email or '').strip().lower()).first()
    if not reset_user or not hmac.compare_digest(str(data.get('h', '')), (reset_user.password_hash or '')[-16:]):
        flash('This reset link has already been used. Please request a new one.', 'error')
        return redirect(url_for('auth.forgot_password'))

    if request.method == 'POST':
        new_password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        # VULN-08 FIX: enforce strength at reset as well.
        is_strong, pw_error = validate_password_strength(new_password)
        if not is_strong:
            flash(pw_error, 'error')
            return render_template('reset_password.html', token=token)
        if new_password != confirm_password:
            flash('Passwords do not match.', 'error')
            return render_template('reset_password.html', token=token)
        user = User.query.filter(db.func.lower(User.username) == (email or '').strip().lower()).first()
        if not user:
            flash('Account not found.', 'error')
            return redirect(url_for('auth.login'))
        user.password_hash = generate_password_hash(
            new_password, method='pbkdf2:sha256')
        user.session_token = secrets.token_hex(16)
        if not safe_commit('Password updated successfully. Please sign in.'):
            return render_template('reset_password.html', token=token)
        return redirect(url_for('auth.login'))

    return render_template('reset_password.html', token=token)


# ---------------------------------------------------------------------------
# Signup / verify / login / OAuth (extracted from app.py — A1)
# ---------------------------------------------------------------------------

def _send_parental_consent_email(student_user):
    """Send DPDP Act 2023 parental notification & consent approval link for minor students."""
    if not student_user or not student_user.parent_guardian_email:
        return
    from app import ts, send_email_async

    parent_email = student_user.parent_guardian_email.strip()
    is_minor = student_user.age is None or student_user.age < 18
    consent_block = ""
    if is_minor:
        token = ts.dumps(
            {
                "student_id": student_user.id,
                "parent_email": parent_email.lower(),
            },
            salt="dpdp-parent-consent",
        )
        consent_url = public_url("auth.parent_consent_verify", token=token)
        consent_block = (
            f"Under India's Digital Personal Data Protection (DPDP) Act, parental "
            f"consent is required before a student under 18 can access their account.\n\n"
            f"Approve & Grant Parental Consent here:\n{consent_url}\n\n"
        )

    msg = Message(
        subject=f"{student_user.display_name or 'Your child'} just joined The Tutor Track",
        recipients=[parent_email],
    )
    msg.body = (
        f"Hi,\n\n"
        f"{student_user.display_name or 'Your child'} created a free The Tutor Track "
        f"account.\n\n"
        f"{consent_block}"
        f"Create a parent account to monitor progress at: "
        f"{public_url('auth.signup', role='parent')}\n\n"
        f"— The Tutor Track Team\n\n"
        f"You are receiving this email because you have an account with The Tutor Track, "
        f"a software product operated by Common Man Ventures, Eroor North, Tripunithura, Kochi, Kerala, India."
    )
    send_email_async(msg)


def _generate_unique_referral_code():
    from app import User
    while True:
        code = 'TCH-' + ''.join(secrets.choice(
            string.ascii_uppercase + string.digits) for _ in range(6))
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
@limiter.limit("5 per hour")
@enforce_allowlist(SIGNUP_ALLOWED_FIELDS, allowed_roles=ALLOWED_SIGNUP_ROLES)
def signup():
    """User registration. Rate-limit attached at blueprint registration."""
    from app import db, User, _generate_student_code, send_email_async

    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method != 'POST':
        return render_template('signup.html',
                               invite_token=request.args.get('invite_token'),
                               prefill_email=request.args.get('email'))

    from app.services.turnstile_service import verify_turnstile
    is_human, bot_err = verify_turnstile()
    if not is_human:
        if request.is_json:
            return jsonify({'success': False, 'error': bot_err}), 400
        flash(bot_err, 'error')
        return redirect(url_for('auth.signup'))

    payload = getattr(g, 'safe_payload', None) or {}
    username = (payload.get('username') or payload.get('email') or '').strip().lower()
    password = payload.get('password')

    if not username:
        if request.is_json:
            return jsonify({'success': False, 'error': 'Email/username is required.'}), 400
        flash('Email/username is required.', 'error')
        return redirect(url_for('auth.signup'))

    if is_internal_address(username) and not is_admin_email(username):
        err = 'Please use your own email address.'
        if request.is_json:
            return jsonify({'success': False, 'error': err}), 400
        flash(err, 'error')
        return redirect(url_for('auth.signup'))

    # VULN-08 FIX: enforce password strength at registration.
    is_strong, pw_error = validate_password_strength(password)
    if not is_strong:
        if request.is_json:
            return jsonify({'success': False, 'error': pw_error}), 400
        flash(pw_error, 'error')
        return redirect(url_for('auth.signup'))

    # Pages always send the second password; apps that don't may leave it out.
    confirm_password = payload.get('confirm_password')
    if confirm_password is not None and confirm_password != password:
        err = 'The two passwords are not the same. Please type them again.'
        if request.is_json:
            return jsonify({'success': False, 'error': err}), 400
        flash(err, 'error')
        return redirect(url_for('auth.signup', role=str(payload.get('role') or 'student')))

    if User.query.filter(db.func.lower(User.username) == username).first():
        if request.is_json:
            return jsonify({'success': False, 'error': 'Username/Email already exists.'}), 409
        flash('Username/Email already exists.', 'error')
        return redirect(url_for('auth.signup'))

    hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
    role = str(payload.get('role') or 'student').strip().lower()
    # S1 FIX: block admin self-signup (defense-in-depth alongside @enforce_allowlist).
    if role not in ALLOWED_SIGNUP_ROLES:
        role = 'student'

    is_superadmin = False
    is_approved = True
    referral_code = None
    referred_by = (str(payload.get('referred_by') or payload.get('ref') or request.args.get('ref') or '')).strip() or None

    if is_admin_email(username):
        role = 'admin'
        is_superadmin = True
        is_approved = True

    teacher_id = None
    student_code = None
    parent_guardian_email = None
    age = None
    display_name = payload.get('display_name') or payload.get('name')
    upi_id = str(payload.get('upi_id') or '').strip() or None

    if role == 'teacher':
        referral_code = _generate_unique_referral_code()
        teacher_id = _generate_unique_teacher_id()

    elif role == 'student':
        import re as _re
        student_code = _generate_student_code()
        parent_guardian_email = str(payload.get('parent_guardian_email') or '').strip().lower() or None
        try:
            age = int(payload.get('age') or 0)
            if age < 10 or age > 20:
                if request.is_json:
                    return jsonify({'success': False, 'error': 'Please enter a valid age between 10 and 20.'}), 400
                flash('Please enter a valid age between 10 and 20.', 'error')
                return redirect(url_for('auth.signup', role='student'))
        except (ValueError, TypeError):
            if request.is_json:
                return jsonify({'success': False, 'error': 'Please enter a valid age.'}), 400
            flash('Please enter a valid age.', 'error')
            return redirect(url_for('auth.signup', role='student'))

        if age < 18:
            if not parent_guardian_email or not _re.match(r"[^@]+@[^@]+\.[^@]+", parent_guardian_email):
                err = 'Parent or guardian email is required for students under 18.'
                if request.is_json:
                    return jsonify({'success': False, 'error': err}), 400
                flash(err, 'error')
                return redirect(url_for('auth.signup', role='student'))
            if parent_guardian_email == username.lower():
                err = 'Parent/guardian email must be different from the student email.'
                if request.is_json:
                    return jsonify({'success': False, 'error': err}), 400
                flash(err, 'error')
                return redirect(url_for('auth.signup', role='student'))

    otp = str(secrets.randbelow(900000) + 100000)
    expiry = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) + datetime.timedelta(minutes=10)

    # Determine starting plan from URL param (set when coming from pricing page CTA)
    from app.free_period import free_until
    from app.plan_limits import get_ai_credits_for_plan
    requested_plan = request.args.get('plan', 'starter').lower()
    # SEC-H3: only the individual tutor plans can be trialled from a link;
    # paid plans end with the free period unless paid (see free_period).
    if requested_plan not in _SELF_SERVE_TRIAL_PLANS:
        requested_plan = 'starter'
    initial_plan = requested_plan if role == 'teacher' else 'starter'
    ai_credits = get_ai_credits_for_plan(initial_plan) if role == 'teacher' else 10

    trial_started_at = None
    trial_ends_at = None
    if role == 'teacher':
        trial_started_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
        trial_ends_at = free_until(trial_started_at)

    new_user = User(
        username=username, password_hash=hashed_password, role=role,
        otp_code=otp, otp_expiry=expiry,
        is_superadmin=is_superadmin, is_approved=is_approved,
        referral_code=referral_code, referred_by=referred_by,
        teacher_id=teacher_id, ai_credits=ai_credits,
        plan_type=initial_plan,
        trial_started_at=trial_started_at, trial_ends_at=trial_ends_at,
        student_code=student_code, parent_guardian_email=parent_guardian_email,
        age=age, display_name=display_name, upi_id=upi_id,
    )
    db.session.add(new_user)
    if not safe_commit():
        if request.is_json:
            return jsonify({'success': False, 'error': 'Registration failed. Please try again.'}), 500
        flash('Registration failed. Please try again.', 'error')
        return redirect(url_for('auth.signup'))

    if role == 'teacher' and referred_by:
        try:
            from app.services.referral_service import ReferralService
            if ReferralService.is_founding_coupon(referred_by):
                ReferralService.apply_founding_coupon(new_user)
            else:
                ReferralService.link_teacher_referral(new_user, referred_by)
        except Exception as ref_err:
            log.warning(f"Failed to link teacher referral for user {new_user.id}: {ref_err}")

    try:
        msg = Message("Your The Tutor Track Verification Code",
                      recipients=[username])
        msg.body = (
            f"Your verification code is: {otp}. It expires in 10 minutes.\n\n"
            f"You are receiving this email because you have an account with The Tutor Track, "
            f"a software product operated by Common Man Ventures, Eroor North, Tripunithura, Kochi, Kerala, India."
        )
        send_email_async(msg)
        flash('Verification code sent to your email.', 'success')
    except Exception as e:
        log.warning(f"signup email failed for {username}: {e}")
        flash('Failed to send verification email. Please contact support.', 'error')

    join_code = str(payload.get('join_code') or '').strip().upper()
    invite_token = payload.get('invite_token') or request.args.get('invite_token')
    params = {'user_id': new_user.id}
    session['verify_user_id'] = new_user.id
    if invite_token:
        params['invite_token'] = invite_token
    if join_code:
        params['join_code'] = join_code
    if role != 'student':
        queue_analytics_event(
            "signup_started",
            {"role": role, "plan": initial_plan, "method": "email"},
        )
    if request.is_json:
        return jsonify({
            'success': True,
            'user_id': new_user.id,
            'role': new_user.role,
            'verify_url': url_for('auth.verify', **params),
        }), 201
    return redirect(url_for('auth.verify', **params))


@bp.route('/verify/<int:user_id>', methods=['GET', 'POST'])
@limiter.limit("10 per 10 minutes")
def verify(user_id):
    """OTP verification. Rate-limit attached at blueprint registration."""
    from app import User

    user = User.query.get_or_404(user_id)
    if user.is_verified:
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        # Only the browser that signed up, or gave the password, may try codes.
        if session.get('verify_user_id') != user.id:
            flash('Please sign in to get a new code.', 'error')
            return redirect(url_for('auth.login'))
        otp_input = request.form.get('otp')
        # SEC-M1: 5 wrong codes per account per hour, then the code is void.
        if _recent_failures('email_otp_failed', str(user.id), 60) >= 5:
            user.otp_code = None
            safe_commit()
            flash('Too many wrong codes. Please sign in again to get a new code later.', 'error')
            return render_template('verify.html', user_id=user_id)
        if (user.otp_code and otp_input
                and hmac.compare_digest(user.otp_code, otp_input)
                and user.otp_expiry
                and datetime.datetime.now(datetime.UTC).replace(tzinfo=None) <= user.otp_expiry):
            session.pop('verify_user_id', None)
            user.is_verified = True
            user.otp_code = None
            user.otp_expiry = None
            if not safe_commit():
                flash('Verification failed. Please try again.', 'error')
                return redirect(url_for('auth.verify', user_id=user_id))

            if user.role != 'student':
                queue_analytics_event(
                    "signup_completed",
                    {
                        "role": user.role,
                        "plan": user.plan_type or "starter",
                        "method": "email_otp",
                    },
                )

            # Run risk-based verification for teacher signups
            if user.role == 'teacher':
                try:
                    from app.services.user_verification_service import UserVerificationService
                    vr = UserVerificationService.evaluate_registration({
                        'user_id': user.id,
                        'email': user.username,
                        'email_verified': True,
                        'phone_number': '',
                        'name': user.display_name or user.username,
                        'coaching_name': user.institute_name or '',
                        'signup_source': 'Email/Password',
                    })
                    meta = dict(user.app_metadata or {})
                    meta['verification_status'] = vr['assigned_status']
                    meta['risk_assessment'] = vr['risk_assessment']
                    meta['verification_reasoning'] = vr['reasoning']
                    user.app_metadata = meta
                    user.account_status = vr['assigned_status'].lower()
                    # Auto-approve teachers upon completing email OTP verification
                    user.is_approved = True
                    safe_commit()
                    log.info(
                        "UserVerification[email/otp]: user=%s status=%s risk=%s",
                        user.username, vr['assigned_status'], vr['risk_assessment']
                    )
                except Exception as _vr_err:
                    log.warning("UserVerification skipped for %s: %s", user.username, _vr_err)

            # Notify parent / dispatch DPDP parental consent link for self-registered students
            if user.role == 'student' and user.parent_guardian_email:
                try:
                    _send_parental_consent_email(user)
                except Exception as e:
                    log.warning(f"parent notification email failed: {e}")

            # Invitations and codes are confirmed on their own page after login.
            flash('Account verified successfully! You can now log in.', 'success')
            invite_token, join_code = request.args.get('invite_token'), request.args.get('join_code')
            if invite_token:
                return redirect(url_for('auth.login', next=url_for('institute.join', token=invite_token)))
            if join_code and user.role == 'teacher':
                return redirect(url_for('auth.login', next=url_for('institute.join_by_code', code=join_code)))
            return redirect(url_for('auth.login'))
        _record_failure('email_otp_failed', str(user.id), user.id)
        flash('Invalid or expired OTP. Please try again.', 'error')

    return render_template('verify.html', user_id=user_id)


@bp.route('/api/auth/institute/lookup', methods=['GET'])
@limiter.limit("10 per minute; 100 per hour")  # SEC-C5: stop code guessing
def api_institute_lookup():
    """Lookup an active institute by join_code for institutional login branding."""
    from app.models import Institute
    from app.plan_limits import institutes_enabled
    if not institutes_enabled():
        return jsonify({'success': False, 'error': 'Institute not found or inactive'}), 404
    code = request.args.get('code', '').strip().upper()
    if not code:
        return jsonify({'success': False, 'error': 'Code is required'}), 400
    inst = Institute.query.filter_by(join_code=code).first()
    if not inst or not inst.is_active:
        return jsonify({'success': False, 'error': 'Institute not found or inactive'}), 404
    return jsonify({
        'success': True,
        'institute': {
            'id': inst.id,
            'name': inst.name,
            'logo_url': inst.logo_url,
            'address': inst.address,
            'join_code': inst.join_code,
        }
    }), 200


def _login_name_key():
    """Counts tries per account typed in, so one child guessing doesn't lock
    out everyone else on the centre's Wi-Fi."""
    from flask_limiter.util import get_remote_address
    who = request.form.get('family_access_code') or request.form.get('username') or ''
    return f"{get_remote_address()}|{who.strip().lower()[:120]}"


# Only sending the form counts. Opening the page is free.
@bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("10 per minute", key_func=_login_name_key, methods=['POST'])
@limiter.limit("30 per minute", methods=['POST'])
def login():
    """Email/password, institute, and student-PIN login. Rate-limits attached at registration."""
    from app import User, StudentProfile

    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    next_url = request.args.get('next')

    if request.method != 'POST':
        return render_template('login.html', next=next_url)

    from app.services.turnstile_service import verify_turnstile
    is_human, bot_err = verify_turnstile()
    if not is_human:
        flash(bot_err, 'error')
        return render_template('login.html', next=next_url)

    login_type = request.form.get('login_type')

    # Student PIN login (family code + PIN)
    if login_type == 'student':
        family_code = request.form.get('family_access_code', '').strip().upper()
        pin = request.form.get('student_pin', '').strip()
        back = redirect(url_for('auth.login', tab='student'))
        # A PIN is only 4 digits. Stop guesses for a code after 5 wrong tries
        # in an hour, whatever address they come from.
        guess_key = _guess_key(family_code[:50])
        if _recent_failures('student_pin_failed', guess_key, 60) >= 5:
            flash('Too many wrong tries. Please wait one hour, or ask your teacher for help.', 'error')
            return back
        sp = StudentProfile.query.filter_by(family_access_code=family_code).first()
        if sp and sp.account_status == 'active' and sp.check_pin(pin):
            session.clear()

            # Ensure dynamic student user is loaded or initialized so @login_required routes pass
            student_username = f"student_{sp.id}@thetutortrack.com"
            student_user = db.session.get(User, sp.student_user_id) if sp.student_user_id else None
            if not student_user:
                student_user = User.query.filter_by(username=student_username).first()
            # A PIN only ever opens a student account.
            if student_user and student_user.role != 'student':
                log.error("Student login for profile %s points at a non-student account", sp.id)
                flash('We could not sign you in. Please ask your teacher for help.', 'error')
                return back
            if not student_user:
                import os
                from app.helpers import _generate_student_code
                student_user = User(
                    username=student_username,
                    age=sp.age,
                    password_hash=generate_password_hash(os.urandom(16).hex()),
                    role='student',
                    is_verified=True,
                    is_approved=True,
                    # Under 18, or age not known: the age and parental consent page comes first.
                    has_completed_profile_onboarding=(sp.age or 0) >= 18,
                    display_name=sp.name,
                    linked_teacher_id=sp.batch.course_class.user_id if sp.batch and sp.batch.course_class else None,
                    linked_batch_id=sp.batch_id,
                    student_code=_generate_student_code(),
                )
                db.session.add(student_user)
                safe_commit()
            if student_user:
                if sp.student_user_id != student_user.id:
                    sp.student_user_id = student_user.id
                    safe_commit()
                _remember_device(family_code[:50])
                _start_session(student_user, {
                    'student_profile_id': sp.id,
                    'student_profile_name': sp.name,
                })
            return redirect(url_for('student.student_home'))
        _record_failure('student_pin_failed', guess_key)
        if sp and not sp.student_pin:
            flash('This family code has no PIN yet. Tap "Set my PIN" first.', 'error')
        else:
            flash('That family code or PIN is not right. Please check and try again.', 'error')
        return back

    username = (request.form.get('username') or '').strip()
    password = request.form.get('password')
    country_code = (request.form.get('country_code') or '').strip()
    user = User.query.filter(db.func.lower(User.username) == username.lower()).first() if username else None

    # Only a phone number on its own is looked up as one, never digits inside
    # some other address.
    import re
    if not user and re.fullmatch(r'[\d\s+().-]+', username):
        clean_digits = re.sub(r'[^0-9]', '', username)
        if len(clean_digits) >= 10:
            ten_digit = clean_digits[-10:]
            # F7: one indexed lookup instead of a pattern search over every account.
            user = User.query.filter(
                (User.username == username) |
                (User.phone_last10 == ten_digit)
            ).first()
        elif country_code and clean_digits:
            combined = f"{country_code}{clean_digits}"
            user = User.query.filter(
                (User.phone_number == combined) |
                (User.phone_number.ilike(f"%{clean_digits}"))
            ).first()

    guess_key = _guess_key(f'user:{user.id}') if user else ''
    if user and _recent_failures('password_failed', guess_key, 15) >= 10:
        flash('Too many wrong passwords. Please wait 15 minutes, or use "Forgot password?".', 'error')
        return render_template('login.html', next=next_url)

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
        if user:
            _record_failure('password_failed', guess_key, user.id)
        flash('Invalid username or password.', 'error')
        return render_template('login.html', next=next_url)

    # Block suspended/deleted accounts safely handling NULLs for legacy users
    is_suspended = user.is_suspended if getattr(user, 'is_suspended', None) is not None else False
    status = getattr(user, 'account_status', 'active') or 'active'
    if is_suspended or status == 'deleted':
        flash('Account requires update. Please check your email or contact support.', 'error')
        return redirect(url_for('auth.login'))

    # If is_verified is None, treat as verified for legacy. Otherwise, check standard bool.
    is_verified = True if getattr(user, 'is_verified', None) is None else bool(user.is_verified)
    if not is_verified:
        otp = str(secrets.randbelow(900000) + 100000)
        user.otp_code = otp
        user.otp_expiry = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) + datetime.timedelta(minutes=10)
        if not safe_commit():
            flash('Server error. Please try again.', 'error')
            return redirect(url_for('auth.login'))
        try:
            from app import send_email_async
            msg = Message(
                "Your The Tutor Track Verification Code", recipients=[user.username])
            msg.body = (
                f"Your new verification code is: {otp}. It expires in 10 minutes.\n\n"
                f"You are receiving this email because you have an account with The Tutor Track, "
                f"a software product operated by Common Man Ventures, Eroor North, Tripunithura, Kochi, Kerala, India."
            )
            send_email_async(msg)
        except Exception as e:
            log.warning(f"login resend OTP email failed: {e}")
        session['verify_user_id'] = user.id
        flash('Please verify your account first. A new code has been sent.', 'error')
        return redirect(url_for('auth.verify', user_id=user.id))

    google_link = session.get('google_link') or {}
    try:
        session.clear()

        # SEC-C3: no automatic admin promotion at login. It let anyone who could
        # set their username to an ADMIN_EMAILS address become superadmin.
        # Admins are granted once, at verified sign-up, or by hand in the database.

        _start_session(user)
        _remember_device(f'user:{user.id}')

        # The password proves the account, so the Google account that was
        # waiting for it (see auth_google_callback) can be linked now.
        if (google_link.get('email') == (user.username or '').lower() and not user.google_sub
                and not User.query.filter_by(google_sub=google_link.get('sub')).first()):
            user.google_sub = google_link['sub']
            safe_commit()

        join_page = _join_page(user, request.form.get('join_code') or request.args.get('join_code'))

        # If referral or promo code (e.g. WELCOME2027) is provided during login
        ref_code = (request.form.get('referral_code') or request.args.get('ref') or request.args.get('coupon') or request.args.get('code') or '').strip()
        if ref_code and user.role in ('teacher', 'admin'):
            try:
                from app.services.referral_service import ReferralService
                if ReferralService.is_founding_coupon(ref_code):
                    applied, msg = ReferralService.apply_founding_coupon(user)
                    flash(msg, 'success' if applied else 'info')
                else:
                    ref = ReferralService.link_teacher_referral(user, ref_code)
                    if ref:
                        flash("✓ Referral code linked! You will receive 50% off for your first 3 billing cycles.", 'success')
                    else:
                        flash("Referral code was not found or already applied.", 'info')
            except Exception as ref_err:
                log.warning("referral_code accept during login failed: %s", ref_err)

        _send_teacher_welcome_once(user)
    except Exception as e:
        log.error(f"Login session creation failed for user {user.id}: {e}")
        flash('Login failed due to a server error. Please try again.', 'error')
        return redirect(url_for('auth.login'))

    return redirect(join_page or _login_destination(user, next_url, login_type))


@bp.route('/switch-persona/<to>')
@login_required
def switch_persona(to):
    """Switch active persona between teacher and parent views for dual-persona accounts."""
    if to == 'parent' and getattr(current_user, 'is_parent_account', False):
        session['active_persona'] = 'parent'
        return redirect(url_for('parent.parent_dashboard'))
    elif to == 'teacher' and getattr(current_user, 'is_teacher_account', False):
        session['active_persona'] = 'teacher'
        return redirect(url_for('dashboard'))
    flash('Invalid persona request.', 'error')
    return redirect(url_for('dashboard'))


# ---------------------------------------------------------------------------
# Google OAuth
# ---------------------------------------------------------------------------

@bp.route('/auth/google')
@enforce_allowlist(OAUTH_START_ALLOWED_FIELDS, allowed_roles=ALLOWED_SIGNUP_ROLES)
def auth_google():
    from app import google_oauth, is_safe_url

    client_id = current_app.config.get('GOOGLE_CLIENT_ID')
    client_secret = current_app.config.get('GOOGLE_CLIENT_SECRET')
    if not client_id or not client_secret or str(client_id).strip() in ('', 'None', 'your_google_client_id_here'):
        log.warning("Google OAuth attempted, but GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET is missing or invalid in server configuration.")
        flash('Google sign-in is not configured yet on this server. Please use your email and password, or contact support.', 'error')
        return redirect(url_for('auth.login'))

    role = request.args.get('role', 'teacher')
    if role not in ('teacher', 'parent', 'student'):
        role = 'teacher'
    session['oauth_role'] = role

    join_code = request.args.get('join_code')
    if join_code:
        session['oauth_join_code'] = join_code.strip().upper()

    next_url = request.args.get('next')
    if next_url:
        if is_safe_url(next_url):
            session['oauth_next'] = next_url
        else:
            log.warning(f"Unsafe next URL blocked in OAuth start: {next_url}")


    try:
        redirect_uri = url_for('auth.auth_google_callback', _external=True)
        return google_oauth.authorize_redirect(redirect_uri)
    except Exception as e:
        log.error(f"Google OAuth redirect failed: {e}", exc_info=True)
        flash('Google sign-in is currently unavailable. Please use password login or try again later.', 'error')
        return redirect(url_for('auth.login'))


@bp.route('/auth/google/callback')
def auth_google_callback():
    from app import db, google_oauth, User

    if request.args.get('error'):
        error_name = request.args.get('error')
        error_desc = request.args.get('error_description', '')
        log.warning("Google OAuth callback returned error: %r (%r)", error_name[:100], error_desc[:200])
        flash(f'Google sign-in was not completed: {error_desc or error_name}', 'error')
        return redirect(url_for('auth.login'))

    try:
        token = google_oauth.authorize_access_token()
        user_info = token.get('userinfo') or google_oauth.userinfo()
        email = user_info.get('email', '').lower().strip()

        log.info("Google OAuth callback received for email: %r", email[:150])

        if not email:
            log.error("Google OAuth callback failed: No email returned from Google")
            flash('Google did not return an email address.', 'error')
            return redirect(url_for('auth.login'))

        # SEC: only trust an address Google has verified.
        if user_info.get('email_verified') is False:
            flash('Please verify your email with Google first, then try again.', 'error')
            return redirect(url_for('auth.login'))

        # Google's own number for the account. Addresses can pass to other
        # people, this number never does.
        google_sub = str(user_info.get('sub') or '')
        if not google_sub:
            flash('Google sign-in failed. Please try again or use your password.', 'error')
            return redirect(url_for('auth.login'))

        user = User.query.filter_by(google_sub=google_sub).first()
        if not user:
            user = User.query.filter(db.func.lower(User.username) == email).first()
            if user and user.google_sub:
                log.warning("Google sign-in refused: user %s is linked to another Google account", user.id)
                flash('This account uses a different Google account. Please sign in with your password.', 'error')
                return redirect(url_for('auth.login'))
            if user and not _google_owns(user_info, email):
                session['google_link'] = {'sub': google_sub, 'email': email}
                flash('Please sign in with your password once to connect Google. If you never set one, '
                      'use "Forgot password?" first.', 'info')
                return redirect(url_for('auth.login'))
            if user:
                user.google_sub = google_sub
        is_new_oauth_user = False
        if not user:
            is_new_oauth_user = True
            role = session.pop('oauth_role', 'teacher')
            if role not in ALLOWED_SIGNUP_ROLES:
                role = 'teacher'
            log.info(f"Creating new user via Google OAuth: {email} with role: {role}")

            is_superadmin = False
            is_approved = True
            referral_code = None
            teacher_id = None
            student_code = None

            if is_admin_email(email):
                role = 'admin'
                is_superadmin = True

            if role == 'teacher':
                referral_code = _generate_unique_referral_code()
                teacher_id = _generate_unique_teacher_id()
            elif role == 'student':
                from app import _generate_student_code
                student_code = _generate_student_code()

            from app.free_period import free_until
            from app.plan_limits import get_ai_credits_for_plan
            requested_plan = request.args.get('plan', 'starter').lower()
            if requested_plan not in _SELF_SERVE_TRIAL_PLANS:
                requested_plan = 'starter'
            initial_plan = requested_plan if role == 'teacher' else 'starter'
            ai_credits = get_ai_credits_for_plan(initial_plan) if role == 'teacher' else 10

            trial_started_at = None
            trial_ends_at = None
            if role == 'teacher':
                trial_started_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
                trial_ends_at = free_until(trial_started_at)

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
                student_code=student_code,
                ai_credits=ai_credits,
                plan_type=initial_plan,
                trial_started_at=trial_started_at,
                trial_ends_at=trial_ends_at,
                google_sub=google_sub,
                display_name=user_info.get('name'),
                avatar_url=user_info.get('picture'),
                has_completed_profile_onboarding=False,
            )
            user.app_metadata = {'provider': 'google'}
            db.session.add(user)
            if not safe_commit():
                flash('Failed to create account. Please try again.', 'error')
                return redirect(url_for('auth.login'))

            # Run risk-based verification for new teacher OAuth signups
            if role == 'teacher':
                try:
                    from app.services.user_verification_service import UserVerificationService
                    vr = UserVerificationService.evaluate_registration({
                        'user_id': user.id,
                        'email': email,
                        'email_verified': True,
                        'phone_number': '',
                        'name': user_info.get('name', email),
                        'coaching_name': '',
                        'signup_source': 'Google OAuth',
                    })
                    meta = dict(user.app_metadata or {})
                    meta['verification_status'] = vr['assigned_status']
                    meta['risk_assessment'] = vr['risk_assessment']
                    meta['verification_reasoning'] = vr['reasoning']
                    user.app_metadata = meta
                    user.account_status = vr['assigned_status'].lower()
                    # Auto-approve teachers registering via Google OAuth
                    user.is_approved = True
                    safe_commit()
                    log.info(
                        "UserVerification[google-oauth]: user=%s status=%s risk=%s",
                        email, vr['assigned_status'], vr['risk_assessment']
                    )
                except Exception as _vr_err:
                    log.warning("UserVerification skipped for %s: %s", email, _vr_err)
        else:
            session.pop('oauth_role', None)
            # Google has just proved who owns this address. If nobody had proved
            # it before, someone else may have set the password: drop it.
            if user.is_verified is False:
                user.password_hash = generate_password_hash(os.urandom(32).hex(), method='pbkdf2:sha256')
                user.is_verified = True
                user.otp_code = None
                user.otp_expiry = None
                user.end_all_sessions()
                if not safe_commit():
                    flash('Google sign-in failed. Please try again.', 'error')
                    return redirect(url_for('auth.login'))
            meta = user.app_metadata or {}
            if not meta.get('provider'):
                meta['provider'] = 'google'
                user.app_metadata = meta
            safe_commit()  # the Google link and metadata

            # Promotion for existing users via Google OAuth as well
            if is_admin_email(email) and (user.username or '').lower() == email:
                if not user.is_superadmin:
                    # Sessions opened before the promotion must not become admin sessions.
                    user.end_all_sessions()
                user.is_superadmin = True
                user.role = 'admin'
                user.is_approved = True
                safe_commit()  # admin promotion, non-blocking

        if not user.is_active_account:
            flash('This account is suspended or deleted. Please contact support.', 'error')
            return redirect(url_for('auth.login'))

        join_code = session.pop('oauth_join_code', None)
        next_url = session.pop('oauth_next', None)
        _start_session(user)
        if is_new_oauth_user and user.role != 'student':
            queue_analytics_event(
                "signup_completed",
                {
                    "role": user.role,
                    "plan": user.plan_type or "starter",
                    "method": "google_oauth",
                },
            )
        _send_teacher_welcome_once(user)
        return redirect(_join_page(user, join_code) or _login_destination(user, next_url))
    except MismatchingStateError as e:
        log.warning(f"Google OAuth session state mismatch or expired: {e}")
        flash('Google sign-in session expired or was interrupted. Please try again.', 'warning')
        return redirect(url_for('auth.login'))
    except Exception as e:
        log.error(f"Google OAuth callback failed: {e}", exc_info=True)
        err_msg = str(e).lower()
        if 'invalid_client' in err_msg or 'client_secret' in err_msg or 'secret' in err_msg:
            flash('Google OAuth client secret is invalid or mismatched on the server. Please verify GOOGLE_CLIENT_SECRET in .env.', 'error')
        elif 'mismatch' in err_msg or 'redirect_uri' in err_msg:
            flash('Google OAuth redirect URI mismatch. Please verify Authorized Redirect URIs in Google Cloud Console.', 'error')
        else:
            flash('Google sign-in failed. Please try again or use your password.', 'error')
        return redirect(url_for('auth.login'))


# ---------------------------------------------------------------------------
# Parent WhatsApp Magic Link Authentication (Passwordless & OTP-less)
# ---------------------------------------------------------------------------

@bp.route('/api/auth/parent/request-otp', methods=['POST'])
@bp.route('/api/auth/parent/request-link', methods=['POST'])
@bp.route('/api/auth/parent/magic-link', methods=['POST'])
@limiter.limit("20 per minute")
def api_parent_request_otp():
    """Look up student profile(s) by parent's mobile number or Family Access Code,
    auto-generate secure access token(s), and dispatch private WhatsApp notification.

    SECURITY (Solution A): When looked up via phone number, access tokens and portal
    URLs are NEVER returned in the HTTP response to prevent unauthorized callers from
    viewing a child's records with just a phone number. Delivery is strictly out-of-band via WhatsApp.
    A Family Access Code opens that one child's page. It never signs in to an account.
    """
    import re
    import urllib.parse
    import secrets
    from app.models.student import StudentProfile, Student
    from app.models.course import CourseClass
    from app.services.whatsapp_service import whatsapp_service

    data = request.get_json(silent=True) or {}
    phone_input = (data.get('phone') or data.get('phone_number') or data.get('code') or data.get('family_access_code') or '').strip()

    if not phone_input:
        return jsonify({'error': 'Please enter your mobile number or Family Access Code.'}), 400

    matching_profiles = []
    is_code_login = False

    # 1. Check if input directly matches a Family Access Code (case-insensitive).
    # SEC-C1: only the random 8+ character Family Access Code counts as a secret.
    # Teacher-typed roll numbers ("1", "12") are guessable and are NOT accepted.
    code_candidate = phone_input.upper().strip()
    if len(code_candidate) >= 8 and not re.fullmatch(r'[\d\s+()-]+', code_candidate):
        # Codes are short. Many wrong ones in an hour, from any addresses,
        # mean somebody is guessing.
        if _recent_failures('family_code_failed', 'all', 60) >= 100:
            return jsonify({'error': 'Too many wrong codes right now. Please use the link your teacher sent, '
                                     'or try again in an hour.'}), 429
        profile_by_code = StudentProfile.query.filter(
            db.func.upper(StudentProfile.family_access_code) == code_candidate
        ).first()
        if profile_by_code:
            matching_profiles.append(profile_by_code)
            is_code_login = True
        else:
            _record_failure('family_code_failed', 'all')

    # 3. If not matched by code, match by phone number
    clean_10 = ""
    if not matching_profiles:
        clean_digits = re.sub(r'[^0-9]', '', phone_input)
        if clean_digits.startswith('91') and len(clean_digits) == 12:
            clean_10 = clean_digits[2:]
        elif clean_digits.startswith('0') and len(clean_digits) == 11:
            clean_10 = clean_digits[1:]
        else:
            clean_10 = clean_digits[-10:] if len(clean_digits) >= 10 else clean_digits

        # SEC-M7: require a full 10-digit number and match it exactly (last 10
        # digits), so a short fragment can't fan out WhatsApp sends to many parents.
        if len(clean_10) != 10:
            return jsonify({'error': 'Please enter a valid 10-digit mobile number or Family Access Code.'}), 400

        def children_of_number():
            # F7: an indexed lookup on the stored last 10 digits, not a loop
            # over every student in the database.
            return StudentProfile.query.filter(StudentProfile.parent_phone_last10 == clean_10).all()

        matching_profiles = children_of_number()
        if not matching_profiles:
            # A child still only in the old table: move their class over, look again.
            old_courses = {
                row.course_id for row in db.session.query(Student.course_id)
                .filter(Student.parent_phone_last10 == clean_10)
            }
            if old_courses:
                from services.enrollment_service import ensure_profiles
                ensure_profiles(CourseClass.query.filter(CourseClass.id.in_(old_courses)).all())
                matching_profiles = children_of_number()

    if clean_10:
        # Full number only, and the same answer whether or not it is known.
        matching_profiles = [p for p in matching_profiles if same_phone(p.parent_phone, phone_input)]
        answer = jsonify({
            'success': True,
            'is_code': False,
            'message': 'If a student is enrolled with this number, we have sent the access link to it on WhatsApp.',
            'masked_phone': f"+91 {clean_10[:2]}*** ***{clean_10[-2:]}",
        })
        # At most 3 times a day for one number, whoever asks.
        if (not matching_profiles
                or _recent_failures('parent_link_sent', f'number:{clean_10}', _DAY, 'sent') >= 3):
            return answer, 200
        _record_failure('parent_link_sent', f'number:{clean_10}', status='sent')

    if not matching_profiles:
        return jsonify({
            'error': 'No enrolled student found with this mobile number or Family Access Code. Please check the number or contact your teacher.'
        }), 404

    resolved_profiles = matching_profiles
    if not resolved_profiles:
        return jsonify({
            'error': 'No active student profile found. Please contact your teacher.'
        }), 404

    base_url = public_base_url()
    students_data = []

    for p in resolved_profiles:
        # Ensure secure access token exists
        if not p.access_token:
            p.access_token = secrets.token_urlsafe(24)
            safe_commit()

        if not p.family_access_code:
            from app.helpers import _generate_family_code
            p.family_access_code = _generate_family_code()
            safe_commit()

        portal_url = f"{base_url}/portal/p/{p.access_token}"

        batch_name = ""
        if p.batch:
            batch_name = p.batch.name

        phone_to_notify = p.parent_phone or (phone_input if re.sub(r'[^0-9]', '', phone_input) else None)
        wa_url = ""
        if phone_to_notify:
            clean_dest = whatsapp_service.clean_phone(phone_to_notify)
            try:
                whatsapp_service.send_student_family_code_welcome(
                    to_number=phone_to_notify,
                    parent_name="Parent",
                    student_name=p.name,
                    family_code=p.family_access_code,
                    login_url=portal_url,
                )
            except Exception as e:
                log.warning(f"Failed to dispatch WhatsApp template to {clean_dest}: {e}")

            wa_msg = (
                f"📊 *The Tutor Track — Parent Portal Access*\n\n"
                f"Dear Parent,\n\n"
                f"Here is your secure access link for *{p.name}*:\n"
                f"🔑 *Family Access Code:* *{p.family_access_code}*\n\n"
                f"🔗 {portal_url}\n\n"
                f"*(No password or OTP required)*"
            )
            wa_url = f"https://wa.me/{clean_dest}?text={urllib.parse.quote(wa_msg)}"

        students_data.append({
            'id': p.id,
            'name': p.name,
            'batch': batch_name,
            'family_access_code': p.family_access_code,
            'portal_url': portal_url,
            'wa_url': wa_url
        })

    # Case 1: Family Access Code provided -> open that one child's page. The
    # teacher knows this code too, so it never signs in to the parent's account.
    if is_code_login:
        primary = students_data[0]
        return jsonify({
            'success': True,
            'is_code': True,
            'message': f"Verified with Family Access Code! Opening {primary['name']}'s portal.",
            'redirect': primary['portal_url'],
            'portal_url': primary['portal_url'],
            'wa_url': primary['wa_url'],
            'family_access_code': primary['family_access_code'],
            'student_name': primary['name'],
            'multiple': len(students_data) > 1,
            'students': students_data
        }), 200

    # Case 2 (Solution A): Phone number only -> Zero knowledge web response.
    # Portal URLs and student details are delivered strictly out-of-band to the parent's phone.
    return answer, 200


@bp.route('/api/auth/parent/verify-otp', methods=['POST'])
def api_parent_verify_otp():
    """Backward compatibility: redirects directly to magic link flow."""
    return api_parent_request_otp()


@bp.route('/api/parent/grant-consent', methods=['POST'])
@login_required
def parent_grant_consent():
    from app import db
    from app.models.user import ConsentAuditLog
    # A student's own account can sit in the parent's place on old records.
    if current_user.role == 'student' or not (current_user.role in ('parent', 'admin') or getattr(current_user, 'is_parent_account', False) or getattr(current_user, 'is_superadmin', False)):
        return jsonify({'error': 'Unauthorized'}), 403

    current_user.consent_granted = True
    current_user.consent_timestamp = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)

    # Log explicit consent audit trail
    ip_addr = client_ip()
    u_agent = request.headers.get('User-Agent') or (request.user_agent.string if request.user_agent else "Unknown")


    audit = ConsentAuditLog(
        parent_id=current_user.id,
        consent_type="DPDP_2023_PARENTAL_CONSENT",
        policy_version="v2026.1",
        ip_address=ip_addr,
        user_agent=u_agent
    )
    db.session.add(audit)
    if not safe_commit():
        return jsonify({'error': 'Failed to record consent.'}), 500

    return jsonify({'success': True, 'message': 'Consent granted successfully.'}), 200


_MAX_AVATAR_PIXELS = 25_000_000  # a small file can unpack to gigabytes


def _shrink_avatar(path) -> bool:
    """Make the saved picture at most 256 px. False if it isn't a usable picture."""
    from PIL import Image
    try:
        with Image.open(path, formats=['PNG', 'JPEG', 'WEBP']) as im:
            if im.width * im.height > _MAX_AVATAR_PIXELS:
                return False
            im.thumbnail((256, 256))
            im.save(path)
        return True
    except Exception as exc:  # noqa: BLE001 - Pillow raises many kinds for bad files
        log.warning("Profile picture refused: %s", type(exc).__name__)
        return False


@bp.route('/teacher/onboarding', methods=['GET', 'POST'])
@limiter.limit('20 per hour', methods=['POST'])
@login_required
@enforce_allowlist(ONBOARDING_ALLOWED_FIELDS)
def onboarding():
    from app import db
    from app.helpers import send_smart_email
    import os
    from werkzeug.utils import secure_filename

    if current_user.role != 'teacher':
        return redirect(url_for('dashboard'))

    if current_user.has_completed_profile_onboarding:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        payload = getattr(g, 'safe_payload', None) or {}
        display_name = str(payload.get('display_name', '')).strip()
        institute_name = str(payload.get('institute_name', '')).strip()
        upi_id = str(payload.get('upi_id', '')).strip()

        if not display_name:
            flash('Display name is required.', 'error')
            return render_template('onboarding.html')

        current_user.display_name = display_name
        current_user.institute_name = institute_name
        current_user.upi_id = upi_id

        # Profile image upload
        if 'avatar' in request.files:
            file = request.files['avatar']
            if file and file.filename != '':
                filename = secure_filename(file.filename)
                ext = os.path.splitext(filename)[1].lower()
                if ext in ['.png', '.jpg', '.jpeg', '.webp']:
                    upload_dir = os.path.join('static', 'uploads', 'avatars')
                    os.makedirs(upload_dir, exist_ok=True)
                    new_filename = f"avatar_{current_user.id}{ext}"
                    save_path = os.path.join(upload_dir, new_filename)
                    file.save(save_path)

                    if _shrink_avatar(save_path):
                        current_user.avatar_url = f"/static/uploads/avatars/{new_filename}"
                    else:
                        os.remove(save_path)
                        flash('That picture could not be used. Please choose a smaller PNG, JPG or WEBP.', 'error')

        # If user specified an institute name or registered as institute type, create Institute
        is_institute_account = str(payload.get('is_institute', '')).lower() == 'true' or request.args.get('type') == 'institute'
        # Someone already in an institute stays there; the name is just a label.
        # A new institute needs the plan that the institute page asks for.
        from app.plan_limits import institutes_enabled
        may_create = institutes_enabled() and current_user.plan_type in ('center', 'institute')
        if may_create and (is_institute_account or institute_name) and not (
            current_user.institute_admin_of or current_user.primary_institute_id
        ):
            try:
                from app.services import InstituteService
                inst = InstituteService.create_institute(
                    name=institute_name or f"{current_user.display_name or 'Teacher'}'s Academy",
                    admin_user_id=current_user.id
                )
                current_user.primary_institute_id = inst.id
                current_user.institute_admin_of = inst.id
            except Exception as inst_err:
                log.warning("Institute creation during onboarding: %s", inst_err)

        # Handle Referral / Offer Code
        referral_code = str(payload.get('referral_code', '')).strip()
        if referral_code:
            try:
                from app.services.referral_service import ReferralService
                if ReferralService.is_founding_coupon(referral_code):
                    ReferralService.apply_founding_coupon(current_user)
                else:
                    ReferralService.link_teacher_referral(current_user, referral_code)
            except Exception as ref_err:
                log.warning("Referral code application in onboarding failed: %s", ref_err)

        current_user.has_completed_profile_onboarding = True

        if safe_commit('Profile onboarding completed successfully!'):
            # Send welcome email from founder@thetutortrack.com
            send_smart_email(
                current_user.username,
                "Welcome to The Tutor Track!",
                "welcome",
                sender="founder@thetutortrack.com",
                teacher_name=current_user.display_name or current_user.username
            )
            # Send welcome WhatsApp message if phone available
            if current_user.phone_number and current_user.role in ('teacher', 'admin'):
                try:
                    from app.services.whatsapp_service import whatsapp_service
                    t_name = current_user.display_name or "Educator"
                    whatsapp_service.send_teacher_welcome(current_user.phone_number, t_name)
                except Exception as wa_err:
                    log.warning("Teacher onboarding WhatsApp welcome dispatch: %s", wa_err)
            # Log action
            try:
                from app.models.user import AuditLog
                ip_addr = client_ip()
                u_agent = request.headers.get('User-Agent', 'Unknown')
                audit_log = AuditLog(
                    user_id=current_user.id,
                    action="completed_profile_onboarding",
                    ip_address=ip_addr,
                    user_agent=u_agent,
                    status="success",
                    details=f"Onboarded display name: {display_name}"
                )
                db.session.add(audit_log)
                db.session.commit()
            except Exception:
                db.session.rollback()

            return redirect(session.pop('after_onboarding', None) or url_for('dashboard'))

    return render_template('onboarding.html')


@bp.route('/student/onboarding', methods=['GET', 'POST'])
@limiter.limit('10 per hour', methods=['POST'])
@login_required
@enforce_allowlist(STUDENT_ONBOARDING_ALLOWED_FIELDS)
def student_onboarding():
    """Collect age and verifiable parental consent (DPDP Act 2023) for student OAuth signups."""
    import re as _re

    if current_user.role != 'student':
        return redirect(url_for('dashboard'))

    is_adult = current_user.age is not None and current_user.age >= 18
    if getattr(current_user, 'has_completed_profile_onboarding', False) and (is_adult or current_user.consent_granted):
        return redirect(url_for('student.student_dashboard'))

    awaiting_consent = (
        current_user.age is not None
        and current_user.age < 18
        and bool(current_user.parent_guardian_email)
        and not current_user.consent_granted
    )

    if request.method == 'POST':
        payload = getattr(g, 'safe_payload', None) or {}
        try:
            age = int(payload.get('age') or 0)
        except (ValueError, TypeError):
            age = 0

        if age < 10 or age > 20:
            flash('Please enter a valid age between 10 and 20.', 'error')
            return render_template('student_onboarding.html', awaiting_consent=awaiting_consent)

        if age >= 18 and current_user.age is not None and current_user.age < 18:
            flash('You told us you are under 18, so a parent or guardian has to approve. '
                  'If your age was typed wrong, please write to support.', 'error')
            return render_template('student_onboarding.html', awaiting_consent=awaiting_consent)

        parent_email = str(payload.get('parent_guardian_email') or '').strip().lower() or None

        if age < 18:
            if not parent_email or not _re.match(r"[^@]+@[^@]+\.[^@]+", parent_email):
                flash('A valid parent/guardian email is required for students under 18.', 'error')
                return render_template('student_onboarding.html', awaiting_consent=awaiting_consent)
            if parent_email == (current_user.username or '').lower():
                flash('Parent/guardian email must be different from your own student email.', 'error')
                return render_template('student_onboarding.html', awaiting_consent=awaiting_consent)

            current_user.age = age
            current_user.parent_guardian_email = parent_email
            current_user.has_completed_profile_onboarding = True
            current_user.consent_granted = False
            if not safe_commit():
                flash('Failed to save verification details. Please try again.', 'error')
                return render_template('student_onboarding.html', awaiting_consent=awaiting_consent)

            try:
                _send_parental_consent_email(current_user)
                flash(
                    f'Parental consent link sent to {parent_email}. Ask your parent/guardian to approve it to continue.',
                    'info',
                )
            except Exception as e:
                log.warning(f"student_onboarding parent email failed: {e}")
                flash('Saved details, but could not send parental consent email. Please try again.', 'error')

            return render_template('student_onboarding.html', awaiting_consent=True)

        # Age >= 18: no minor parental consent gate required
        current_user.age = age
        current_user.parent_guardian_email = parent_email
        current_user.has_completed_profile_onboarding = True
        current_user.consent_granted = True
        current_user.consent_timestamp = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
        if safe_commit('Verification complete!'):
            return redirect(url_for('student.student_dashboard'))

    return render_template('student_onboarding.html', awaiting_consent=awaiting_consent)


@bp.route('/auth/parent-consent/<token>', methods=['GET'])
def parent_consent_verify(token):
    """Verify signed DPDP parental consent token emailed to a minor student's parent/guardian."""
    from app import db, ts, User
    from app.models.user import AuditLog, ConsentAuditLog

    try:
        data = ts.loads(token, salt='dpdp-parent-consent', max_age=7 * 86400)
    except SignatureExpired:
        flash('This parental consent link has expired. Please ask the student to resend it.', 'error')
        return redirect(url_for('auth.login'))
    except BadSignature:
        flash('Invalid parental consent link.', 'error')
        return redirect(url_for('auth.login'))

    student_id = data.get('student_id')
    parent_email = (data.get('parent_email') or '').strip().lower()
    student = db.session.get(User, student_id) if student_id else None

    if not student or student.role != 'student':
        flash('Student account not found.', 'error')
        return redirect(url_for('auth.login'))

    if (student.parent_guardian_email or '').strip().lower() != parent_email:
        flash('Parental consent link does not match the registered guardian email.', 'error')
        return redirect(url_for('auth.login'))

    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    student.consent_granted = True
    student.consent_timestamp = now
    student.has_completed_profile_onboarding = True

    ip_addr = client_ip()
    u_agent = (request.headers.get('User-Agent') or 'Unknown')[:500]

    db.session.add(AuditLog(
        user_id=student.id,
        action='dpdp_parental_consent_granted',
        ip_address=ip_addr,
        user_agent=u_agent,
        status='success',
        details=f'Parental consent verified by {parent_email}',
    ))

    parent_user = User.query.filter_by(username=parent_email).first()
    if parent_user:
        db.session.add(ConsentAuditLog(
            parent_id=parent_user.id,
            consent_type='DPDP_2023_PARENTAL_CONSENT',
            policy_version='v2026.1',
            ip_address=ip_addr,
            user_agent=u_agent,
        ))

    if not safe_commit('Parental consent verified! The student account is now active.'):
        return redirect(url_for('auth.login'))

    return redirect(url_for('auth.login'))


@bp.route('/auth/confirm-child/<token>', methods=['GET', 'POST'])
@limiter.limit("30 per minute")
def confirm_child(token):
    """The owner of an email address agrees to add a child to their account.
    Only the button (POST) links anything: mail scanners open links too."""
    from services.family_access import link_confirmed_parent, read_child_link

    found = read_child_link(token)
    if found is None:
        return render_template('confirm_child.html', child=None), 400
    child, email = found
    if request.method == 'GET':
        return render_template('confirm_child.html', child=child, email=email, token=token)
    if link_confirmed_parent(child, email):
        flash('Your child is connected. Sign in, or use "Forgot password?" to choose a password.', 'success')
    else:
        flash('This child could not be connected to your account. Please ask your teacher for help.', 'error')
    return redirect(url_for('auth.login'))


# ---------------------------------------------------------------------------
# Teacher WhatsApp OTP Verification
# ---------------------------------------------------------------------------

_DAY = 24 * 60


def _phone_otp_keys(user_id, phone) -> tuple[str, str]:
    """What the daily limits count: this account, and this number on any
    account. The number is hashed so the log does not hold it."""
    return f'account:{user_id}', 'number:' + hashlib.sha256(phone.encode()).hexdigest()[:32]


def _phone_otp_hash(user_id, phone, code) -> str:
    """Ties a WhatsApp code to the account and the exact number it was sent to."""
    message = f"phone-otp:{user_id}:{phone}:{code}".encode()
    return hmac.new(current_app.secret_key.encode(), message, "sha256").hexdigest()


@bp.route('/api/auth/teacher/request-otp', methods=['POST'])
@login_required
def api_teacher_request_otp():
    """Generates and dispatches a WhatsApp OTP to a teacher's phone number."""
    from blueprints.whatsapp_api import _send_whatsapp_message
    from flask import current_app, jsonify, request
    import datetime
    import secrets

    data = request.get_json() or {}
    phone_input = data.get('phone', '').strip()

    if not phone_input:
        return jsonify({'error': 'Phone number is required.'}), 400

    # Normalise format: E.164 standard (e.g. +919876543210)
    cleaned_phone = normalise_phone(phone_input)
    if not cleaned_phone:
         return jsonify({'error': 'Invalid phone number format.'}), 400

    # Only a proved number is taken. One that was just typed in is not.
    if any(u.phone_verified for u in phone_holders(cleaned_phone, current_user.id)):
        return jsonify({'error': 'This phone number is already registered to another account.'}), 409

    # Rate limiting: request cooldown
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    if current_user.otp_cooldown_ends_at and current_user.otp_cooldown_ends_at > now:
        remaining = int((current_user.otp_cooldown_ends_at - now).total_seconds())
        return jsonify({'error': f'Please wait {remaining} seconds before requesting a new OTP.'}), 429

    # Daily limits. Asking for a new code does not reset them.
    account_key, number_key = _phone_otp_keys(current_user.id, cleaned_phone)
    if (_recent_failures('phone_otp_sent', account_key, _DAY, 'sent') >= 5
            or _recent_failures('phone_otp_sent', number_key, _DAY, 'sent') >= 10):
        return jsonify({'error': 'Too many codes requested today. Please try again tomorrow.'}), 429

    # Generate 6-digit OTP and set expiry (5 minutes)
    otp = str(secrets.randbelow(900000) + 100000)
    current_user.phone_otp_hash = _phone_otp_hash(current_user.id, cleaned_phone, otp)
    current_user.phone_otp_expiry = now + datetime.timedelta(minutes=5)
    current_user.temp_phone = cleaned_phone
    current_user.otp_attempts = 0
    current_user.otp_cooldown_ends_at = now + datetime.timedelta(seconds=60) # 60s cooldown

    from app.helpers import safe_commit
    if not safe_commit():
        return jsonify({'error': 'Database error. Please try again.'}), 500

    _record_failure('phone_otp_sent', account_key, current_user.id, status='sent')
    _record_failure('phone_otp_sent', number_key, current_user.id, status='sent')

    # Dispatch OTP via WhatsApp
    try:
        body = (
            f"Your The Tutor Track verification code is: *{otp}*\n"
            f"It is valid for 5 minutes. Do not share this code."
        )
        sent = _send_whatsapp_message(cleaned_phone, body)
        if not sent:
            current_app.logger.info("Mocking WhatsApp OTP delivery.")
    except Exception as e:
        current_app.logger.error("WhatsApp OTP dispatch failed: %s", e)
        return jsonify({'error': 'WhatsApp service is temporarily unavailable.'}), 500

    return jsonify({'success': True, 'message': 'OTP sent via WhatsApp.'}), 200


@bp.route('/api/auth/teacher/verify-otp', methods=['POST'])
@login_required
def api_teacher_verify_otp():
    """Verifies WhatsApp OTP and marks the phone as verified."""
    from app import db
    from flask import jsonify, request
    import hmac
    import datetime

    data = request.get_json() or {}
    otp_input = data.get('otp', '').strip()

    if not otp_input:
        return jsonify({'error': 'OTP is required.'}), 400

    if not current_user.phone_otp_hash or not current_user.temp_phone:
        return jsonify({'error': 'No pending OTP verification request found.'}), 400

    account_key, number_key = _phone_otp_keys(current_user.id, current_user.temp_phone)
    if (_recent_failures('phone_otp_failed', account_key, _DAY) >= 10
            or _recent_failures('phone_otp_failed', number_key, _DAY) >= 20):
        return jsonify({'error': 'Too many wrong codes today. Please try again tomorrow.'}), 429

    # Limit attempts
    if current_user.otp_attempts >= 3:
        return jsonify({'error': 'Too many failed attempts. Please request a new OTP.'}), 429

    # Expiry check
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    if not current_user.phone_otp_expiry or current_user.phone_otp_expiry < now:
        return jsonify({'error': 'OTP has expired. Please request a new one.'}), 400

    # Constant-time comparison
    expected = _phone_otp_hash(current_user.id, current_user.temp_phone, str(otp_input))
    if not hmac.compare_digest(current_user.phone_otp_hash, expected):
        current_user.otp_attempts = (current_user.otp_attempts or 0) + 1
        db.session.commit()
        _record_failure('phone_otp_failed', account_key, current_user.id)
        _record_failure('phone_otp_failed', number_key, current_user.id)
        return jsonify({'error': 'Invalid OTP code. Please check and try again.'}), 401

    # The code proves who has this phone. Others who only typed it lose it.
    holders = phone_holders(current_user.temp_phone, current_user.id)
    if any(u.phone_verified for u in holders):
        return jsonify({'error': 'This phone number is already registered to another account.'}), 409
    for other in holders:
        other.phone_number = None
    db.session.flush()

    # Update phone status
    current_user.phone_number = current_user.temp_phone
    current_user.phone_verified = True
    # Always save the two together: a profile change at the same moment must
    # not leave its own number marked as verified.
    flag_modified(current_user, 'phone_number')
    flag_modified(current_user, 'phone_verified')

    # Clear OTP columns
    current_user.phone_otp_hash = None
    current_user.phone_otp_expiry = None
    current_user.temp_phone = None
    current_user.otp_attempts = 0
    current_user.otp_cooldown_ends_at = None

    db.session.commit()
    return jsonify({'success': True, 'message': 'Phone number successfully verified!'}), 200


