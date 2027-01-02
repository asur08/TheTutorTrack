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
from app.helpers import parse_marks, safe_commit, safe_int
from app.services import DataScopingService

from services.enrollment_service import ensure_profiles

from . import bp
from .attendance import whatsapp_reach


def _batch_or_403(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    # Colleagues may look at marks; only the class's teacher changes them.
    allowed = DataScopingService.has_resource_access if request.method == 'GET' else DataScopingService.can_manage
    if current_user.role not in ('teacher', 'admin') or not allowed(
        current_user, CourseClass, batch.course_class_id
    ):
        abort(403)
    return batch


def _exam_or_404(batch, exam_id):
    """The exam, only if it belongs to this batch. Without that check any
    teacher could open or change another teacher's marks by exam id."""
    exam = Exam.query.get_or_404(exam_id)
    if exam.batch_id != batch.id:
        abort(404)
    return exam


@bp.route('/batch/<int:batch_id>/create_exam', methods=['POST'])
@login_required
def create_exam(batch_id):
    batch = _batch_or_403(batch_id)

    name = request.form.get('name', '').strip()
    date_str = request.form.get('date', '').strip()
    total_marks_str = request.form.get('total_marks', '').strip()
    class_page = url_for('teacher.view_course', course_id=batch.course_class_id)
    if not name or not date_str or not total_marks_str:
        flash('Please fill in the test name, the date and the total marks.', 'error')
        return redirect(class_page)
    try:
        exam_date = datetime.date.fromisoformat(date_str)
    except ValueError:
        flash('Please pick a real date.', 'error')
        return redirect(class_page)
    total_marks = safe_int(total_marks_str)
    if total_marks is None or not 1 <= total_marks <= 10000:
        flash('Total marks must be a whole number, 1 or more.', 'error')
        return redirect(class_page)

    exam = Exam(
        batch_id=batch_id, name=name[:200], date=exam_date, total_marks=total_marks,
        institute_id=batch.institute_id or batch.course_class.institute_id,
    )
    db.session.add(exam)
    if not safe_commit(f'"{name}" is ready. Now type in the marks.'):
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    return redirect(url_for('teacher_content.grade_exam', batch_id=batch_id, exam_id=exam.id))


def _send_exam_results(teacher_id, exam_name, total_marks, messages, strict=False):
    """Send one WhatsApp result message per parent. Runs in the background.

    ``strict`` (saved jobs, one message each): raise on failure so the job
    is retried; skip quietly while WhatsApp is not set up on the server or
    the teacher's plan has no messages left."""
    from app import User
    from app.services.whatsapp_service import whatsapp_service
    from services.whatsapp_quota_service import get_user_whatsapp_status, record_whatsapp_dispatch
    if strict and not whatsapp_service.is_configured():
        return
    teacher = db.session.get(User, teacher_id)
    for m in messages:
        if not get_user_whatsapp_status(teacher)["can_send"]:
            break
        try:
            sent = whatsapp_service.send_exam_result_published(
                to_number=m["to_number"],
                parent_name="Parent",
                student_name=m["student_name"],
                exam_title=exam_name,
                marks_obtained=str(m["marks"]),
                total_marks=str(total_marks),
                percentage=str(m["pct"]),
                remark_or_link=f"Score: {m['marks']}/{total_marks} ({m['pct']}%)",
            )
            if sent:
                record_whatsapp_dispatch(teacher)
            elif strict:
                raise RuntimeError("WhatsApp did not accept the result message")
        except Exception as wa_err:  # noqa: BLE001
            if strict:
                raise
            current_app.logger.warning(
                "Failed to dispatch WhatsApp score alert for %s: %s", m["student_name"], wa_err
            )


@bp.route('/batch/<int:batch_id>/grade/<int:exam_id>', methods=['GET', 'POST'])
@login_required
def grade_exam(batch_id, exam_id):
    batch = _batch_or_403(batch_id)

    exam = _exam_or_404(batch, exam_id)
    ensure_profiles(batch.course_class)

    if request.method == 'POST':
        institute_id = batch.institute_id or batch.course_class.institute_id
        existing_by_student = {
            sc.student_id: sc for sc in Score.query.filter_by(exam_id=exam.id).all()
        }
        result_messages, wrong, saved, removed = [], [], 0, 0
        for student in batch.students:
            raw = request.form.get(f'marks_{student.id}')
            if raw is None:  # not on the form, e.g. added since it was opened
                continue
            existing = existing_by_student.get(student.id)
            if raw.strip() == '':
                if existing:
                    db.session.delete(existing)
                    removed += 1
                continue
            marks = parse_marks(raw, exam.total_marks)
            if marks is None:
                wrong.append(student.name)
                continue
            saved += 1
            if existing:
                existing.marks_obtained = marks
            else:
                db.session.add(Score(
                    exam_id=exam.id, student_id=student.id, marks_obtained=marks,
                    institute_id=institute_id,
                ))
            if student.parent_phone:
                result_messages.append({
                    "to_number": student.parent_phone,
                    "student_name": student.name,
                    "marks": f"{marks:g}",
                    "pct": f"{marks / exam.total_marks * 100:.1f}".removesuffix('.0'),
                })

        class_page = url_for('teacher.view_course', course_id=batch.course_class_id)
        exam_name, exam_total = exam.name, exam.total_marks
        if not safe_commit():
            return redirect(class_page)

        parts = [f'Marks saved for {saved} student{"" if saved == 1 else "s"}.'] if saved else []
        if removed:
            parts.append(f'Marks removed for {removed} student{"" if removed == 1 else "s"}.')
        if request.form.get('notify_parents') == '1' and saved:
            # Sent after the page returns, so a big class doesn't make the
            # teacher wait or hit the 45 s limit (audit point 9).
            reach = whatsapp_reach(current_user, [m["to_number"] for m in result_messages])
            # B4: one saved job per parent, retried alone if it fails.
            from app.services.background import run_each_in_background
            if result_messages:
                run_each_in_background(
                    _send_exam_results, result_messages, current_user.id, exam_name, exam_total
                )
            if reach:
                parts.append(f'Sending the marks to {reach} parent{"" if reach == 1 else "s"} on WhatsApp.')
            elif not result_messages:
                parts.append('No parent phone numbers are saved, so no messages were sent.')
            else:
                parts.append('No WhatsApp messages were sent: WhatsApp is not set up or your plan has none left.')

        try:
            from utils.badge_logic import check_exam_badges
            scores = Score.query.filter_by(exam_id=exam_id).all()
            for s in scores:
                check_exam_badges(s)
        except Exception as e:
            current_app.logger.error(f"Exam badge check failed: {e}")

        check_teacher_onboarding(current_user)
        if parts:
            flash(' '.join(parts), 'success')
        elif not wrong:
            flash('No marks were typed in, so nothing was saved.', 'info')
        if wrong:
            flash(
                f'Not saved: {", ".join(wrong)}. Marks must be a number from 0 to {exam_total}.',
                'error',
            )
            return redirect(url_for('teacher_content.grade_exam', batch_id=batch_id, exam_id=exam_id))
        return redirect(class_page)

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
        undrafted_count=sum(1 for sid in existing_scores if sid not in drafted_scores),
    )


# B5: stay well under gunicorn's 45-second limit (gunicorn_config.py).
DRAFT_TIME_BUDGET_SECONDS = 30


@bp.route('/batch/<int:batch_id>/grade/<int:exam_id>/draft', methods=['POST'])
@login_required
def draft_batch_analysis(batch_id, exam_id):
    """Draft a parent message for every student with a mark.

    Uses 1 AI credit per message drafted (Anand's choice, Dec 24 2026). The
    old @require_ai_credits wrapper never charged here, because this page
    answers with a redirect and the wrapper only charged on 2xx answers.
    """
    batch = _batch_or_403(batch_id)
    exam = _exam_or_404(batch, exam_id)
    import time

    from app.plan_limits import AI_CREDIT_COSTS
    from services.ai_service import InsufficientCreditsError, call_gemini

    cost = AI_CREDIT_COSTS['batch_analysis_draft']
    if current_user.ai_credits is not None and current_user.ai_credits < cost:
        flash("You have used all your AI credits. Buy more or upgrade to continue.", "error")
        return redirect(url_for('pages.upgrade_prompt'))

    # B5: the server stops a page after 45 seconds, and one AI message can
    # take several. Work for at most DRAFT_TIME_BUDGET seconds, save each
    # draft as it arrives, skip students who already have one, and tell the
    # teacher to press again for the rest.
    deadline = time.monotonic() + DRAFT_TIME_BUDGET_SECONDS
    exam_name = (exam.name or "Assessment")[:100]
    scores = {s.student_id: s for s in Score.query.filter_by(exam_id=exam_id).all()}
    if request.form.get('redo') == '1':
        # "Regenerate": start again for everyone.
        for row in scores.values():
            row.drafted_message = None
        db.session.commit()
    waiting = [st for st in batch.students
               if st.id in scores and not scores[st.id].drafted_message]
    drafted = 0
    out_of_credits = False
    for student in waiting:
        if time.monotonic() >= deadline:
            break
        score_row = scores[student.id]
        student_name = (student.name or "Student")[:50]
        prompt = (
            f"You are an empathetic tuition assistant. A student named {student_name} scored "
            f"{score_row.marks_obtained}/{exam.total_marks} in a test called {exam_name}. "
            f"If the score is below 60%, draft a supportive message for the parent suggesting a "
            f"10-minute feedback call. If the score is high, draft a congratulatory note. "
            f"Keep it under 50 words. Format: Plain Text."
        )
        try:
            # The credit is taken only when a draft comes back.
            msg = call_gemini(current_user, prompt, credits=cost,
                              temperature=0.7, deadline=deadline)
        except InsufficientCreditsError:
            out_of_credits = True
            break
        except Exception as e:
            current_app.logger.warning(
                "draft_batch_analysis: AI draft failed for student %s: %s", student.id, e
            )
            continue
        if msg:
            score_row.drafted_message = msg
            db.session.commit()
            drafted += 1

    left = len(waiting) - drafted
    if out_of_credits:
        flash(f'{drafted} of {len(waiting)} notes written, then your AI credits ran out. '
              f'Buy more on the Billing page to write the other {left}.', 'warning')
    elif not waiting:
        flash('Every child with marks already has a note.', 'info')
    elif not drafted:
        flash('The AI could not write any notes just now. Please try again later.', 'error')
    elif left:
        flash(f'{drafted} of {len(waiting)} notes written. '
              f'Press "Write the rest" for the other {left}.', 'warning')
    else:
        flash(f'{drafted} note{"" if drafted == 1 else "s"} written. Read them below before you send.', 'success')
    return redirect(url_for('teacher_content.grade_exam', batch_id=batch_id, exam_id=exam_id))


@bp.route('/api/analytics/radar/<int:class_id>')
@login_required
def class_radar_data(class_id):
    course = CourseClass.query.get_or_404(class_id)
    if current_user.role != 'teacher' or not DataScopingService.has_resource_access(
        current_user, CourseClass, course.id
    ):
        return jsonify({"error": "Unauthorized"}), 403

    labels = []
    scores = []
    for batch in course.batches:
        exams = Exam.query.filter_by(batch_id=batch.id).order_by(Exam.date).all()
        for exam in exams:
            scored = [s for s in exam.scores if s.marks_obtained is not None]
            if not scored or not exam.total_marks:
                continue
            avg_pct = round(
                sum(s.marks_obtained / exam.total_marks * 100 for s in scored) / len(scored), 1
            )
            labels.append(exam.name)
            scores.append(avg_pct)

    return jsonify({"labels": labels, "scores": scores})
