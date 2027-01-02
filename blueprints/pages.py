"""
Pages blueprint: static content, settings, support center, and generic legal pages.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, session, current_app, g,
)
from flask_login import login_required, current_user
from sqlalchemy.orm.attributes import flag_modified
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, limiter
from app.helpers import normalise_phone, phone_owner, public_url, safe_commit, send_email_async, validate_password_strength  # noqa: E402
from app.security import PROFILE_UPDATE_ALLOWED_FIELDS, enforce_allowlist

bp = Blueprint('pages', __name__)

@bp.route('/settings')
@login_required
def settings():
    return render_template('settings.html')

@bp.route('/settings/change-password', methods=['POST'])
@login_required
def change_password():
    if request.is_json or request.headers.get('Accept') == 'application/json':
        data = request.get_json() or {}
        current_password = data.get('current_password')
        password = data.get('new_password') or data.get('password')
        confirm = data.get('confirm_password')
    else:
        current_password = request.form.get('current_password')
        password = request.form.get('new_password') or request.form.get('password')
        confirm = request.form.get('confirm_password')

    # An open session is not enough to set a password, for anybody.
    from werkzeug.security import check_password_hash
    if not current_password or not check_password_hash(current_user.password_hash, current_password):
        error = 'Incorrect current password.'
        if (current_user.app_metadata or {}).get('provider') == 'google':
            error += ' If you sign in with Google and have none yet, sign out and use "Forgot password?" to set one.'
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({'error': error}), 400
        flash(error, 'error')
        return redirect(url_for('pages.settings'))

    if not password:
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({'error': 'New password is required.'}), 400
        flash('New password is required.', 'error')
        return redirect(url_for('pages.settings'))

    is_strong, pw_error = validate_password_strength(password)
    if not is_strong:
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({'error': pw_error}), 400
        flash(pw_error, 'error')
        return redirect(url_for('pages.settings'))
    if password != confirm:
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({'error': 'Passwords do not match.'}), 400
        flash('Passwords do not match.', 'error')
        return redirect(url_for('pages.settings'))

    current_user.password_hash = generate_password_hash(password, method='pbkdf2:sha256')
    # SEC-M3: rotate the session token so other devices are signed out;
    # this browser keeps its session.
    import secrets as _secrets
    current_user.session_token = _secrets.token_hex(16)
    session['_sess_tok'] = current_user.session_token
    if safe_commit('Password updated successfully.'):
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({'success': True, 'message': 'Password updated successfully.'}), 200
    else:
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({'error': 'Failed to save new password.'}), 500
    return redirect(url_for('pages.settings'))

@bp.route('/settings/update-profile', methods=['POST'])
@limiter.limit("20 per hour")
@login_required
@enforce_allowlist(PROFILE_UPDATE_ALLOWED_FIELDS)
def update_profile():
    data = getattr(g, 'safe_payload', None) or {}
    display_name = str(data.get('display_name', '')).strip()
    institute_name = str(data.get('institute_name', '')).strip()
    email = str(data.get('email', '')).strip()
    upi_id = str(data.get('upi_id', '')).strip()
    phone_number = str(data.get('phone_number', '')).strip()
    referral_code = str(data.get('referral_code', '')).strip()

    from app.models.user import User
    import re

    # Validate email/username
    # SEC-C3: an email change is never applied directly. Emails are compared
    # case-insensitively, and the new address must be confirmed through a link
    # sent to it, so nobody can take over an address (e.g. an admin's) by typing it.
    email = email.lower()
    pending_email_message = None
    if email and email != (current_user.username or '').lower():
        if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
            if request.is_json or request.headers.get('Accept') == 'application/json':
                return jsonify({'error': 'Invalid email format.'}), 400
            flash('Invalid email format.', 'error')
            return redirect(url_for('pages.settings'))

        from app.helpers import is_internal_address
        from blueprints.auth import is_admin_email
        error, status = None, 400
        if is_internal_address(email) and not is_admin_email(email):
            error = 'Please use your own email address.'
        elif not check_password_hash(current_user.password_hash or '', str(data.get('current_password') or '')):
            error, status = (
                'To change your email, type your current password. If you sign in with Google, '
                'use "Forgot password?" on the login page to set one first.'), 403
        if error:
            if request.is_json or request.headers.get('Accept') == 'application/json':
                return jsonify({'error': error}), status
            flash(error, 'error')
            return redirect(url_for('pages.settings'))

        # Check uniqueness (case-insensitive)
        existing = User.query.filter(
            db.func.lower(User.username) == email, User.id != current_user.id
        ).first()
        if existing:
            if request.is_json or request.headers.get('Accept') == 'application/json':
                return jsonify({'error': 'This email is already in use.'}), 409
            flash('This email is already in use.', 'error')
            return redirect(url_for('pages.settings'))

        _send_email_change_confirmation(current_user, email)
        _send_email_change_alert(current_user, email)
        pending_email_message = f'We sent a confirmation link to {email}. Your email changes once you open it.'

    # Phone number first: a refused number must leave everything unchanged
    if 'phone_number' in data:
        cleaned_phone = normalise_phone(phone_number)
        error, status = None, 400
        if phone_number and not cleaned_phone:
            error = 'Invalid phone number format.'
        elif cleaned_phone and phone_owner(cleaned_phone, exclude_user_id=current_user.id):
            error, status = 'This phone number is already registered to another account.', 409
        if error:
            db.session.rollback()
            if request.is_json or request.headers.get('Accept') == 'application/json':
                return jsonify({'error': error}), status
            flash(error, 'error')
            return redirect(url_for('pages.settings'))

        # A new number has to be proved again. The same number typed another
        # way ("98765 00001") is still the same number.
        if cleaned_phone != normalise_phone(current_user.phone_number):
            current_user.phone_verified = False
        current_user.phone_number = cleaned_phone
        # Always save the two together (see api_teacher_verify_otp).
        flag_modified(current_user, 'phone_number')
        flag_modified(current_user, 'phone_verified')

    # Update display name
    if display_name:
        current_user.display_name = display_name

    # Update institute name
    if institute_name:
        current_user.institute_name = institute_name
        # Only the name shown on this teacher's own reports. Making or joining
        # an institute has its own pages: doing it here moved teachers out of
        # the institute they worked for.

    # Update UPI ID
    # SEC-M8: fee payments go to this UPI ID, so every change is emailed to the
    # account owner, letting them spot a hijacked account.
    # A form that doesn't show the field must not empty it.
    new_upi = (upi_id or None) if 'upi_id' in data else current_user.upi_id
    if new_upi != current_user.upi_id:
        _send_upi_change_alert(current_user, current_user.upi_id, new_upi)
    current_user.upi_id = new_upi

    # Handle Referral / Offer Code
    promo_message = None
    if referral_code and current_user.role in ('teacher', 'admin'):
        try:
            from app.services.referral_service import ReferralService
            if ReferralService.is_founding_coupon(referral_code):
                applied, msg = ReferralService.apply_founding_coupon(current_user)
                promo_message = msg
            else:
                ref = ReferralService.link_teacher_referral(current_user, referral_code)
                if ref:
                    promo_message = "✓ Referral code linked! You will receive 50% off for your first 3 billing cycles."
        except Exception as ref_err:
            current_app.logger.warning("Referral code application in update_profile failed: %s", ref_err)

    # Mark profile onboarding completed
    # For a student this mark means the age check is done, so a name must not set it.
    if current_user.role != 'student' and (display_name or upi_id or institute_name):
        current_user.has_completed_profile_onboarding = True

    if safe_commit('Profile updated successfully!'):
        # Once per account: this paid message used to go out on every save.
        from blueprints.auth import _send_teacher_welcome_once
        _send_teacher_welcome_once(current_user)

        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({
                'success': True,
                'message': pending_email_message or promo_message or 'Profile updated successfully!',
                'promo_message': promo_message,
                'user': {
                    'display_name': current_user.display_name,
                    'institute_name': current_user.institute_name or (current_user.primary_institute.name if current_user.primary_institute else ''),
                    'username': current_user.username,
                    'upi_id': current_user.upi_id,
                    'phone_number': current_user.phone_number,
                    'phone_verified': current_user.phone_verified,
                    'has_completed_profile_onboarding': current_user.has_completed_profile_onboarding
                }
            }), 200
        return redirect(url_for('pages.settings'))
    else:
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({'error': 'Failed to save profile changes.'}), 500
        return redirect(url_for('pages.settings'))

_EMAIL_CHANGE_SALT = 'email-change'


def _email_serializer():
    from itsdangerous import URLSafeTimedSerializer
    return URLSafeTimedSerializer(current_app.secret_key)


def _email_change_mark(user) -> str:
    """Changes with the password and the email, so a link asked for before
    either of them changed stops working."""
    import hashlib
    return hashlib.sha256(f'{user.username}|{user.password_hash}'.encode()).hexdigest()[:16]


def _send_email_change_confirmation(user, new_email):
    """Email a one-hour confirmation link to the NEW address (SEC-C3)."""
    from flask_mail import Message
    token = _email_serializer().dumps(
        {'uid': user.id, 'email': new_email, 'mark': _email_change_mark(user)}, salt=_EMAIL_CHANGE_SALT)
    link = public_url('pages.confirm_email_change', token=token)
    msg = Message(
        "Confirm your new The Tutor Track email",
        recipients=[new_email],
        body=(
            "Someone asked to use this address for an account on The Tutor Track.\n\n"
            f"If it was you, confirm within one hour:\n{link}\n\n"
            "If it wasn't you, ignore this email and nothing will change."
        ),
    )
    try:
        send_email_async(msg)
    except Exception as exc:  # pragma: no cover - mail outages shouldn't 500
        current_app.logger.warning("email change confirmation not sent: %s", exc)


def _send_email_change_alert(user, new_email):
    """Tell the present address that a change was asked for."""
    from flask_mail import Message
    from app.helpers import has_real_email
    if not has_real_email(user.username):
        return
    msg = Message(
        "Your The Tutor Track email is about to change",
        recipients=[user.username],
        body=(
            f"Someone signed in to your account asked to change its email to {new_email}. "
            "It changes once that address is confirmed.\n\n"
            "If this wasn't you, change your password now and contact support."
        ),
    )
    try:
        send_email_async(msg)
    except Exception as exc:  # pragma: no cover
        current_app.logger.warning("email change alert not sent: %s", exc)


def _send_upi_change_alert(user, old_upi, new_upi):
    """Tell the account owner their payout UPI ID changed (SEC-M8)."""
    from flask_mail import Message
    if not user.username or '@' not in user.username:
        return
    msg = Message(
        "Your The Tutor Track UPI ID was changed",
        recipients=[user.username],
        body=(
            f"The UPI ID that parents pay fees to was changed from {old_upi or 'none'} "
            f"to {new_upi or 'none'}.\n\nIf you didn't do this, reset your password now "
            "and contact support."
        ),
    )
    try:
        send_email_async(msg)
    except Exception as exc:  # pragma: no cover
        current_app.logger.warning("UPI change alert not sent: %s", exc)


@bp.route('/settings/confirm-email/<token>')
@login_required
def confirm_email_change(token):
    from itsdangerous import BadSignature, SignatureExpired
    from app.models.user import User
    try:
        data = _email_serializer().loads(token, salt=_EMAIL_CHANGE_SALT, max_age=3600)
    except SignatureExpired:
        flash('That link has expired. Please change your email again.', 'error')
        return redirect(url_for('pages.settings'))
    except BadSignature:
        flash('Invalid confirmation link.', 'error')
        return redirect(url_for('pages.settings'))
    if data.get('uid') != current_user.id:
        flash('Please sign in to the account that asked for this change.', 'error')
        return redirect(url_for('pages.settings'))
    if data.get('mark') != _email_change_mark(current_user):
        flash('That link no longer works. Please change your email again.', 'error')
        return redirect(url_for('pages.settings'))
    new_email = str(data.get('email') or '').lower()
    taken = User.query.filter(db.func.lower(User.username) == new_email, User.id != current_user.id).first()
    if not new_email or taken:
        flash('This email is already in use.', 'error')
        return redirect(url_for('pages.settings'))
    current_user.username = new_email
    safe_commit('Your email address has been updated.')
    return redirect(url_for('pages.settings'))


@bp.route('/settings/upload_logo', methods=['POST'])
@login_required
def upload_logo():
    import os
    from werkzeug.utils import secure_filename
    from flask_login import current_user

    current_app.logger.debug("DEBUG UPLOAD_LOGO: SESSION = %s", dict(session))
    current_app.logger.debug("DEBUG UPLOAD_LOGO: USER = %s AUTH = %s PLAN = %s", current_user, current_user.is_authenticated, getattr(current_user, 'plan_type', None))

    # Tier guard: only 'center' and 'enterprise' can upload custom logo.
    if current_user.plan_type not in ['center', 'enterprise']:
        flash('Branded Academy logo is a premium feature available only on Center and Enterprise plans.', 'error')
        return redirect(url_for('pages.settings'))

    if 'logo' not in request.files:
        flash('No file part', 'error')
        return redirect(url_for('pages.settings'))

    file = request.files['logo']
    if file.filename == '':
        flash('No file selected', 'error')
        return redirect(url_for('pages.settings'))

    if file:
        filename = secure_filename(file.filename)
        ext = os.path.splitext(filename)[1].lower()
        # SEC-H5: no SVG. An SVG can carry script that runs on our domain.
        if ext not in ['.png', '.jpg', '.jpeg', '.gif', '.webp']:
            flash('Only image files (PNG, JPG, JPEG, GIF, SVG, WEBP) are allowed.', 'error')
            return redirect(url_for('pages.settings'))

        upload_dir = os.path.join('static', 'uploads', 'logos')
        os.makedirs(upload_dir, exist_ok=True)

        # Save as logo_<user_id><ext>
        new_filename = f"logo_{current_user.id}{ext}"
        save_path = os.path.join(upload_dir, new_filename)
        file.save(save_path)

        # Update current_user.app_metadata
        metadata = dict(current_user.app_metadata or {})
        metadata['logo_url'] = f"/static/uploads/logos/{new_filename}"
        current_user.app_metadata = metadata

        safe_commit('Academy logo uploaded successfully!')

    return redirect(url_for('pages.settings'))

@bp.route('/support')
def support_center():
    tickets = []
    if current_user.is_authenticated:
        from app.models.misc import SupportTicket
        tickets = SupportTicket.query.filter_by(user_id=current_user.id).order_by(SupportTicket.created_at.desc()).all()
    return render_template('support_center.html', tickets=tickets)

@bp.route('/privacy')
def privacy():
    return render_template('privacy.html')

@bp.route('/terms')
def terms():
    return render_template('terms.html')

@bp.route('/refund')
def refund():
    return render_template('refund.html')


@bp.route('/contact')
def contact():
    return render_template('contact.html')

@bp.route('/upgrade')
@login_required
def upgrade_prompt():
    return render_template('upgrade_prompt.html')

@bp.route('/topup', methods=['POST'])
def topup_credits():
    import os

    if not current_user.is_authenticated:
        return jsonify({"error": "Unauthenticated"}), 401

    if current_user.role != 'teacher':
        return jsonify({"error": "Forbidden: Teachers only"}), 403

    # C7: this route grants credits without any payment, so it never runs in
    # production. Real purchases go through Razorpay from the Billing page
    # (ai_credits_topup, 100 credits for Rs 149). ALLOW_FREE_TOPUP=true keeps
    # it usable in dev/staging/demo environments.
    # SEC-L9: free credits only when a server is explicitly marked as a demo
    # (ALLOW_FREE_TOPUP=true). Any server we can't prove is a dev box counts
    # as production, including the Hetzner/Lightsail setup.
    from app.config import is_production as _live

    is_production = _live() or os.environ.get('APP_ENV') not in ('development', 'testing')
    if is_production and os.environ.get('ALLOW_FREE_TOPUP', '').lower() != 'true':
        current_app.logger.warning(
            "topup_credits blocked in production for user %s (no payment flow wired)",
            current_user.id,
        )
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({"error": "Top-up purchases are temporarily unavailable."}), 503
        flash("Top-up purchases are temporarily unavailable. Please contact support.", "error")
        return redirect(url_for('pages.upgrade_prompt'))

    from app.plan_limits import ai_credit_pack
    pack_credits = ai_credit_pack()['credits']
    current_user.ai_credits = (current_user.ai_credits or 0) + pack_credits
    if not safe_commit(f'Successfully topped up with {pack_credits} AI credits!'):
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({"error": "Failed to top up credits."}), 500
        return redirect(url_for('pages.upgrade_prompt'))

    if request.is_json or request.headers.get('Accept') == 'application/json':
        return jsonify({"success": True, "credits": current_user.ai_credits}), 200

    return redirect(url_for('pages.upgrade_prompt'))

@bp.route('/delete_my_account', methods=['POST'])
@login_required
def delete_my_account():
    from flask_login import logout_user
    user = current_user
    if user.is_superadmin:
        flash('Superadmin accounts cannot be self-deleted.', 'error')
        return redirect(url_for('pages.settings'))
    subscription_id = (user.app_metadata or {}).get('razorpay_subscription_id')
    if subscription_id:
        from app.services.payment_service import payment_service
        if not payment_service.cancel_subscription(subscription_id):
            flash('We could not stop your subscription, so your account was not deleted. '
                  'Please try again or write to support.', 'error')
            return redirect(url_for('pages.settings'))
    user.account_status = 'deleted'
    user.end_all_sessions()
    if not safe_commit('Your account has been deleted. We are sorry to see you go.'):
        return redirect(url_for('pages.settings'))
    logout_user()
    return redirect(url_for('auth.signup'))

