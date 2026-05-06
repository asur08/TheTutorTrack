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
    url_for, flash, jsonify, abort,
)
from flask_login import login_required, current_user, logout_user
from werkzeug.security import generate_password_hash
from itsdangerous import SignatureExpired, BadSignature
import os

bp = Blueprint('auth', __name__)


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------

@bp.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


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
        return redirect(url_for('login'))
    except BadSignature:
        flash('Invalid reset link.', 'error')
        return redirect(url_for('login'))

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
            return redirect(url_for('login'))
        user.password_hash = generate_password_hash(
            new_password, method='pbkdf2:sha256')
        db.session.commit()
        flash('Password updated successfully. Please sign in.', 'success')
        return redirect(url_for('login'))

    return render_template('reset_password.html', token=token)
