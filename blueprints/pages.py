"""
Pages blueprint: static content, settings, support center, and generic legal pages.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, session, abort, current_app
)
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash

bp = Blueprint('pages', __name__)

@bp.route('/settings')
@login_required
def settings():
    return render_template('settings.html')

@bp.route('/settings/change-password', methods=['POST'])
@login_required
def change_password():
    from app import db
    password = request.form.get('password')
    confirm = request.form.get('confirm_password')
    if not password or len(password) < 8:
        flash('Password must be at least 8 characters.', 'error')
        return redirect(url_for('pages.settings'))
    if password != confirm:
        flash('Passwords do not match.', 'error')
        return redirect(url_for('pages.settings'))
    current_user.password_hash = generate_password_hash(password, method='pbkdf2:sha256')
    db.session.commit()
    flash('Password updated successfully.', 'success')
    return redirect(url_for('pages.settings'))

@bp.route('/settings/update_display_name', methods=['POST'])
@login_required
def update_display_name():
    from app import db
    name = request.form.get('display_name', '').strip()
    if name:
        current_user.display_name = name
        db.session.commit()
        flash('Display name updated.', 'success')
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
    from app import db
    if not current_user.is_authenticated:
        return jsonify({"error": "Unauthenticated"}), 401
    
    if current_user.role != 'teacher':
        return jsonify({"error": "Forbidden: Teachers only"}), 403

    current_user.ai_credits = (current_user.ai_credits or 0) + 50
    db.session.commit()
    flash('Successfully topped up with 50 AI credits!', 'success')
    
    if request.is_json or request.headers.get('Accept') == 'application/json':
        return jsonify({"success": True, "credits": current_user.ai_credits}), 200
        
    return redirect(url_for('pages.upgrade_prompt'))

@bp.route('/delete_my_account', methods=['POST'])
@login_required
def delete_my_account():
    from app import db
    from flask_login import logout_user
    user = current_user
    if user.is_superadmin:
        flash('Superadmin accounts cannot be self-deleted.', 'error')
        return redirect(url_for('pages.settings'))
    user.account_status = 'deleted'
    db.session.commit()
    logout_user()
    flash('Your account has been deleted. We are sorry to see you go.', 'success')
    return redirect(url_for('auth.signup'))

