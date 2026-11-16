"""
Exam routes: create exam, grade exam, AI draft batch analysis, radar analytics.

Routes
------
POST     /batch/<batch_id>/create_exam              create_exam
GET/POST /batch/<batch_id>/grade/<exam_id>          grade_exam
POST     /batch/<batch_id>/grade/<exam_id>/draft    draft_batch_analysis
GET      /api/analytics/radar/<class_id>            class_radar_data
"""
import datetime

from flask import (
    abort, current_app, flash, jsonify, redirect,
    render_template, request, url_for,
)
from flask_login import current_user, login_required

from app import (
    Batch, CourseClass, Exam, Score, check_teacher_onboarding, db,
)
from app.decorators import require_ai_credits as _require_ai_credits
from app.helpers import safe_commit
from app.services import DataScopingService

from . import bp


@bp.route('/batch/<int:batch_id>/create_exam', methods=['POST'])
@login_required
def create_exam(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if not DataScopingService.has_resource_access(current_user, CourseClass, course.id):
        abort(403)

    name = request.form.get('name', '').strip()
    date_str = request.form.get('date', '').strip()
    total_marks_str = request.form.get('total_marks', '').strip()
    if not name or not date_str or not total_marks_str:
        flash('All exam fields are required.', 'danger')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    try:
        exam_date = datetime.datetime.strptime(date_str, '%Y-%m-%d').date()
        total_marks = int(total_marks_str)
    except ValueError:
        flash('Invalid date or marks value.', 'danger')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    exam = Exam(batch_id=batch_id, name=name, date=exam_date, total_marks=total_marks)
    db.session.add(exam)
    if not safe_commit(f'Exam "{name}" created. Now enter scores.'):
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    return redirect(url_for('teacher_content.grade_exam', batch_id=batch_id, exam_id=exam.id))


@bp.route('/batch/<int:batch_id>/grade/<int:exam_id>', methods=['GET', 'POST'])
@login_required
def grade_exam(batch_id, exam_id):
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if not DataScopingService.has_resource_access(current_user, CourseClass, course.id):
        abort(403)

    exam = Exam.query.get_or_404(exam_id)

    if request.method == 'POST':
        scored_students = []
        for student in batch.students:
            raw = request.form.get(f'marks_{student.id}', '').strip()
            if raw == '':
                continue
            try:
                marks = float(raw)
            except ValueError:
                continue
            scored_students.append((student, marks))
            existing = Score.query.filter_by(exam_id=exam_id, student_id=student.id).first()
            if existing:
                existing.marks_obtained = marks
            else:
                db.session.add(Score(
                    exam_id=exam_id, student_id=student.id, marks_obtained=marks
                ))

        if not safe_commit():
            flash('Failed to save scores.', 'error')
            return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

        # Dispatch WhatsApp exam results to parents
        if scored_students:
            from app.services.whatsapp_service import whatsapp_service
            for student, marks in scored_students:
                if student.parent_phone:
                    try:
                        pct = round(marks / exam.total_marks * 100, 1) if exam.total_marks else 0
                        whatsapp_service.send_exam_result_published(
                            to_number=student.parent_phone,
                            parent_name="Parent",
                            student_name=student.name,
                            exam_title=exam.name,
                            marks_obtained=str(marks),
                            total_marks=str(exam.total_marks),
                            percentage=str(pct),
                            remark_or_link=f"Score: {marks}/{exam.total_marks} ({pct}%)",
                        )
                    except Exception as wa_err:
                        current_app.logger.warning("Failed to dispatch WhatsApp score alert for %s: %s", student.name, wa_err)

        try:
            from utils.badge_logic import check_exam_badges
            scores = Score.query.filter_by(exam_id=exam_id).all()
            for s in scores:
                check_exam_badges(s)
        except Exception as e:
            current_app.logger.error(f"Exam badge check failed: {e}")

        check_teacher_onboarding(current_user)
        flash('Scores saved and WhatsApp updates sent.', 'success')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    score_rows = Score.query.filter_by(exam_id=exam_id).all()
    existing_scores = {s.student_id: s.marks_obtained for s in score_rows}
    drafted_scores = {s.student_id: s.drafted_message for s in score_rows if s.drafted_message}
    has_scores = bool(score_rows)
    return render_template(
        'grade_exam.html',
        batch=batch,
        exam=exam,
        existing_scores=existing_scores,
        drafted_scores=drafted_scores,
        has_scores=has_scores,
    )


@bp.route('/batch/<int:batch_id>/grade/<int:exam_id>/draft', methods=['POST'])
@login_required
@_require_ai_credits
def draft_batch_analysis(batch_id, exam_id):
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if not DataScopingService.has_resource_access(current_user, CourseClass, course.id):
        abort(403)

    exam = Exam.query.get_or_404(exam_id)
    from services.ai_service import call_gemini

    for student in batch.students:
        score_row = Score.query.filter_by(exam_id=exam_id, student_id=student.id).first()
        if not score_row:
            continue
        student_name = (student.name or "Student")[:50]
        exam_name = (exam.name or "Assessment")[:100]
        prompt = (
            f"You are an empathetic tuition assistant. A student named {student_name} scored "
            f"{score_row.marks_obtained}/{exam.total_marks} in a test called {exam_name}. "
            f"If the score is below 60%, draft a supportive message for the parent suggesting a "
            f"10-minute feedback call. If the score is high, draft a congratulatory note. "
            f"Keep it under 50 words. Format: Plain Text."
        )
        try:
            # credits=0: @_require_ai_credits on this route already deducts.
            msg = call_gemini(current_user, prompt, temperature=0.7)
        except Exception as e:
            current_app.logger.warning(
                "draft_batch_analysis: AI draft failed for student %s: %s", student.id, e
            )
            continue
        if msg:
            score_row.drafted_message = msg

    if not safe_commit('AI messages drafted. Review and send below.'):
        pass  # safe_commit flashes error
    return redirect(url_for('teacher_content.grade_exam', batch_id=batch_id, exam_id=exam_id))


@bp.route('/api/analytics/radar/<int:class_id>')
@login_required
def class_radar_data(class_id):
    course = CourseClass.query.get_or_404(class_id)
    if current_user.role != 'teacher' or str(course.user_id) != str(current_user.id):
        return jsonify({"error": "Unauthorized"}), 403

    labels = []
    scores = []
    for batch in course.batches:
        exams = Exam.query.filter_by(batch_id=batch.id).order_by(Exam.date).all()
        for exam in exams:
            scored = [s for s in exam.scores if s.marks_obtained is not None]
            if not scored:
                continue
            avg_pct = round(
                sum(s.marks_obtained / exam.total_marks * 100 for s in scored) / len(scored), 1
            )
            labels.append(exam.name)
            scores.append(avg_pct)

    return jsonify({"labels": labels, "scores": scores})
