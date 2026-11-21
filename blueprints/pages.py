"""
Pages blueprint: static content, settings, support center, and generic legal pages.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, session, current_app
)
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash

from app.helpers import safe_commit, validate_password_strength  # noqa: E402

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

    # Verify current password if not registered through Google
    if current_user.app_metadata.get('provider') != 'google':
        from werkzeug.security import check_password_hash
        if not current_password or not check_password_hash(current_user.password_hash, current_password):
            if request.is_json or request.headers.get('Accept') == 'application/json':
                return jsonify({'error': 'Incorrect current password.'}), 400
            flash('Incorrect current password.', 'error')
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
    if safe_commit('Password updated successfully.'):
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({'success': True, 'message': 'Password updated successfully.'}), 200
    else:
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({'error': 'Failed to save new password.'}), 500
    return redirect(url_for('pages.settings'))

@bp.route('/settings/update-profile', methods=['POST'])
@login_required
def update_profile():
    if request.is_json or request.headers.get('Accept') == 'application/json':
        data = request.get_json() or {}
        display_name = data.get('display_name', '').strip()
        institute_name = data.get('institute_name', '').strip()
        email = data.get('email', '').strip()
        upi_id = data.get('upi_id', '').strip()
        phone_number = data.get('phone_number', '').strip()
        referral_code = data.get('referral_code', '').strip()
    else:
        display_name = request.form.get('display_name', '').strip()
        institute_name = request.form.get('institute_name', '').strip()
        email = request.form.get('email', '').strip()
        upi_id = request.form.get('upi_id', '').strip()
        phone_number = request.form.get('phone_number', '').strip()
        referral_code = request.form.get('referral_code', '').strip()

    from app.models.user import User
    import re

    # Validate email/username
    if email and email != current_user.username:
        if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
            if request.is_json or request.headers.get('Accept') == 'application/json':
                return jsonify({'error': 'Invalid email format.'}), 400
            flash('Invalid email format.', 'error')
            return redirect(url_for('pages.settings'))

        # Check uniqueness
        existing = User.query.filter(User.username == email, User.id != current_user.id).first()
        if existing:
            if request.is_json or request.headers.get('Accept') == 'application/json':
                return jsonify({'error': 'This email is already in use.'}), 409
            flash('This email is already in use.', 'error')
            return redirect(url_for('pages.settings'))

        current_user.username = email

    # Update display name
    if display_name:
        current_user.display_name = display_name

    # Update institute name
    if institute_name:
        current_user.institute_name = institute_name
        if not getattr(current_user, 'institute_admin_of', None) and current_user.role in ('teacher', 'admin'):
            try:
                from app.services import InstituteService
                inst = InstituteService.create_institute(
                    name=institute_name,
                    admin_user_id=current_user.id
                )
                current_user.primary_institute_id = inst.id
                current_user.institute_admin_of = inst.id
            except Exception as inst_err:
                current_app.logger.warning("Institute creation during profile update: %s", inst_err)

    # Update UPI ID
    current_user.upi_id = upi_id if upi_id else None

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
    if display_name or upi_id or institute_name:
        current_user.has_completed_profile_onboarding = True

    # Update Phone Number (reset verification if changed)
    if phone_number != (current_user.phone_number or ''):
        cleaned_phone = "+" + re.sub(r'[^0-9]', '', phone_number).lstrip('0') if phone_number else None
        if cleaned_phone:
            if len(cleaned_phone) < 10:
                if request.is_json or request.headers.get('Accept') == 'application/json':
                    return jsonify({'error': 'Invalid phone number format.'}), 400
                flash('Invalid phone number format.', 'error')
                return redirect(url_for('pages.settings'))

            existing_phone = User.query.filter(User.phone_number == cleaned_phone, User.id != current_user.id).first()
            if existing_phone:
                if request.is_json or request.headers.get('Accept') == 'application/json':
                    return jsonify({'error': 'This phone number is already registered to another account.'}), 409
                flash('This phone number is already registered to another account.', 'error')
                return redirect(url_for('pages.settings'))

            current_user.phone_number = cleaned_phone
            current_user.phone_verified = False
        else:
            current_user.phone_number = None
            current_user.phone_verified = False

    if safe_commit('Profile updated successfully!'):
        if current_user.phone_number and current_user.role in ('teacher', 'admin'):
            try:
                from app.services.whatsapp_service import whatsapp_service
                clean_phone = whatsapp_service.clean_phone(current_user.phone_number)
                t_name = current_user.display_name or "Educator"
                wa_msg = (
                    f"👋 *Welcome to TutorTrack AI, {t_name}!* 🚀\n\n"
                    f"Your teacher workspace is all set up. You can manage your classes, student attendance, fee collections, and AI worksheets here.\n\n"
                    f"🔗 Log in anytime at: https://thetutortrack.com/login"
                )
                whatsapp_service.send_text(clean_phone, wa_msg)
            except Exception as wa_err:
                current_app.logger.warning("Teacher update_profile WhatsApp welcome dispatch: %s", wa_err)

        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({
                'success': True,
                'message': promo_message or 'Profile updated successfully!',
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
        if ext not in ['.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp']:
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

    # C7: this route grants credits without any payment verification. Until a
    # Razorpay top-up flow exists, it must not run in production (the upgrade
    # page advertises this as a paid Rs.25 pack). ALLOW_FREE_TOPUP=true keeps
    # it usable in dev/staging/demo environments.
    is_production = (
        os.environ.get('FLASK_ENV') == 'production' or bool(os.environ.get('RENDER'))
    )
    if is_production and os.environ.get('ALLOW_FREE_TOPUP', '').lower() != 'true':
        current_app.logger.warning(
            "topup_credits blocked in production for user %s (no payment flow wired)",
            current_user.id,
        )
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({"error": "Top-up purchases are temporarily unavailable."}), 503
        flash("Top-up purchases are temporarily unavailable. Please contact support.", "error")
        return redirect(url_for('pages.upgrade_prompt'))

    current_user.ai_credits = (current_user.ai_credits or 0) + 50
    if not safe_commit('Successfully topped up with 50 AI credits!'):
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
    user.account_status = 'deleted'
    if not safe_commit('Your account has been deleted. We are sorry to see you go.'):
        return redirect(url_for('pages.settings'))
    logout_user()
    return redirect(url_for('auth.signup'))

