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
        absent_student_names = []
        for student in students:
            existing = Attendance.query.filter_by(
                session_id=session_id, student_id=student.id
            ).first()
            is_present = student.id in present_ids
            if not is_present:
                absent_student_names.append(student.name)
            if existing:
                existing.is_present = is_present
            else:
                db.session.add(Attendance(
                    session_id=session_id, student_id=student.id, is_present=is_present
                ))

        if not safe_commit('Attendance saved.'):
            return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
        for name in absent_student_names:
            flash(f'Notification sent to {name}', 'info')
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
