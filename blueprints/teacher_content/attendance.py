"""
Attendance routes: create session, take attendance, save attendance with
topic/portion notes.

Routes
------
POST     /batch/<batch_id>/attendance-today start_today_attendance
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
from app.extensions import limiter
from app.helpers import has_real_email, safe_commit, safe_int
from app.services import DataScopingService
from app.utils import ist_today, to_ist, whatsapp_chat_link
from services.enrollment_service import ensure_profiles

from . import bp


def _teacher_batch_or_403(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    if current_user.role not in ('teacher', 'admin') or not DataScopingService.has_resource_access(
        current_user, CourseClass, batch.course_class_id
    ):
        abort(403)
    return batch


def _find_or_create_session(batch, date, label=None, any_label=False):
    """The session for this day, made only if there isn't one yet.

    ``any_label`` takes the day's first session whatever it is called."""
    # Two quick taps must not make two sessions (row lock on Postgres).
    db.session.query(Batch.id).filter_by(id=batch.id).with_for_update().all()
    query = ClassSession.query.filter_by(batch_id=batch.id, date=date)
    if not any_label:
        query = query.filter(db.func.lower(db.func.coalesce(ClassSession.label, '')) == (label or '').lower())
    session = query.order_by(ClassSession.id).first()
    if session is None:
        session = ClassSession(batch_id=batch.id, date=date, label=label)
        db.session.add(session)
    return session if safe_commit() else None


@bp.route('/batch/<int:batch_id>/attendance-today', methods=['POST'])
@login_required
def start_today_attendance(batch_id):
    """One tap from the dashboard to today's list."""
    batch = _teacher_batch_or_403(batch_id)
    session = _find_or_create_session(batch, ist_today(), any_label=True)
    if session is None:
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    return redirect(url_for('teacher_content.take_attendance', session_id=session.id))


@bp.route('/batch/<int:batch_id>/create_session', methods=['POST'])
@login_required
def create_session(batch_id):
    batch = _teacher_batch_or_403(batch_id)
    class_page = url_for('teacher.view_course', course_id=batch.course_class_id)

    date_str = request.form.get('session_date', '').strip()
    label = request.form.get('label', '').strip()[:200] or None
    if not date_str:
        flash('Please pick the date of the class.', 'error')
        return redirect(class_page)
    try:
        session_date = datetime.date.fromisoformat(date_str)
    except ValueError:
        flash('That is not a real date.', 'error')
        return redirect(class_page)
    if abs((session_date - ist_today()).days) > 366:
        flash('Please pick a date within one year of today.', 'error')
        return redirect(class_page)

    session = _find_or_create_session(batch, session_date, label)
    if session is None:
        return redirect(class_page)
    return redirect(url_for('teacher_content.take_attendance', session_id=session.id))


def send_absence_alerts(teacher_id, alerts, date_str, class_name, teacher_name):
    """Send WhatsApp absence alerts, falling back to email. Runs after the
    response (or inline under tests). Takes plain values, not ORM objects."""
    import logging
    from app import User
    from app.helpers import send_smart_email
    from app.services.whatsapp_service import whatsapp_service
    from services.whatsapp_quota_service import get_user_whatsapp_status, send_counted

    log = logging.getLogger(__name__)
    teacher = db.session.get(User, teacher_id)
    result = {"wa_notified": [], "email_notified": [], "quota_exhausted": False}
    if teacher is None:
        return result
    wa_status = get_user_whatsapp_status(teacher)

    for a in alerts:
        wa_sent = False
        if a["parent_phone"]:
            if wa_status["can_send"]:
                try:
                    wa_success = send_counted(
                        teacher, whatsapp_service.send_attendance_absent_alert,
                        to_number=a["parent_phone"],
                        parent_name="Parent",
                        student_name=a["name"],
                        date_str=date_str,
                        class_name=class_name,
                        teacher_or_institute=teacher_name,
                    )
                    if wa_success:
                        result["wa_notified"].append(a["name"])
                        wa_sent = True
                        wa_status = get_user_whatsapp_status(teacher)
                except Exception as wa_err:  # noqa: BLE001
                    log.warning("Failed to dispatch WhatsApp absent alert for %s: %s", a["name"], wa_err)
            else:
                result["quota_exhausted"] = True

        if not wa_sent and a["parent_email"]:
            try:
                if send_smart_email(
                    recipient_email=a["parent_email"],
                    subject=f"Absence Notice: {a['name']} - {class_name}",
                    template_name="absent_alert",
                    student_name=a["name"],
                    class_name=class_name,
                    date_str=date_str,
                    tutor_name=teacher_name,
                ):
                    result["email_notified"].append(a["name"])
            except Exception as mail_err:  # noqa: BLE001
                log.warning("Failed to send absence email fallback for %s: %s", a["name"], mail_err)
    return result

def _students_for_session(cs):
    """Who should be on the list for this day.

    A child who joined after the class took place, and has no mark for it, was
    neither present nor absent. The exception is a batch where everybody was
    added later: that is a teacher typing in old records.
    """
    ensure_profiles(cs.batch.course_class)
    students = (
        StudentProfile.query.filter_by(batch_id=cs.batch_id)
        .order_by(StudentProfile.name)
        .all()
    )
    marked = {a.student_id for a in cs.attendance}
    there = [
        s for s in students
        if s.id in marked or not s.created_at or to_ist(s.created_at).date() <= cs.date
    ]
    return there if there or marked else students


def _absent_contacts(cs, students, present_by_id):
    """[{name, wa_url}] so the teacher can message each absent child's parent
    from their own phone. Only while it is still fresh: today or yesterday."""
    days_ago = (ist_today() - cs.date).days
    if days_ago not in (0, 1):
        return []
    day = "today's" if days_ago == 0 else "yesterday's"
    subject = cs.batch.course_class.subject
    teacher = current_user.display_name or 'your teacher'
    contacts = []
    for s in students:
        if present_by_id.get(s.id) is not False:
            continue
        url = whatsapp_chat_link(
            s.parent_phone,
            f"Namaste, {s.name} was not in {day} {subject} class. "
            f"Is everything all right? - {teacher}",
        )
        if url:
            contacts.append({'name': s.name, 'wa_url': url})
    return contacts


def send_absence_alert_job(teacher_id, date_str, class_name, teacher_name, alerts, strict=False):
    """Saved background job for one parent's absence alert (plan B4).

    With ``strict``, raises when the parent could be reached (WhatsApp with
    quota left, or email) but nothing went out, so the job is retried.
    """
    result = send_absence_alerts(teacher_id, alerts, date_str, class_name, teacher_name)
    if strict:
        from app.services.whatsapp_service import whatsapp_service
        reached = set(result["wa_notified"]) | set(result["email_notified"])
        for a in alerts:
            reachable = a.get("parent_email") or (
                a.get("parent_phone") and whatsapp_service.is_configured()
                and not result["quota_exhausted"]
            )
            if reachable and a["name"] not in reached:
                raise RuntimeError("Absence alert was not delivered")
    return result


@bp.route('/session/<int:session_id>/attendance', methods=['GET', 'POST'])
@limiter.limit("120 per hour", methods=['POST'])
@login_required
def take_attendance(session_id):
    cs = ClassSession.query.get_or_404(session_id)
    batch = _teacher_batch_or_403(cs.batch_id)
    students = _students_for_session(cs)

    if request.method == 'POST':
        present_ids = {safe_int(x) for x in request.form.getlist('present')}
        institute_id = batch.institute_id or batch.course_class.institute_id
        existing_by_student = {a.student_id: a for a in cs.attendance}
        newly_absent = []
        for student in students:
            row = existing_by_student.get(student.id)
            is_present = student.id in present_ids
            if not is_present and (row is None or row.is_present):
                newly_absent.append(student)
            if row is None:
                db.session.add(Attendance(
                    session_id=cs.id, student_id=student.id,
                    is_present=is_present, institute_id=institute_id,
                ))
            else:
                row.is_present = is_present
                row.institute_id = row.institute_id or institute_id

        # Collected before the commit, which expires every loaded row.
        alerts = []
        if cs.date == ist_today():
            from app.models import AuditLog
            # One message for a child and class, even if the mark changes again.
            told = {row.details for row in AuditLog.query.filter_by(action='absence_alert', status=f'class {cs.id}')}
            for s in newly_absent:
                if str(s.id) in told:
                    continue
                emails = [u.username for u in (s.parent, s.student_user) if u]
                alerts.append({
                    'name': s.name,
                    'parent_phone': s.parent_phone,
                    'parent_email': next((e for e in emails if has_real_email(e)), None),
                })
                if s.parent_phone or alerts[-1]['parent_email']:
                    db.session.add(AuditLog(user_id=current_user.id, action='absence_alert',
                                            status=f'class {cs.id}', details=str(s.id)))
            alerts = [a for a in alerts if a['parent_phone'] or a['parent_email']]
        date_str = cs.date.strftime('%d %b %Y')
        class_name = batch.course_class.subject
        teacher_name = current_user.display_name or current_user.username

        if not safe_commit():
            return redirect(url_for('teacher_content.take_attendance', session_id=session_id))

        # Sent after the page returns, so a big class never hits the 45 s
        # limit (audit point 9). Attendance is already saved above.
        message = 'Attendance saved.'
        if alerts:
            on_whatsapp = whatsapp_reach(current_user, [a['parent_phone'] for a in alerts])
            # B4: one saved job per parent, retried alone if it fails.
            from app.services.background import run_each_in_background
            run_each_in_background(
                send_absence_alert_job, alerts, current_user.id, date_str, class_name, teacher_name
            )
            if on_whatsapp:
                message += f' Sending a WhatsApp message to {on_whatsapp} parent{"" if on_whatsapp == 1 else "s"}.'
        flash(message, 'success')
        return redirect(url_for('teacher_content.take_attendance', session_id=session_id, saved=1))

    existing_records = {a.student_id: a.is_present for a in cs.attendance}
    return render_template(
        'take_attendance.html',
        cs=cs,
        batch=batch,
        students=students,
        existing_records=existing_records,
        absent_contacts=_absent_contacts(cs, students, existing_records),
        just_saved=request.args.get('saved') == '1',
    )


def whatsapp_reach(teacher, phones):
    """How many of these numbers The Tutor Track can message right now: 0 when
    WhatsApp isn't set up or the plan has no messages left."""
    from app.services.whatsapp_service import whatsapp_service
    from services.whatsapp_quota_service import get_user_whatsapp_status
    usable = sum(1 for p in phones if whatsapp_chat_link(p, ''))
    if not usable or not (whatsapp_service.is_configured or whatsapp_service.is_meta_configured):
        return 0
    status = get_user_whatsapp_status(teacher)
    if not status['can_send']:
        return 0
    left = status['total_remaining']  # None means no limit
    return usable if left is None else min(usable, left)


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
    batch = _teacher_batch_or_403(cs.batch_id)

    if topic_id:
        topic = db.session.get(Topic, topic_id)
        if topic is None or topic.course_id != batch.course_class_id:
            abort(403)
        cs.topic_id = topic_id
    cs.portion_notes = portion_notes
    cs.is_final_lesson = is_final_lesson

    if is_final_lesson and cs.topic_id:
        topic = db.session.get(Topic, cs.topic_id)
        if topic:
            topic.is_completed = True

    if not safe_commit('Lesson notes saved.'):
        pass  # safe_commit flashes error
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
