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
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import SignatureExpired, BadSignature
from flask_mail import Message
import datetime
import hmac
import logging
import os
import secrets
import string

from app.helpers import queue_analytics_event, safe_commit, validate_password_strength
from app.extensions import db, limiter
from app.security import (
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


def _recent_failures(action: str, key: str, window_minutes: int) -> int:
    from app.models import AuditLog
    since = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(minutes=window_minutes)
    return AuditLog.query.filter(
        AuditLog.action == action,
        AuditLog.status == 'failed',
        AuditLog.details == key,
        AuditLog.timestamp >= since,
    ).count()


def _record_failure(action: str, key: str, user_id=None) -> None:
    from app.models import AuditLog
    try:
        db.session.add(AuditLog(
            user_id=user_id, action=action, status='failed', details=key,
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

def _start_session(user, extra=None):
    """Fresh session (no fixation), log in, set the active persona."""
    session.clear()
    login_user(user)
    session['active_persona'] = 'teacher' if user.role in ('teacher', 'admin') else user.role
    for key, value in (extra or {}).items():
        session[key] = value


def _accept_join_code_on_login(user, join_code):
    if not join_code or user.role not in ('teacher', 'admin'):
        return
    try:
        from app.services import InstituteService
        accepted, join_msg = InstituteService.accept_join_code(join_code, user.id)
        flash(f'Successfully joined institute! {join_msg}' if accepted else f'Note: {join_msg}',
              'success' if accepted else 'info')
    except Exception as jc_err:  # noqa: BLE001
        log.warning("join_code accept during login failed: %s", jc_err)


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
        clean_phone = whatsapp_service.clean_phone(user.phone_number)
        if whatsapp_service.send_teacher_welcome(clean_phone, user.display_name or "Educator"):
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

    if login_type == 'institute' or user.institute_admin_of is not None:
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

    ip_addr = request.headers.get('X-Forwarded-For', request.remote_addr)
    if ip_addr and ',' in ip_addr:
        ip_addr = ip_addr.split(',')[0].strip()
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
        f"{student_user.display_name or 'Your child'} created a free account on The Tutor Track."
        f"\n\n"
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

    # VULN-08 FIX: enforce password strength at registration.
    is_strong, pw_error = validate_password_strength(password)
    if not is_strong:
        if request.is_json:
            return jsonify({'success': False, 'error': pw_error}), 400
        flash(pw_error, 'error')
        return redirect(url_for('auth.signup'))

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
    from app.plan_limits import get_ai_credits_for_plan
    requested_plan = request.args.get('plan', 'starter').lower()
    # SEC-H3: only the individual tutor plans can be trialled from a link;
    # paid plans end with the 30-day trial unless paid (see plan_limits).
    if requested_plan not in _SELF_SERVE_TRIAL_PLANS:
        requested_plan = 'starter'
    initial_plan = requested_plan if role == 'teacher' else 'starter'
    ai_credits = get_ai_credits_for_plan(initial_plan) if role == 'teacher' else 10

    trial_started_at = None
    trial_ends_at = None
    if role == 'teacher':
        trial_started_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
        trial_ends_at = trial_started_at + datetime.timedelta(days=30)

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
        msg = Message("Your verification code for The Tutor Track",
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

            # Auto-accept institute invitation if token was passed through signup
            invite_token = request.args.get('invite_token')
            if invite_token:
                from app.services import InstituteService
                accepted, inv_msg = InstituteService.accept_invitation(invite_token, user.id)
                if accepted:
                    flash(f'Account verified and institute invitation accepted! {inv_msg}', 'success')
                else:
                    flash(f'Account verified! Note: {inv_msg}', 'info')
                return redirect(url_for('auth.login'))

            # Auto-accept institute join code if it was passed through signup
            join_code = request.args.get('join_code')
            if join_code and user.role == 'teacher':
                from app.services import InstituteService
                accepted, join_msg = InstituteService.accept_join_code(join_code, user.id)
                if accepted:
                    flash(f'Account verified and mapped to institute! {join_msg}', 'success')
                else:
                    flash(f'Account verified! Note: {join_msg}', 'info')
                return redirect(url_for('auth.login'))

            flash('Account verified successfully! You can now log in.', 'success')
            return redirect(url_for('auth.login'))
        _record_failure('email_otp_failed', str(user.id), user.id)
        flash('Invalid or expired OTP. Please try again.', 'error')

    return render_template('verify.html', user_id=user_id)


@bp.route('/api/auth/institute/lookup', methods=['GET'])
@limiter.limit("10 per minute; 100 per hour")  # SEC-C5: stop code guessing
def api_institute_lookup():
    """Lookup an active institute by join_code for institutional login branding."""
    from app.models import Institute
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


@bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("10 per minute")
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
        sp = StudentProfile.query.filter_by(family_access_code=family_code).first()
        if sp and sp.account_status == 'active' and sp.check_pin(pin):
            session.clear()

            # Ensure dynamic student user is loaded or initialized so @login_required routes pass
            student_username = f"student_{sp.id}@thetutortrack.com"
            student_user = User.query.filter_by(username=student_username).first()
            if not student_user and sp.student_user_id:
                student_user = db.session.get(User, sp.student_user_id)
            if not student_user:
                import os
                student_user = User(
                    username=student_username,
                    password_hash=generate_password_hash(os.urandom(16).hex()),
                    role='student',
                    is_verified=True,
                    is_approved=True,
                    has_completed_profile_onboarding=True,
                    display_name=sp.name,
                    linked_teacher_id=sp.batch.course_class.user_id if sp.batch and sp.batch.course_class else None,
                    linked_batch_id=sp.batch_id,
                    student_code=sp.family_access_code,
                )
                db.session.add(student_user)
                safe_commit()
            if student_user:
                if sp.student_user_id != student_user.id:
                    sp.student_user_id = student_user.id
                    safe_commit()
                _start_session(student_user, {
                    'student_profile_id': sp.id,
                    'student_profile_name': sp.name,
                })
            return redirect(url_for('student.student_home'))
        flash('Invalid family code or PIN.', 'error')
        return redirect(url_for('auth.login'))

    username = (request.form.get('username') or '').strip()
    password = request.form.get('password')
    country_code = (request.form.get('country_code') or '').strip()
    user = User.query.filter(db.func.lower(User.username) == username.lower()).first() if username else None

    if not user and username:
        import re
        clean_digits = re.sub(r'[^0-9]', '', username)
        if len(clean_digits) >= 10:
            ten_digit = clean_digits[-10:]
            user = User.query.filter(
                (User.username == username) |
                (User.phone_number.ilike(f"%{ten_digit}"))
            ).first()
        elif country_code and clean_digits:
            combined = f"{country_code}{clean_digits}"
            user = User.query.filter(
                (User.phone_number == combined) |
                (User.phone_number.ilike(f"%{clean_digits}"))
            ).first()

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
                "Your verification code for The Tutor Track", recipients=[username])
            msg.body = (
                f"Your new verification code is: {otp}. It expires in 10 minutes.\n\n"
                f"You are receiving this email because you have an account with The Tutor Track, "
                f"a software product operated by Common Man Ventures, Eroor North, Tripunithura, Kochi, Kerala, India."
            )
            send_email_async(msg)
        except Exception as e:
            log.warning(f"login resend OTP email failed: {e}")
        flash('Please verify your account first. A new code has been sent.', 'error')
        return redirect(url_for('auth.verify', user_id=user.id))

    try:
        session.clear()

        # SEC-C3: no automatic admin promotion at login. It let anyone who could
        # set their username to an ADMIN_EMAILS address become superadmin.
        # Admins are granted once, at verified sign-up, or by hand in the database.

        _start_session(user)

        # If join code is provided during login, attach teacher to the institute
        join_code = request.form.get('join_code', '').strip().upper() or request.args.get('join_code', '').strip().upper()
        _accept_join_code_on_login(user, join_code)

        # Update teacher profile details (Name, UPI ID) if provided during login
        if user.role in ('teacher', 'admin'):
            display_name_input = (request.form.get('display_name') or request.form.get('name') or '').strip()
            if display_name_input and display_name_input != (user.display_name or ''):
                user.display_name = display_name_input

            upi_id_input = request.form.get('upi_id', '').strip()
            if upi_id_input and upi_id_input != (user.upi_id or ''):
                user.upi_id = upi_id_input

            if display_name_input or upi_id_input:
                safe_commit()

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

    return redirect(_login_destination(user, next_url, login_type))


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
        log.warning(f"Google OAuth callback returned error: {error_name} ({error_desc})")
        flash(f'Google sign-in was not completed: {error_desc or error_name}', 'error')
        return redirect(url_for('auth.login'))

    try:
        token = google_oauth.authorize_access_token()
        user_info = token.get('userinfo') or google_oauth.userinfo()
        email = user_info.get('email', '').lower().strip()

        log.info(f"Google OAuth callback received for email: {email}")

        if not email:
            log.error("Google OAuth callback failed: No email returned from Google")
            flash('Google did not return an email address.', 'error')
            return redirect(url_for('auth.login'))

        # SEC: only trust an address Google has verified.
        if user_info.get('email_verified') is False:
            flash('Please verify your email with Google first, then try again.', 'error')
            return redirect(url_for('auth.login'))

        user = User.query.filter(db.func.lower(User.username) == (email or '').strip().lower()).first()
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
                trial_ends_at = trial_started_at + datetime.timedelta(days=30)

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
            meta = user.app_metadata or {}
            if not meta.get('provider'):
                meta['provider'] = 'google'
                user.app_metadata = meta
                safe_commit()  # non-critical metadata update

            # Promotion for existing users via Google OAuth as well
            if is_admin_email(email):
                user.is_superadmin = True
                user.role = 'admin'
                user.is_approved = True
                safe_commit()  # admin promotion, non-blocking

        if bool(getattr(user, 'is_suspended', False)):
            flash('Your account has been suspended.', 'error')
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
        _accept_join_code_on_login(user, join_code)
        _send_teacher_welcome_once(user)
        return redirect(_login_destination(user, next_url))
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
# Student DOB Authentication & Parent DPDP Consent Gates
# ---------------------------------------------------------------------------

@bp.route('/api/auth/student/login', methods=['POST'])
@limiter.limit("5 per minute; 20 per hour")
def api_student_login():
    from app import db, StudentProfile, User
    import jwt
    import re
    from flask import current_app

    data = request.get_json() or {}
    phone_input = data.get('parent_phone', '').strip()
    dob_input = data.get('date_of_birth', '').strip()
    student_id = data.get('student_id')

    if not phone_input or not dob_input:
        return jsonify({'error': 'Parent mobile and Student DOB are required.'}), 400

    # Normalise incoming phone (remove non-digits and leading zeros)
    cleaned_phone_input = re.sub(r'[^0-9]', '', phone_input).lstrip('0')

    # Normalise date format
    try:
        dob_date = datetime.datetime.strptime(dob_input, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Invalid date format. Expected YYYY-MM-DD.'}), 400

    # SEC-H2: lock a parent number after 5 wrong birthdays in an hour, whatever
    # address the guesses come from.
    lock_key = cleaned_phone_input[-10:]
    if _recent_failures('student_login_failed', lock_key, 60) >= 5:
        return jsonify({'error': 'Too many attempts. Please try again in an hour or ask your teacher for your Family Access Code.'}), 429

    # Query student profiles matching DOB
    profiles = StudentProfile.query.filter_by(date_of_birth=dob_date).all()

    # Filter matching profiles by parent phone
    matching_profiles = []
    for p in profiles:
        if p.parent_phone:
            cleaned_db_phone = re.sub(r'[^0-9]', '', p.parent_phone).lstrip('0')
            if cleaned_db_phone == cleaned_phone_input:
                matching_profiles.append(p)

    if not matching_profiles:
        _record_failure('student_login_failed', lock_key)
        return jsonify({'error': 'No matching student record found.'}), 401

    # Twin / Sibling resolution
    if len(matching_profiles) > 1 and not student_id:
        return jsonify({
            'requires_name_selection': True,
            'students': [{'id': p.id, 'name': p.name, 'avatar_emoji': p.avatar_emoji or '🎓'} for p in matching_profiles]
        }), 200

    # If student_id is provided, select that one specifically
    selected_profile = None
    if student_id:
        # Verify the student_id is indeed one of the matches
        for p in matching_profiles:
            if p.id == int(student_id):
                selected_profile = p
                break
        if not selected_profile:
            return jsonify({'error': 'Selected student does not match credentials.'}), 400
    else:
        selected_profile = matching_profiles[0]

    # Generate secure dynamic student User if it doesn't exist
    student_username = f"student_{selected_profile.id}@thetutortrack.com"
    legacy_username = f"student_{selected_profile.id}@tutortrack.ai"
    student_user = User.query.filter(User.username.in_([student_username, legacy_username])).first()
    if student_user and student_user.username == legacy_username:
        student_user.username = student_username
    if not student_user:
        try:
            from werkzeug.security import generate_password_hash
            import os
            # Build student user
            student_user = User(
                username=student_username,
                password_hash=generate_password_hash(os.urandom(16).hex()),
                role='student',
                is_verified=True,
                is_approved=True,
                has_completed_profile_onboarding=True,
                display_name=selected_profile.name,
                linked_teacher_id=selected_profile.batch.course_class.user_id if selected_profile.batch and selected_profile.batch.course_class else None,
                linked_batch_id=selected_profile.batch_id,
                student_code=selected_profile.family_access_code
            )
            db.session.add(student_user)
            if not safe_commit():
                return jsonify({'error': 'Failed to initialize student session. Please try again.'}), 500
        except Exception as e:
            db.session.rollback()
            current_app.logger.error("Student session init failed: %s", e, exc_info=True)
            return jsonify({'error': 'Failed to initialize student session. Please try again.'}), 500

    # Ensure profile is linked to this user for standard features
    if selected_profile.student_user_id != student_user.id:
        selected_profile.student_user_id = student_user.id
        if not safe_commit():
            return jsonify({'error': 'Database error linking student profile.'}), 500

    # Generate JWT Token (expires in 24 hours)
    secret_key = current_app.config.get('SECRET_KEY', 'dev-only-local-secret-key')
    payload = {
        'student_profile_id': selected_profile.id,
        'user_id': student_user.id,
        'role': 'student',
        'exp': datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=24)
    }
    token = jwt.encode(payload, secret_key, algorithm='HS256')

    # Automatically set session cookie and standard Flask session values
    _start_session(student_user, {
        'student_profile_id': selected_profile.id,
        'student_profile_name': selected_profile.name,
    })

    return jsonify({
        'success': True,
        'token': token,
        'requires_name_selection': False,
        'student': {
            'id': selected_profile.id,
            'name': selected_profile.name
        }
    }), 200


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
    Only when the secret Family Access Code (STU-XXXXXX) is provided is direct web access granted.
    """
    import re
    import urllib.parse
    import secrets
    from app.models.student import StudentProfile, Student
    from app.models.course import Batch
    from app.models.user import User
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
    if len(code_candidate) >= 8:
        profile_by_code = StudentProfile.query.filter(
            db.func.upper(StudentProfile.family_access_code) == code_candidate
        ).first()
        if profile_by_code:
            matching_profiles.append(profile_by_code)
            is_code_login = True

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

        all_profiles = StudentProfile.query.filter(
            StudentProfile.parent_phone.isnot(None)
        ).all()

        for p in all_profiles:
            p_digits = re.sub(r'[^0-9]', '', p.parent_phone or '')
            if len(p_digits) >= 10 and p_digits[-10:] == clean_10:
                matching_profiles.append(p)

        if not matching_profiles:
            legacy_students = Student.query.filter(Student.parent_phone.isnot(None)).all()
            for s in legacy_students:
                s_digits = re.sub(r'[^0-9]', '', s.parent_phone or '')
                if len(s_digits) >= 10 and s_digits[-10:] == clean_10:
                    matching_profiles.append(s)

    if not matching_profiles:
        return jsonify({
            'error': 'No enrolled student found with this mobile number or Family Access Code. Please check the number or contact your teacher.'
        }), 404

    # Resolve any legacy Student objects to concrete StudentProfile records with access tokens
    resolved_profiles = []
    for item in matching_profiles:
        if isinstance(item, Student):
            course = item.course
            batch = course.batches[0] if course and course.batches else None
            if not batch and course:
                batch = Batch(
                    name="Main Batch",
                    course_class_id=course.id,
                    institute_id=course.institute_id
                )
                db.session.add(batch)
                db.session.flush()
            sp = StudentProfile.query.filter_by(name=item.name, batch_id=batch.id).first() if batch else None
            if not sp and batch:
                from app.helpers import _generate_family_code
                sp = StudentProfile(
                    name=item.name,
                    batch_id=batch.id,
                    parent_phone=item.parent_phone or None,
                    access_token=secrets.token_urlsafe(24),
                    family_access_code=_generate_family_code(),
                    account_status="pending",
                    institute_id=batch.institute_id,
                )
                db.session.add(sp)
                safe_commit()
            if sp:
                resolved_profiles.append(sp)
        elif isinstance(item, StudentProfile):
            resolved_profiles.append(item)

    if not resolved_profiles:
        return jsonify({
            'error': 'No active student profile found. Please contact your teacher.'
        }), 404

    base_url = public_base_url()
    students_data = []

    # If user provided a secret Family Access Code, establish an authenticated parent session.
    # SEC-C2: the code may only ever sign in a *parent* account. Teacher, admin and
    # student accounts are never reachable through a family code, and accounts are
    # never matched by a partial ("contains") phone or email search.
    if is_code_login:
        first_profile = resolved_profiles[0]
        p_digits = re.sub(r'[^0-9]', '', first_profile.parent_phone or '')
        phone_10 = p_digits[-10:] if len(p_digits) >= 10 else ''
        phone_tag = phone_10 or (first_profile.family_access_code or str(first_profile.id)).lower()
        parent_username = f"parent_{phone_tag}@tutortrack.local"

        parent_user = None
        if first_profile.parent_id:
            linked = db.session.get(User, first_profile.parent_id)
            if linked and linked.role == 'parent':
                parent_user = linked
        if parent_user is None:
            parent_user = User.query.filter_by(username=parent_username, role='parent').first()
        if parent_user is None:
            if User.query.filter_by(username=parent_username).first():
                # Username taken by a non-parent account: refuse rather than merge.
                return jsonify({'error': 'Please ask your teacher to resend your access link.'}), 409
            parent_user = User(
                username=parent_username,
                password_hash=generate_password_hash(secrets.token_hex(16)),
                role='parent',
                is_verified=True,
                is_approved=True,
                consent_granted=True,
                display_name='Parent',
            )
            db.session.add(parent_user)
            safe_commit()
        elif not parent_user.consent_granted:
            parent_user.consent_granted = True
            safe_commit()

    for p in resolved_profiles:
        # Ensure secure access token exists
        if not p.access_token:
            p.access_token = secrets.token_urlsafe(24)
            safe_commit()

        if not p.family_access_code:
            from app.helpers import _generate_family_code
            p.family_access_code = _generate_family_code()
            safe_commit()

        if is_code_login and p.parent_id != parent_user.id:
            current_link = db.session.get(User, p.parent_id) if p.parent_id else None
            # Only fill an empty link, or replace one that wrongly points at a
            # non-parent account (left over from the old loose phone matching).
            if current_link is None or current_link.role != 'parent':
                p.parent_id = parent_user.id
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
                    to_number=clean_dest,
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

    # Case 1: Family Access Code provided -> Direct Web Authentication allowed
    if is_code_login:
        try:
            _start_session(parent_user)
        except Exception as e:
            log.warning(f"Parent session login error: {e}")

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
    masked_phone = f"+91 {clean_10[:2]}*** ***{clean_10[-2:]}" if len(clean_10) == 10 else f"{clean_10[:2]}***{clean_10[-2:]}"

    return jsonify({
        'success': True,
        'is_code': False,
        'message': f"A secure access link has been sent to your WhatsApp on {masked_phone}.",
        'masked_phone': masked_phone
    }), 200


@bp.route('/api/auth/parent/verify-otp', methods=['POST'])
def api_parent_verify_otp():
    """Backward compatibility: redirects directly to magic link flow."""
    return api_parent_request_otp()


@bp.route('/api/parent/grant-consent', methods=['POST'])
@login_required
def parent_grant_consent():
    from app import db
    from app.models.user import ConsentAuditLog
    if not (current_user.role in ('parent', 'admin') or getattr(current_user, 'is_parent_account', False) or getattr(current_user, 'is_superadmin', False)):
        return jsonify({'error': 'Unauthorized'}), 403

    current_user.consent_granted = True
    current_user.consent_timestamp = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)

    # Log explicit consent audit trail (handling potential proxy headers)
    ip_addr = request.headers.get('X-Forwarded-For', request.remote_addr or '127.0.0.1').split(',')[0].strip()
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


@bp.route('/teacher/onboarding', methods=['GET', 'POST'])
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

                    # Try to resize/crop manually if pillow is installed (optional fallback)
                    try:
                        from PIL import Image
                        im = Image.open(save_path)
                        im.thumbnail((256, 256))
                        im.save(save_path)
                    except Exception:
                        pass

                    current_user.avatar_url = f"/static/uploads/avatars/{new_filename}"

        # If user specified an institute name or registered as institute type, create Institute
        is_institute_account = str(payload.get('is_institute', '')).lower() == 'true' or request.args.get('type') == 'institute'
        if (is_institute_account or institute_name) and not current_user.institute_admin_of:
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
                    clean_phone = whatsapp_service.clean_phone(current_user.phone_number)
                    t_name = current_user.display_name or "Educator"
                    whatsapp_service.send_teacher_welcome(clean_phone, t_name)
                except Exception as wa_err:
                    log.warning("Teacher onboarding WhatsApp welcome dispatch: %s", wa_err)
            # Log action
            try:
                from app.models.user import AuditLog
                ip_addr = request.headers.get('X-Forwarded-For', request.remote_addr or '127.0.0.1').split(',')[0].strip()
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

            return redirect(url_for('dashboard'))

    return render_template('onboarding.html')


@bp.route('/student/onboarding', methods=['GET', 'POST'])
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

    ip_addr = request.headers.get('X-Forwarded-For', request.remote_addr or '127.0.0.1').split(',')[0].strip()[:45]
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


# ---------------------------------------------------------------------------
# Teacher WhatsApp OTP Verification
# ---------------------------------------------------------------------------

@bp.route('/api/auth/teacher/request-otp', methods=['POST'])
@login_required
def api_teacher_request_otp():
    """Generates and dispatches a WhatsApp OTP to a teacher's phone number."""
    from app import User
    from blueprints.whatsapp_api import _send_whatsapp_message
    from flask import current_app, jsonify, request
    import re
    import datetime
    import secrets

    data = request.get_json() or {}
    phone_input = data.get('phone', '').strip()

    if not phone_input:
        return jsonify({'error': 'Phone number is required.'}), 400

    # Normalise format: E.164 standard (e.g. +919876543210)
    cleaned_phone = "+" + re.sub(r'[^0-9]', '', phone_input).lstrip('0')
    if len(cleaned_phone) < 10:
         return jsonify({'error': 'Invalid phone number format.'}), 400

    # Check if number already verified by another teacher
    existing_user = User.query.filter(
        User.phone_number == cleaned_phone,
        User.id != current_user.id
    ).first()
    if existing_user:
        return jsonify({'error': 'This phone number is already registered to another account.'}), 409

    # Rate limiting: request cooldown
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    if current_user.otp_cooldown_ends_at and current_user.otp_cooldown_ends_at > now:
        remaining = int((current_user.otp_cooldown_ends_at - now).total_seconds())
        return jsonify({'error': f'Please wait {remaining} seconds before requesting a new OTP.'}), 429

    # Generate 6-digit OTP and set expiry (5 minutes)
    otp = str(secrets.randbelow(900000) + 100000)
    current_user.otp_code = otp
    current_user.otp_expiry = now + datetime.timedelta(minutes=5)
    current_user.temp_phone = cleaned_phone
    current_user.otp_attempts = 0
    current_user.otp_cooldown_ends_at = now + datetime.timedelta(seconds=60) # 60s cooldown

    # In test/sandbox environments, log the OTP for testing
    current_app.logger.info(f"[WHATSAPP OTP] For teacher {current_user.username}: {otp}")

    from app.helpers import safe_commit
    if not safe_commit():
        return jsonify({'error': 'Database error. Please try again.'}), 500

    # Dispatch OTP via WhatsApp
    try:
        body = (
            f"Your verification code for The Tutor Track is: *{otp}*\n"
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

    if not current_user.otp_code or not current_user.temp_phone:
        return jsonify({'error': 'No pending OTP verification request found.'}), 400

    # Limit attempts
    if current_user.otp_attempts >= 3:
        return jsonify({'error': 'Too many failed attempts. Please request a new OTP.'}), 429

    # Expiry check
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    if current_user.otp_expiry and current_user.otp_expiry < now:
        return jsonify({'error': 'OTP has expired. Please request a new one.'}), 400

    # Constant-time comparison
    if not hmac.compare_digest(current_user.otp_code, otp_input):
        current_user.otp_attempts = (current_user.otp_attempts or 0) + 1
        db.session.commit()
        return jsonify({'error': 'Invalid OTP code. Please check and try again.'}), 401

    # Update phone status
    current_user.phone_number = current_user.temp_phone
    current_user.phone_verified = True

    # Clear OTP columns
    current_user.otp_code = None
    current_user.otp_expiry = None
    current_user.temp_phone = None
    current_user.otp_attempts = 0
    current_user.otp_cooldown_ends_at = None

    db.session.commit()
    return jsonify({'success': True, 'message': 'Phone number successfully verified!'}), 200


