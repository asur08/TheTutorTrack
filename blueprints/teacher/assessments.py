"""
Assessment and homework routes.

Covers: add_marks, delete_homework.
"""
import datetime

from flask import request, redirect, url_for, flash, abort, current_app
from flask_login import login_required, current_user

from app import (
    Batch, CourseClass, Homework, HomeworkStatus, Student, StudentProfile,
    TestRecord, db, supabase_client,
)
from app.services import DataScopingService
from app.helpers import safe_commit, safe_int
from . import bp


@bp.route('/student/<int:student_id>/add_marks', methods=['POST'])
@login_required
def add_marks(student_id):
    # VULN-05 FIX: explicit teacher role guard.
    if current_user.role != 'teacher':
        return "Unauthorized", 403

    topic_name = request.form.get('topic_name', '').strip()
    marks_obtained = safe_int(request.form.get('marks_obtained'))
    total_marks = safe_int(request.form.get('total_marks', 100), default=100)
    test_date_str = request.form.get('test_date', '').strip()

    if not topic_name or marks_obtained is None or not test_date_str:
        flash('Topic name, marks, and test date are required.', 'error')
        return redirect(request.referrer or url_for('dashboard'))

    try:
        test_date = datetime.datetime.strptime(test_date_str, "%Y-%m-%d").date()
    except ValueError:
        flash('Invalid date format.', 'error')
        return redirect(request.referrer or url_for('dashboard'))

    student = db.session.get(Student, student_id)
    if student:
        if not DataScopingService.has_resource_access(current_user, CourseClass, student.course_id):
            return "Unauthorized", 403
        record = TestRecord(student_id=student.id, topic_name=topic_name, marks_obtained=marks_obtained,
                            total_marks=total_marks, test_date=test_date)
        db.session.add(record)
        if not safe_commit():
            return redirect(request.referrer or url_for('dashboard'))
        return redirect(url_for('teacher.view_course', course_id=student.course_id))
    else:
        from app.models.assessment import Exam, Score
        student_profile = StudentProfile.query.get_or_404(student_id)
        batch = db.session.get(Batch, student_profile.batch_id)
        if not batch:
            flash('Batch not found.', 'error')
            return redirect(url_for('dashboard'))
        if not DataScopingService.has_resource_access(current_user, Batch, batch.id):
            return "Unauthorized", 403

        exam = Exam.query.filter_by(batch_id=batch.id, name=topic_name).first()
        if not exam:
            exam = Exam(batch_id=batch.id, name=topic_name, date=test_date, total_marks=total_marks, institute_id=current_user.primary_institute_id)
            db.session.add(exam)
            db.session.flush()

        score = Score.query.filter_by(exam_id=exam.id, student_id=student_profile.id).first()
        if not score:
            score = Score(exam_id=exam.id, student_id=student_profile.id, marks_obtained=marks_obtained, institute_id=current_user.primary_institute_id)
            db.session.add(score)
        else:
            score.marks_obtained = marks_obtained

        if not safe_commit():
            return redirect(request.referrer or url_for('dashboard'))
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))


@bp.route('/homework/delete/<int:hw_id>', methods=['POST'])
@login_required
def delete_homework(hw_id):
    hw = Homework.query.get_or_404(hw_id)
    batch = Batch.query.get_or_404(hw.batch_id)
    if not DataScopingService.has_resource_access(current_user, Batch, batch.id):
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
