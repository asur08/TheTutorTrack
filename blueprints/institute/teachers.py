"""Institute teachers management routes."""

import logging

from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from flask_mail import Message

from app.extensions import db, limiter
from app.models import Institute, InstituteTeacher, InstituteInvitation, User
from app.services import InstituteService
from app.decorators import institute_admin_required
from app.security import (
    ALLOWED_INSTITUTE_INVITE_ROLES,
    INSTITUTE_INVITE_ALLOWED_FIELDS,
    enforce_allowlist,
)
from . import bp
from app.helpers import public_url  # noqa: E402

log = logging.getLogger(__name__)


@bp.route('/teachers', methods=['GET'])
@login_required
@institute_admin_required
def teachers():
    inst_id = current_user.primary_institute_id
    institute = db.session.get(Institute, inst_id)

    # Fetch active teachers
    members = InstituteTeacher.query.filter_by(institute_id=inst_id).all()
    # Fetch pending invitations
    invitations = InstituteInvitation.query.filter_by(institute_id=inst_id).all()

    return render_template(
        'institute/teachers.html',
        institute=institute,
        members=members,
        invitations=invitations
    )


def _invited_address():
    return f"invite:{current_user.get_id()}:{request.form.get('email', '').strip().lower()[:150]}"


@bp.route('/invite', methods=['POST'])
@limiter.limit("20 per hour")
@limiter.limit("3 per day", key_func=_invited_address)
@login_required
@institute_admin_required
@enforce_allowlist(INSTITUTE_INVITE_ALLOWED_FIELDS, allowed_roles=ALLOWED_INSTITUTE_INVITE_ROLES)
def invite():
    inst_id = current_user.primary_institute_id
    email = request.form.get('email', '').strip().lower()
    role = request.form.get('role', 'instructor').strip()

    if not email:
        flash('Email address is required.', 'error')
        return redirect(url_for('institute.teachers'))

    if role not in ('coordinator', 'instructor'):
        role = 'instructor'

    # Check if user is already a member
    user = User.query.filter(db.func.lower(User.username) == email).first()
    if user:
        existing = InstituteTeacher.query.filter_by(
            institute_id=inst_id, user_id=user.id
        ).first()
        if existing:
            flash(f'{email} is already a member of this institute.', 'error')
            return redirect(url_for('institute.teachers'))

    try:
        inv = InstituteService.invite_teacher(
            institute_id=inst_id,
            email=email,
            role=role,
            inviter_id=current_user.id
        )
        institute = db.session.get(Institute, inst_id)
        _send_invitation_email(inv, institute)
        flash(f'Invitation sent to {email}.', 'success')
    except Exception as e:
        db.session.rollback()
        log.error("Inviting %s failed: %s", email, e, exc_info=True)
        flash('We could not send this invitation. Please try again.', 'error')

    return redirect(url_for('institute.teachers'))


@bp.route('/remove/<int:user_id>', methods=['POST'])
@login_required
@institute_admin_required
def remove(user_id):
    inst_id = current_user.primary_institute_id
    institute = db.session.get(Institute, inst_id)

    # Do not allow removing the admin user
    if user_id == institute.admin_user_id:
        flash('Cannot remove the primary institute administrator.', 'error')
        return redirect(url_for('institute.teachers'))

    success = InstituteService.remove_teacher(inst_id, user_id)
    if success:
        flash('Teacher removed. Their classes are now yours. The parents of those classes have new family '
              'links, so please send each of them the new link.', 'success')
    else:
        flash('Teacher membership not found or could not be removed.', 'error')

    return redirect(url_for('institute.teachers'))


@bp.route('/join/<token>', methods=['GET', 'POST'])
def join(token):
    """Show an invitation. Only pressing the button on the page accepts it."""
    inv = InstituteInvitation.query.filter_by(token=token).first()
    if not inv:
        flash('Invitation token is invalid or has expired.', 'error')
        return redirect(url_for('auth.login'))

    # If unauthenticated, redirect to signup/login passing token as query param
    if not current_user.is_authenticated:
        flash('Please create an account or log in to accept the invitation.', 'info')
        return redirect(url_for('auth.signup', invite_token=token, email=inv.email))

    if request.method == 'GET':
        if (current_user.username or '').lower() != (inv.email or '').lower():
            flash('This invitation was sent to another email address. Please sign in with that one.', 'error')
            return redirect(url_for('teacher.teacher_dashboard'))
        institute = db.session.get(Institute, inv.institute_id)
        return render_template('institute/join_confirm.html', institute=institute, token=token)

    success, msg = InstituteService.accept_invitation(token, current_user.id)
    if success:
        flash(f'Welcome to the institute! {msg}', 'success')
        return redirect(url_for('teacher.teacher_dashboard'))
    else:
        flash(msg, 'error')
        return redirect(url_for('teacher.teacher_dashboard'))


@bp.route('/revoke/<int:invitation_id>', methods=['POST'])
@login_required
@institute_admin_required
def revoke(invitation_id):
    """Cancel a pending invitation."""
    inst_id = current_user.primary_institute_id
    inv = InstituteInvitation.query.filter_by(
        id=invitation_id, institute_id=inst_id
    ).first()
    if not inv:
        flash('Invitation not found.', 'error')
        return redirect(url_for('institute.teachers'))

    email = inv.email
    db.session.delete(inv)
    db.session.commit()
    flash(f'Invitation to {email} revoked.', 'success')
    return redirect(url_for('institute.teachers'))


@bp.route('/resend/<int:invitation_id>', methods=['POST'])
@limiter.limit("20 per hour")
@limiter.limit("3 per day", key_func=lambda: f"invite:{request.view_args['invitation_id']}")
@login_required
@institute_admin_required
def resend(invitation_id):
    """Resend an invitation email."""
    inst_id = current_user.primary_institute_id
    inv = InstituteInvitation.query.filter_by(
        id=invitation_id, institute_id=inst_id
    ).first()
    if not inv:
        flash('Invitation not found.', 'error')
        return redirect(url_for('institute.teachers'))

    institute = db.session.get(Institute, inst_id)
    _send_invitation_email(inv, institute)
    flash(f'Invitation resent to {inv.email}.', 'success')
    return redirect(url_for('institute.teachers'))


def _send_invitation_email(invitation, institute):
    """Send the invitation email with the join link. Logs failure but does not raise."""
    join_url = public_url('institute.join', token=invitation.token)
    try:
        msg = Message(
            subject=f"You're invited to join {institute.name} on The Tutor Track",
            recipients=[invitation.email],
        )
        msg.body = (
            f"Hi,\n\n"
            f"You've been invited to join {institute.name} as a {invitation.role} "
            f"on The Tutor Track.\n\n"
            f"Click the link below to accept:\n"
            f"{join_url}\n\n"
            f"This invitation expires in 7 days.\n\n"
            f"If you don't have an account yet, you'll be prompted to create one.\n\n"
            f"— The Tutor Track\n\n"
            f"You are receiving this email because you have an account with The Tutor Track, "
            f"a software product operated by Common Man Ventures, Eroor North, Tripunithura, Kochi, Kerala, India."
        )
        from app.helpers import send_email_async
        send_email_async(msg)
    except Exception as e:
        log.warning("Failed to send invitation email to %s: %s", invitation.email, e)
