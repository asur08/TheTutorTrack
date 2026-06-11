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
    password = request.form.get('password')
    confirm = request.form.get('confirm_password')
    is_strong, pw_error = validate_password_strength(password)
    if not is_strong:
        flash(pw_error, 'error')
        return redirect(url_for('pages.settings'))
    if password != confirm:
        flash('Passwords do not match.', 'error')
        return redirect(url_for('pages.settings'))
    current_user.password_hash = generate_password_hash(password, method='pbkdf2:sha256')
    safe_commit('Password updated successfully.')
    return redirect(url_for('pages.settings'))

@bp.route('/settings/update_display_name', methods=['POST'])
@login_required
def update_display_name():
    name = request.form.get('display_name', '').strip()
    if name:
        current_user.display_name = name
        safe_commit('Display name updated.')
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
    return render_template('support_center.html')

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

