"""
Attendance routes: create session, take attendance, save attendance with
topic/portion notes.

Routes
------
POST     /batch/<batch_id>/create_session   create_session
GET/POST /session/<session_id>/attendance   take_attendance
POST     /save_attendance                   save_attendance
"""
import datetime

from flask import (
    abort, flash, jsonify, redirect, render_template, request, url_for,
)
from flask_login import current_user, login_required

from app import (
    Attendance, Batch, ClassSession, CourseClass, StudentProfile, Topic, db,
)
from app.helpers import safe_commit, safe_int
from app.services import DataScopingService

from . import bp


@bp.route('/batch/<int:batch_id>/create_session', methods=['POST'])
@login_required
def create_session(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.has_resource_access(current_user, CourseClass, batch.course_class_id):
        abort(403)

    date_str = request.form.get('session_date', '').strip()
    label = request.form.get('label', '').strip() or None
    if not date_str:
        flash('Session date is required.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    try:
        session_date = datetime.date.fromisoformat(date_str)
    except ValueError:
        flash('Invalid date format.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    cs = ClassSession(batch_id=batch_id, date=session_date, label=label)
    db.session.add(cs)
    if not safe_commit():
        flash('Failed to create session.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    return redirect(url_for('teacher_content.take_attendance', session_id=cs.id))


@bp.route('/session/<int:session_id>/attendance', methods=['GET', 'POST'])
@login_required
def take_attendance(session_id):
    cs = ClassSession.query.get_or_404(session_id)
    batch = cs.batch
    if not DataScopingService.has_resource_access(current_user, CourseClass, batch.course_class_id):
        abort(403)

    students = (
        StudentProfile.query.filter_by(batch_id=batch.id)
        .order_by(StudentProfile.name)
        .all()
    )

    if request.method == 'POST':
        present_ids = set(
            v for v in (safe_int(x) for x in request.form.getlist('present')) if v is not None
        )
        absent_students = []
        for student in students:
            existing = Attendance.query.filter_by(
                session_id=session_id, student_id=student.id
            ).first()
            is_present = student.id in present_ids
            if not is_present:
                absent_students.append(student)
            if existing:
                existing.is_present = is_present
            else:
                db.session.add(Attendance(
                    session_id=session_id, student_id=student.id, is_present=is_present
                ))

        if not safe_commit('Attendance saved.'):
            return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

        # Dispatch WhatsApp absent alerts or fallback to email
        if absent_students:
            from app.services.whatsapp_service import whatsapp_service
            from services.whatsapp_quota_service import get_user_whatsapp_status, record_whatsapp_dispatch
            from app.helpers import send_smart_email

            date_str = cs.date.strftime("%d %b %Y") if cs.date else datetime.date.today().strftime("%d %b %Y")
            class_name = batch.course_class.subject if (batch and batch.course_class) else "Class"
            teacher_name = getattr(current_user, 'display_name', None) or current_user.username or "TutorTrack"

            wa_status = get_user_whatsapp_status(current_user)
            wa_notified = []
            email_notified = []
            quota_exhausted_during_run = False

            for s in absent_students:
                wa_sent = False
                if s.parent_phone:
                    if wa_status["can_send"]:
                        try:
                            wa_success = whatsapp_service.send_attendance_absent_alert(
                                to_number=s.parent_phone,
                                parent_name="Parent",
                                student_name=s.name,
                                date_str=date_str,
                                class_name=class_name,
                                teacher_or_institute=teacher_name,
                            )
                            if wa_success and record_whatsapp_dispatch(current_user):
                                wa_notified.append(s.name)
                                wa_sent = True
                                # Refresh quota status after recording dispatch
                                wa_status = get_user_whatsapp_status(current_user)
                        except Exception as wa_err:
                            import logging
                            logging.getLogger(__name__).warning("Failed to dispatch WhatsApp absent alert for %s: %s", s.name, wa_err)
                    else:
                        quota_exhausted_during_run = True

                # Fallback to email if WhatsApp not sent
                if not wa_sent:
                    parent_email = None
                    if getattr(s, 'parent', None) and getattr(s.parent, 'username', None):
                        parent_email = s.parent.username
                    elif getattr(s, 'student_user', None) and getattr(s.student_user, 'username', None):
                        parent_email = s.student_user.username

                    if parent_email:
                        try:
                            email_sent = send_smart_email(
                                recipient_email=parent_email,
                                subject=f"Absence Notice: {s.name} - {class_name}",
                                template_name="absent_alert",
                                student_name=s.name,
                                class_name=class_name,
                                date_str=date_str,
                                tutor_name=teacher_name,
                            )
                            if email_sent:
                                email_notified.append(s.name)
                        except Exception as mail_err:
                            import logging
                            logging.getLogger(__name__).warning("Failed to send absence email fallback for %s: %s", s.name, mail_err)

            if wa_notified:
                flash(f'WhatsApp absence alerts dispatched for: {", ".join(wa_notified)}', 'info')
            if email_notified:
                flash(f'Email absence alerts dispatched for: {", ".join(email_notified)}', 'info')
            if quota_exhausted_during_run and not wa_notified:
                flash('WhatsApp monthly quota reached. Alerts were delivered via email fallback. Upgrade or top-up in Billing to resume WhatsApp.', 'warning')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    existing_records = {a.student_id: a.is_present for a in cs.attendance}
    return render_template(
        'take_attendance.html',
        cs=cs,
        batch=batch,
        students=students,
        existing_records=existing_records,
    )


@bp.route('/save_attendance', methods=['POST'])
@login_required
def save_attendance():
    """Save attendance with topic and portion notes."""
    session_id = request.form.get('session_id', type=int)
    topic_id = request.form.get('topic_id', type=int)
    portion_notes = request.form.get('portion_notes', '')
    is_final_lesson = request.form.get('is_final_lesson') == 'true'

    if not session_id:
        return jsonify({'error': 'Session ID required'}), 400

    cs = ClassSession.query.get_or_404(session_id)
    batch = cs.batch

    if not DataScopingService.has_resource_access(current_user, CourseClass, batch.course_class_id):
        abort(403)

    if topic_id:
        cs.topic_id = topic_id
    cs.portion_notes = portion_notes
    cs.is_final_lesson = is_final_lesson

    if is_final_lesson and cs.topic_id:
        topic = db.session.get(Topic, cs.topic_id)
        if topic:
            topic.is_completed = True

    if not safe_commit('Attendance and lesson details saved.'):
        pass  # safe_commit flashes error
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
