"""Institute join-by-code and join request management routes."""

import logging

from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from flask_mail import Message

from app.extensions import db, limiter
from app.models import Institute
from app.models.institute import InstituteJoinRequest
from app.services import InstituteService
from app.decorators import institute_admin_required
from . import bp
from app.helpers import public_url  # noqa: E402

log = logging.getLogger(__name__)


@bp.route('/join-code', methods=['GET', 'POST'])
@limiter.limit('20 per minute; 100 per hour')  # codes must not be guessable
@login_required
def join_by_code():
    """Teacher enters an institute join code to request membership."""
    if current_user.role not in ('teacher', 'admin'):
        flash('Only teachers can join an institute.', 'error')
        return redirect(url_for('teacher.teacher_dashboard'))

    if current_user.primary_institute_id:
        flash('You are already part of an institute.', 'info')
        return redirect(url_for('teacher.teacher_dashboard'))

    if request.method == 'POST':
        code = request.form.get('join_code', '').strip().upper()

        if not code:
            flash('Please enter an institute code.', 'error')
            return redirect(url_for('institute.join_by_code'))

        success, msg = InstituteService.accept_join_code(
            join_code=code,
            user_id=current_user.id,
        )

        if success:
            flash(msg, 'success')
            return redirect(url_for('teacher.teacher_dashboard'))
        else:
            flash(msg, 'error')
            return redirect(url_for('institute.join_by_code'))

    # From a link: fill in the code and name the institute, but let the
    # teacher decide.
    code = request.args.get('code', '').strip().upper()[:20]
    institute = Institute.query.filter_by(join_code=code, is_active=True).first() if code else None
    return render_template('institute/join_code.html', code=code, institute=institute)


@bp.route('/requests', methods=['GET'])
@login_required
@institute_admin_required
def requests_list():
    """Institute admin views all pending join requests."""
    inst_id = current_user.primary_institute_id
    institute = db.session.get(Institute, inst_id)

    pending = InstituteJoinRequest.query.filter_by(
        institute_id=inst_id, status='pending'
    ).order_by(InstituteJoinRequest.created_at.desc()).all()

    recent = InstituteJoinRequest.query.filter(
        InstituteJoinRequest.institute_id == inst_id,
        InstituteJoinRequest.status.in_(['approved', 'rejected'])
    ).order_by(InstituteJoinRequest.reviewed_at.desc()).limit(20).all()

    return render_template(
        'institute/requests.html',
        institute=institute,
        pending=pending,
        recent=recent,
    )


@bp.route('/requests/<int:request_id>/approve', methods=['POST'])
@login_required
@institute_admin_required
def approve_request(request_id):
    """Approve a teacher's join request."""
    inst_id = current_user.primary_institute_id
    req = InstituteJoinRequest.query.filter_by(
        id=request_id, institute_id=inst_id
    ).first()

    if not req:
        flash('Request not found.', 'error')
        return redirect(url_for('institute.requests_list'))

    success, msg = InstituteService.approve_request(request_id, current_user.id)
    if success:
        _notify_teacher_of_decision(req, approved=True)
        flash(msg, 'success')
    else:
        flash(msg, 'error')

    return redirect(url_for('institute.requests_list'))


@bp.route('/requests/<int:request_id>/reject', methods=['POST'])
@login_required
@institute_admin_required
def reject_request(request_id):
    """Reject a teacher's join request."""
    inst_id = current_user.primary_institute_id
    req = InstituteJoinRequest.query.filter_by(
        id=request_id, institute_id=inst_id
    ).first()

    if not req:
        flash('Request not found.', 'error')
        return redirect(url_for('institute.requests_list'))

    success, msg = InstituteService.reject_request(request_id, current_user.id)
    if success:
        _notify_teacher_of_decision(req, approved=False)
        flash(msg, 'success')
    else:
        flash(msg, 'error')

    return redirect(url_for('institute.requests_list'))


@bp.route('/regenerate-code', methods=['POST'])
@login_required
@institute_admin_required
def regenerate_code():
    """Regenerate the institute join code (invalidates old one)."""
    inst_id = current_user.primary_institute_id
    try:
        new_code = InstituteService.regenerate_join_code(inst_id)
        flash(f'New join code generated: {new_code}', 'success')
    except Exception:
        log.exception('Institute change failed')
        flash('Could not make a new code. Please try again.', 'error')
    return redirect(url_for('institute.settings'))


def _notify_admin_of_request(req):
    """Email the institute admin when a teacher requests to join."""
    institute = db.session.get(Institute, req.institute_id)
    if not institute:
        return
    from app.models import User
    admin = db.session.get(User, institute.admin_user_id)
    if not admin:
        return
    teacher = db.session.get(User, req.user_id)
    teacher_name = (teacher.display_name or teacher.username) if teacher else 'A teacher'
    review_url = public_url('institute.requests_list')
    try:
        msg = Message(
            subject=f"{teacher_name} wants to join {institute.name} on The Tutor Track",
            recipients=[admin.username],
        )
        msg.body = (
            f"Hi,\n\n"
            f"{teacher_name} has requested to join {institute.name}.\n\n"
            f"{f'Message: {req.message}' if req.message else ''}\n\n"
            f"Review and approve/reject here:\n{review_url}\n\n"
            f"— The Tutor Track\n\n"
            f"You are receiving this email because you have an account with The Tutor Track, "
            f"a software product operated by Common Man Ventures, Eroor North, Tripunithura, Kochi, Kerala, India."
        )
        from app.helpers import send_email_async
        send_email_async(msg)
    except Exception as e:
        log.warning("Failed to notify admin of join request: %s", e)


def _notify_teacher_of_decision(req, approved: bool):
    """Email the teacher about their join request outcome."""
    institute = db.session.get(Institute, req.institute_id)
    from app.models import User
    teacher = db.session.get(User, req.user_id)
    if not teacher or not institute:
        return
    try:
        if approved:
            msg = Message(
                subject=f"You've been approved to join {institute.name}",
                recipients=[teacher.username],
            )
            msg.body = (
                f"Hi {teacher.display_name or teacher.username},\n\n"
                f"Your request to join {institute.name} has been approved.\n"
                f"Log in to your The Tutor Track dashboard to get started.\n\n"
                f"— The Tutor Track\n\n"
                f"You are receiving this email because you have an account with The Tutor Track, "
                f"a software product operated by Common Man Ventures, Eroor North, Tripunithura, Kochi, Kerala, India."
            )
        else:
            msg = Message(
                subject=f"Update on your request to join {institute.name}",
                recipients=[teacher.username],
            )
            msg.body = (
                f"Hi {teacher.display_name or teacher.username},\n\n"
                f"Your request to join {institute.name} was not approved at this time.\n"
                f"Please contact the institute directly for more information.\n\n"
                f"— The Tutor Track\n\n"
                f"You are receiving this email because you have an account with The Tutor Track, "
                f"a software product operated by Common Man Ventures, Eroor North, Tripunithura, Kochi, Kerala, India."
            )
        from app.helpers import send_email_async
        send_email_async(msg)
    except Exception as e:
        log.warning("Failed to notify teacher of request decision: %s", e)
