"""Institute teachers management routes."""

from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user

from app.extensions import db
from app.models import Institute, InstituteTeacher, InstituteInvitation, User
from app.services import InstituteService
from app.decorators import institute_admin_required
from . import bp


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


@bp.route('/invite', methods=['POST'])
@login_required
@institute_admin_required
def invite():
    inst_id = current_user.primary_institute_id
    email = request.form.get('email', '').strip()
    role = request.form.get('role', 'instructor').strip()

    if not email:
        flash('Email address is required.', 'error')
        return redirect(url_for('institute.teachers'))

    if role not in ('coordinator', 'instructor'):
        role = 'instructor'

    # Check if user is already a member
    user = User.query.filter_by(username=email).first()
    if user:
        existing = InstituteTeacher.query.filter_by(
            institute_id=inst_id, user_id=user.id
        ).first()
        if existing:
            flash(f'{email} is already a member of this institute.', 'error')
            return redirect(url_for('institute.teachers'))

    try:
        InstituteService.invite_teacher(
            institute_id=inst_id,
            email=email,
            role=role,
            inviter_id=current_user.id
        )
        flash(f'Invitation successfully sent to {email}.', 'success')
    except Exception as e:
        flash(f'Error inviting teacher: {str(e)}', 'error')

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
        flash('Teacher successfully removed from the institute.', 'success')
    else:
        flash('Teacher membership not found or could not be removed.', 'error')

    return redirect(url_for('institute.teachers'))


@bp.route('/join/<token>', methods=['GET'])
def join(token):
    # Retrieve invitation context
    inv = InstituteInvitation.query.filter_by(token=token).first()
    if not inv:
        flash('Invitation token is invalid or has expired.', 'error')
        return redirect(url_for('auth.login'))

    # If unauthenticated, redirect to signup/login passing token as query param
    if not current_user.is_authenticated:
        flash('Please create an account or log in to accept the invitation.', 'info')
        return redirect(url_for('auth.signup', token=token, email=inv.email))

    # Accept the invitation
    success, msg = InstituteService.accept_invitation(token, current_user.id)
    if success:
        flash(f'Welcome to the institute! {msg}', 'success')
        return redirect(url_for('teacher.teacher_dashboard'))
    else:
        flash(msg, 'error')
        return redirect(url_for('teacher.teacher_dashboard'))
