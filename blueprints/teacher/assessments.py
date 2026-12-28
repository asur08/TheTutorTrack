"""
Assessment and homework routes.

Covers: add_marks, delete_homework.
"""
import datetime

from flask import request, redirect, url_for, flash, abort, current_app
from flask_login import login_required, current_user

from app.extensions import limiter
from app import (
    Batch, Exam, Homework, HomeworkStatus, Score, StudentProfile,
    db, supabase_client,
)
from app.services import DataScopingService
from app.helpers import is_safe_url, parse_marks, safe_commit, safe_int
from app.utils import ist_today
from . import bp


@bp.route('/student/<int:student_id>/add_marks', methods=['POST'])
@login_required
def add_marks(student_id):
    # VULN-05 FIX: explicit teacher role guard.
    if current_user.role != 'teacher':
        abort(403)

    student = StudentProfile.query.get_or_404(student_id)
    batch = student.batch
    if not DataScopingService.can_manage(current_user, Batch, batch.id):
        abort(403)

    class_page = url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id)

    def refuse(message):
        flash(message, 'error')
        return redirect(request.referrer if is_safe_url(request.referrer) else class_page)

    name = request.form.get('topic_name', '').strip()
    typed_marks = request.form.get('marks_obtained', '').strip()
    typed_total = request.form.get('total_marks', '').strip()
    if not name or not typed_marks or not request.form.get('test_date', '').strip():
        return refuse('Please fill in the test name, the marks and the date.')
    if len(name) > 200:
        return refuse('That test name is too long.')
    try:
        test_date = datetime.date.fromisoformat(request.form['test_date'].strip())
    except ValueError:
        return refuse('Please pick a real date.')

    # The same test name in the same batch is the same test, so it has one
    # total. Reusing it with another total would turn 18/20 into 18/100.
    exam = Exam.query.filter(
        Exam.batch_id == batch.id, db.func.lower(Exam.name) == name.lower()
    ).order_by(Exam.date.desc(), Exam.id.desc()).first()
    total = safe_int(typed_total) if typed_total else (exam.total_marks if exam else 100)
    if total is None or not 1 <= total <= 10000:
        return refuse('Total marks must be a whole number, 1 or more.')
    if exam and exam.total_marks != total:
        return refuse(
            f'"{exam.name}" is already saved out of {exam.total_marks}, not {total}. '
            f'Use {exam.total_marks} as the total, or give this test a different name.'
        )
    marks = parse_marks(typed_marks, total)
    if marks is None:
        return refuse(f'Marks must be a number from 0 to {total}. Nothing was saved.')

    institute_id = batch.institute_id or batch.course_class.institute_id
    if not exam:
        exam = Exam(batch_id=batch.id, name=name, date=test_date, total_marks=total,
                    institute_id=institute_id)
        db.session.add(exam)
        db.session.flush()
    score = Score.query.filter_by(exam_id=exam.id, student_id=student.id).first()
    if score:
        score.marks_obtained = marks
    else:
        db.session.add(Score(exam_id=exam.id, student_id=student.id,
                             marks_obtained=marks, institute_id=institute_id))
    safe_commit(f'Marks saved for {student.name}.')
    return redirect(class_page)


@bp.route('/homework/delete/<int:hw_id>', methods=['POST'])
@login_required
def delete_homework(hw_id):
    hw = Homework.query.get_or_404(hw_id)
    batch = Batch.query.get_or_404(hw.batch_id)
    if not DataScopingService.can_manage(current_user, Batch, batch.id):
        abort(403)

    course_id = batch.course_class_id
    title = hw.title
    file_hash = hw.file_hash

    if file_hash:
        other_hw = Homework.query.filter(Homework.file_hash == file_hash, Homework.id != hw.id).first()
        if not other_hw and supabase_client:
            try:
                import re
                match = re.search(r'homework-materials/([^?]+)', hw.resource_url or '')
                if match:
                    supa_path = match.group(1)
                    supabase_client.storage.from_(current_app.config['SUPABASE_HOMEWORK_BUCKET']).remove([supa_path])
            except Exception as e:
                current_app.logger.warning(f"[SUPABASE] Cleanup on delete failed: {e}")

    HomeworkStatus.query.filter_by(homework_id=hw_id).delete()
    db.session.delete(hw)
    if not safe_commit(f'Homework "{title}" deleted.'):
        return redirect(url_for('teacher.view_course', course_id=course_id))
    return redirect(url_for('teacher.view_course', course_id=course_id))


@bp.route('/homework/<int:hw_id>/extend', methods=['POST'])
@login_required
@limiter.limit('30 per hour', key_func=lambda: f'user:{current_user.get_id()}')
def extend_homework(hw_id):
    if current_user.role != 'teacher':
        abort(403)

    hw = Homework.query.get_or_404(hw_id)
    batch = Batch.query.get_or_404(hw.batch_id)
    if not DataScopingService.can_manage(current_user, Batch, batch.id):
        abort(403)

    if request.is_json:
        data = request.get_json() or {}
        new_date_str = data.get('due_date', '').strip()
        notify_whatsapp = data.get('notify_whatsapp', True)
    else:
        new_date_str = request.form.get('due_date', '').strip()
        notify_val = request.form.get('notify_whatsapp')
        # If notify_whatsapp was rendered as a checkbox, absence in POST usually means unchecked;
        # but if omitted in custom call, default to True
        notify_whatsapp = notify_val in ('on', 'true', '1') if notify_val is not None else False

    if not new_date_str:
        if request.is_json:
            return {'error': 'New due date is required.'}, 400
        flash('New due date is required.', 'error')
        return redirect(request.referrer or url_for('teacher_content.homework_and_assignments'))

    try:
        new_due_date = datetime.datetime.strptime(new_date_str, '%Y-%m-%d').date()
    except ValueError:
        if request.is_json:
            return {'error': 'Invalid date format (expected YYYY-MM-DD).'}, 400
        flash('Invalid date format.', 'error')
        return redirect(request.referrer or url_for('teacher_content.homework_and_assignments'))

    if new_due_date < ist_today():
        message = 'The new date is already over. Please pick today or a later day.'
        if request.is_json:
            return {'error': message}, 400
        flash(message, 'error')
        return redirect(request.referrer or url_for('teacher_content.homework_and_assignments'))

    if not hw.original_due_date:
        hw.original_due_date = hw.due_date
    hw.due_date = new_due_date
    hw.is_extended = True

    # Dispatch WhatsApp alerts if enabled
    notified_count = 0
    if notify_whatsapp:
        try:
            from app.services.whatsapp_service import whatsapp_service
            from services.whatsapp_quota_service import send_counted
            subject_name = batch.course_class.subject if batch.course_class else "Course"
            formatted_date = new_due_date.strftime('%d %b %Y')
            for student in batch.students:
                if student.parent_phone:
                    parent_name = student.parent.display_name if (student.parent and student.parent.display_name) else "Parent"
                    success = send_counted(
                        current_user, whatsapp_service.send_homework_extended_alert,
                        to_number=student.parent_phone,
                        parent_name=parent_name,
                        student_name=student.name,
                        homework_title=hw.title,
                        new_due_date=formatted_date,
                        subject=subject_name,
                    )
                    if success:
                        notified_count += 1
        except Exception as e:
            current_app.logger.warning(f"Failed to dispatch WhatsApp extension alerts: {e}")

    msg = f'Due date for "{hw.title}" extended to {new_due_date.strftime("%d %b %Y")}.'
    if notify_whatsapp and notified_count > 0:
        msg += f' {notified_count} parent(s) notified via WhatsApp.'

    if not safe_commit(msg):
        if request.is_json:
            return {'error': 'Failed to save extended due date.'}, 500
        return redirect(request.referrer or url_for('teacher_content.homework_and_assignments'))

    if request.is_json:
        return {
            'success': True,
            'message': msg,
            'homework_id': hw.id,
            'new_due_date': str(new_due_date),
            'is_extended': True,
            'notified_count': notified_count
        }, 200

    return redirect(request.referrer or url_for('teacher_content.homework_and_assignments'))
