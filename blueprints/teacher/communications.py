"""
Teacher communications and moderation routes.

Covers: moderate_student_corner, moderate_post, teacher_inbox, reply_to_interaction.
"""
import datetime

from flask import abort, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user

from app.extensions import limiter
from app import CourseClass, ParentInteraction, StudentPost, StudentProfile
from app.services import DataScopingService
from app.helpers import safe_commit
from . import bp


@bp.route('/moderation')
@login_required
def moderate_student_corner():
    courses = DataScopingService.scope_courses(current_user).all()
    batch_ids = [b.id for c in courses for b in c.batches]
    pending_posts = StudentPost.query.filter(
        StudentPost.batch_id.in_(batch_ids),
        StudentPost.status == "Pending"
    ).all()
    return render_template('moderation.html', pending_posts=pending_posts)


@bp.route('/api/posts/moderate', methods=['POST'])
@login_required
def moderate_post():
    if current_user.role != 'teacher':
        abort(403)
    post_id = request.form.get('post_id')
    action = request.form.get('action')  # 'approve' or 'reject'
    post = StudentPost.query.get_or_404(post_id)

    # Check that this post belongs to a batch the teacher owns
    course = CourseClass.query.get_or_404(post.batch.course_class_id)
    if not DataScopingService.can_manage(current_user, CourseClass, course.id):
        abort(403)

    if action == 'approve':
        post.status = 'Published'
    elif action == 'reject':
        post.status = 'Rejected'

    if not safe_commit(f'Post {post.status.lower()}.'):
        return redirect(url_for('dashboard'))
    return redirect(url_for('dashboard'))


@bp.route('/teacher/inbox')
@login_required
def teacher_inbox():
    if current_user.role != 'teacher':
        abort(403)

    interactions = ParentInteraction.query.filter_by(teacher_id=current_user.id).order_by(
        ParentInteraction.is_resolved.asc(),
        ParentInteraction.created_at.desc()
    ).all()
    # A teacher who left an institute no longer sees its parents' messages.
    interactions = [i for i in interactions
                    if DataScopingService.can_manage(current_user, StudentProfile, i.student_id)]

    return render_template('teacher_inbox.html', interactions=interactions)


@bp.route('/teacher/interaction/<int:interaction_id>/reply', methods=['POST'])
@login_required
@limiter.limit('100 per hour', key_func=lambda: f'user:{current_user.get_id()}')
def reply_to_interaction(interaction_id):
    if current_user.role != 'teacher':
        abort(403)

    interaction = ParentInteraction.query.get_or_404(interaction_id)
    if not DataScopingService.can_manage(current_user, StudentProfile, interaction.student_id):
        abort(403)

    reply = request.form.get('reply', '').strip()
    if not reply:
        flash('Reply message cannot be empty.', 'error')
        return redirect(url_for('teacher.teacher_inbox'))

    interaction.reply = reply
    interaction.is_resolved = True
    interaction.resolved_at = datetime.datetime.now(datetime.UTC)
    if not safe_commit('Response recorded and conversation marked resolved successfully!'):
        return redirect(url_for('teacher.teacher_inbox'))

    # Dispatch reply to parent via WhatsApp if parent phone is present
    try:
        student = interaction.student or StudentProfile.query.get(interaction.student_id)
        if student and student.parent_phone:
            from app.services.whatsapp_service import whatsapp_service
            parent_name = "Parent"
            if interaction.parent and getattr(interaction.parent, 'display_name', None):
                parent_name = interaction.parent.display_name
            teacher_name = getattr(current_user, 'display_name', None) or "Your teacher"
            from services.whatsapp_quota_service import send_counted
            sent = send_counted(
                current_user, whatsapp_service.send_teacher_interaction_reply,
                to_number=student.parent_phone,
                parent_name=parent_name,
                student_name=student.name,
                teacher_name=teacher_name,
                reply_text=reply,
            )
            if not sent:
                flash('The reply was saved but not sent on WhatsApp. Please message the parent yourself.', 'info')
    except Exception as e:
        # Don't let WhatsApp delivery failure block the teacher UI
        import logging
        logging.getLogger(__name__).warning("Failed to dispatch WhatsApp reply to parent: %s", e)

    return redirect(url_for('teacher.teacher_inbox'))
