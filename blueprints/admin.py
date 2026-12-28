"""
Admin blueprint: dashboard, user management, impersonation, approvals, tickets.

All routes require @login_required + @admin_required.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, session,
)
from flask_login import login_required, current_user, login_user
import datetime
import secrets

from app.helpers import admin_session_mark, safe_commit  # noqa: E402

bp = Blueprint('admin', __name__)


def _admin_required(f):
    """Inline admin gate — avoids circular import of decorator from app."""
    from functools import wraps

    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_superadmin:
            flash('You do not have permission to access this page.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@bp.route('/admin/dashboard')
@login_required
@_admin_required
def admin_dashboard():
    from app.models.user import User
    from app.models.misc import SupportTicket

    pending_teachers = User.query.filter_by(
        role='teacher', is_approved=False).all()
    all_teachers = User.query.filter_by(role='teacher').all()
    all_students = User.query.filter_by(role='student').all()
    all_admins = User.query.filter(User.is_superadmin.is_(True)).order_by(User.id).all()
    open_tickets = SupportTicket.query.filter_by(status='open').all()
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    active_trials = User.query.filter(
        User.role == 'student',
        User.trial_ends_at != None,  # noqa: E711
        User.trial_ends_at > now,
    ).count()
    expired_trials = User.query.filter(
        User.role == 'student',
        User.trial_ends_at != None,  # noqa: E711
        User.trial_ends_at <= now,
    ).count()
    referrals_count = User.query.filter(
        User.referred_by != None,  # noqa: E711
        User.referred_by != '',
    ).count()

    return render_template(
        'admin_dashboard.html',
        pending_teachers=pending_teachers,
        all_teachers=all_teachers,
        all_students=all_students,
        all_admins=all_admins,
        open_tickets=open_tickets,
        active_trials=active_trials,
        expired_trials=expired_trials,
        referrals_count=referrals_count,
    )


# ---------------------------------------------------------------------------
# Impersonation
# ---------------------------------------------------------------------------

@bp.route('/api/admin/impersonate/<int:user_id>', methods=['POST'])
@login_required
@_admin_required
def admin_impersonate(user_id):
    # SEC-L2: POST + CSRF token (a plain link could switch an admin into another
    # account), and every use is written to the audit log.
    from app.models.user import User, AuditLog
    from app.extensions import db

    target_user = User.query.get_or_404(user_id)
    if target_user.is_superadmin:
        flash('You cannot view the site as another admin.', 'danger')
        return redirect(url_for('admin.admin_dashboard'))
    if not current_user.session_token:
        current_user.session_token = secrets.token_hex(16)
    db.session.add(AuditLog(
        user_id=current_user.id, action='admin_impersonate', status='success',
        details=f'target_user_id={target_user.id}',
        ip_address=(request.remote_addr or '')[:45],
    ))
    db.session.commit()
    session['impersonator_id'] = current_user.id
    session['impersonator_mark'] = admin_session_mark(current_user)
    login_user(target_user)
    flash(f'Admin Mode: Viewing as {target_user.username}', 'success')
    return redirect(url_for('dashboard'))


@bp.route('/admin/stop_impersonating')
@login_required
def stop_impersonating():
    from app.models.user import User

    # An outdated "view as" session never gets here: load_user refuses it.
    impersonator_id = session.pop('impersonator_id', None)
    session.pop('impersonator_mark', None)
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
    return redirect(url_for('admin.admin_dashboard'))


# ---------------------------------------------------------------------------
# Teacher Approvals
# ---------------------------------------------------------------------------

@bp.route('/admin/approve_teacher/<int:teacher_id>', methods=['POST'])
@login_required
@_admin_required
def approve_teacher(teacher_id):
    from app.models.user import User

    teacher = User.query.get_or_404(teacher_id)
    if teacher.role == 'teacher':
        teacher.is_approved = True
        if not safe_commit(f'Teacher {teacher.username} approved.'):
            pass  # safe_commit flashes error
    return redirect(url_for('admin.admin_dashboard'))


# ---------------------------------------------------------------------------
# Support Tickets
# ---------------------------------------------------------------------------

@bp.route('/admin/resolve_ticket/<int:ticket_id>', methods=['POST'])
@login_required
@_admin_required
def resolve_ticket(ticket_id):
    from app.models.misc import SupportTicket

    ticket = SupportTicket.query.get_or_404(ticket_id)
    ticket.status = 'resolved'
    if not safe_commit(f'Ticket #{ticket.id} marked as resolved.'):
        pass  # safe_commit flashes error
    return redirect(url_for('admin.admin_dashboard'))


# ---------------------------------------------------------------------------
# User Suspension / Deletion / Role Changes
# ---------------------------------------------------------------------------

@bp.route('/admin/suspend_user/<int:user_id>', methods=['POST'])
@login_required
@_admin_required
def suspend_user(user_id):
    from app.models.user import User

    user = User.query.get_or_404(user_id)
    if user.is_superadmin:
        flash('Cannot suspend a superadmin account.', 'error')
        return redirect(url_for('admin.admin_dashboard'))
    user.is_suspended = True
    user.end_all_sessions()
    if not safe_commit(f'User {user.username} has been suspended.'):
        pass  # safe_commit flashes error
    return redirect(url_for('admin.admin_dashboard'))


@bp.route('/admin/unsuspend_user/<int:user_id>', methods=['POST'])
@login_required
@_admin_required
def unsuspend_user(user_id):
    from app.models.user import User

    user = User.query.get_or_404(user_id)
    user.is_suspended = False
    if not safe_commit(f'User {user.username} has been reactivated.'):
        pass  # safe_commit flashes error
    return redirect(url_for('admin.admin_dashboard'))


@bp.route('/admin/delete_user/<int:user_id>', methods=['POST', 'DELETE'])
@login_required
@_admin_required
def delete_user(user_id):
    from app import db
    from app.models.user import User
    from werkzeug.security import generate_password_hash
    import uuid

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
        user.account_status = 'deleted'
        # L5 FIX: User model has no `email` column; username stores the email.
        user.username = f'deleted_{user_id}_{uuid.uuid4().hex[:8]}@tutortrack.invalid'
        user.display_name = f'Deleted User #{user_id}'
        # L4 FIX: password_hash is NOT NULL — set a random unusable hash
        # instead of None to avoid IntegrityError.
        user.password_hash = generate_password_hash(secrets.token_hex(32))
        user.google_sub = None
        user.is_approved = False
        user.is_suspended = True
        user.end_all_sessions()

        if not safe_commit():
            return jsonify({"success": False, "message": "Failed to delete user."}), 500
        return jsonify({
            "success": True,
            "message": f"User '{username}' has been deleted and their data anonymised."
        }), 200
    except Exception as e:
        db.session.rollback()
        import logging
        logging.getLogger(__name__).error("Delete user failed: %s", e, exc_info=True)
        return jsonify({
            "success": False,
            "message": "An internal error occurred. Please try again."
        }), 500


@bp.route('/admin/update_role/<int:user_id>', methods=['POST'])
@login_required
@_admin_required
def update_role(user_id):
    from app.models.user import User

    user = User.query.get_or_404(user_id)
    if user.is_superadmin:
        flash('Cannot change the role of a superadmin.', 'error')
        return redirect(url_for('admin.admin_dashboard'))
    new_role = request.form.get('role')
    if new_role not in ['teacher', 'student', 'parent', 'admin']:
        flash('Invalid role selected.', 'error')
        return redirect(url_for('admin.admin_dashboard'))
    if user.role != new_role:
        user.end_all_sessions()
    user.role = new_role
    if new_role in ('student', 'parent'):
        # Institute pages look at these, not at the role.
        from app.models import InstituteTeacher
        user.institute_admin_of = None
        user.primary_institute_id = None
        InstituteTeacher.query.filter_by(user_id=user.id).update({'is_active': False})
    if not safe_commit('User role updated successfully.'):
        pass  # safe_commit flashes error
    return redirect(url_for('admin.admin_dashboard'))


@bp.route('/admin/revoke_superadmin/<int:user_id>', methods=['POST'])
@login_required
@_admin_required
def revoke_superadmin(user_id):
    """Take admin rights away. Removing an address from ADMIN_EMAILS only stops
    new grants; this is what ends existing ones."""
    from app import db
    from app.models.user import AuditLog, User

    user = User.query.get_or_404(user_id)
    if not user.is_superadmin:
        flash('This account has no admin rights.', 'info')
    elif User.query.filter(User.is_superadmin.is_(True), User.id != user.id).count() == 0:
        flash('This is the last admin account, so its rights cannot be removed.', 'error')
    else:
        user.is_superadmin = False
        if user.role == 'admin':
            user.role = 'teacher'
        user.end_all_sessions()
        db.session.add(AuditLog(user_id=current_user.id, action='superadmin_revoked', status='success',
                                details=f'user:{user.id}'))
        safe_commit(f'{user.username} is no longer an admin.')
    return redirect(url_for('admin.admin_dashboard'))
