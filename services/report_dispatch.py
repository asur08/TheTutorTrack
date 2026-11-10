"""
Monthly report dispatch core (I9).

Extracted from blueprints/teacher_api.py so it can run from both the
teacher-facing route and the n8n internal endpoint. Long term the n8n cron
workflow drives this per teacher, re-calling with the returned `remaining`
list until empty (built-in continuation under the time budget).
"""
import datetime
import logging
import os

from app import (
    Attendance, Batch, QuizAttempt, StudentBadge,
    db, send_report_email, send_smart_email,
)
from app.services import DataScopingService
from services.ai_service import call_gemini, AIUnavailableError
from services.report_pdf import generate_monthly_report_pdf

logger = logging.getLogger(__name__)


def dispatch_monthly_reports_for(teacher, selected_students=None):
    """Generate + email monthly reports for a teacher's students.

    Returns {'dispatched': int, 'remaining': [{'id','name'},...]} and
    {'error': 'no_students'} when the roster is empty. Stops at the
    REPORT_DISPATCH_BUDGET_SECONDS time budget (default 90s).
    """
    courses = DataScopingService.scope_courses(teacher).all()

    students = []
    student_remarks = {}

    # Pull roster students
    for c in courses:
        for s in c.students:
            if s not in students:
                students.append(s)

    # Pull batch student profiles
    for c in courses:
        for b in c.batches:
            for sp in b.students:
                # Avoid duplicates by name
                if not any(x.name == sp.name for x in students):
                    students.append(sp)

    if not students:
        return {'dispatched': 0, 'remaining': [], 'error': 'no_students'}

    # Filter if selected_students is provided
    if selected_students is not None:
        selected_ids = {int(s['id']) for s in selected_students}
        for s in selected_students:
            if s.get('remark'):
                student_remarks[int(s['id'])] = s['remark']
        students = [s for s in students if s.id in selected_ids]

    # C8: each student costs one Gemini call + WeasyPrint PDF + SMTP send.
    # Stop before gunicorn's 120s timeout kills the worker mid-loop and
    # report who is left so the client can re-dispatch the remainder.
    # Long term this belongs in the existing n8n pipeline (n8n_internal).
    import time as _time
    budget_seconds = int(os.environ.get('REPORT_DISPATCH_BUDGET_SECONDS', '90'))
    started_at = _time.monotonic()

    dispatched = 0
    remaining = []
    for idx, student in enumerate(students):
        if _time.monotonic() - started_at > budget_seconds:
            remaining = [
                {"id": s.id, "name": s.name} for s in students[idx:]
            ]
            logger.warning(
                "dispatch_monthly_reports: time budget (%ss) hit after %d/%d students",
                budget_seconds, dispatched, len(students),
            )
            break

        # Look up the batch this student belongs to
        batch = db.session.get(Batch, student.batch_id)
        if not batch:
            logger.warning("Student %s has no batch, skipping", student.id)
            continue

        # Gather quiz attempts
        attempts = QuizAttempt.query.filter(
            QuizAttempt.student_id == student.id
        ).all()
        quiz_scores = [
            round(a.score / a.total_marks * 100)
            for a in attempts if a.total_marks and a.total_marks > 0
        ]
        avg_quiz = round(sum(quiz_scores) / len(quiz_scores)) if quiz_scores else 0

        # Attendance rate (for AI prompt)
        att_total = Attendance.query.filter(
            Attendance.student_id == student.id
        ).count()
        att_present = Attendance.query.filter(
            Attendance.student_id == student.id,
            Attendance.is_present.is_(True),
        ).count()
        attendance_rate = round(att_present / att_total * 100) if att_total else 100

        # Badges earned
        earned_badges = StudentBadge.query.filter(
            StudentBadge.student_profile_id == student.id
        ).all()

        # AI narrative
        teacher_remark = student_remarks.get(student.id)
        remark_str = f" Teacher's remark: {teacher_remark}." if teacher_remark else ""
        prompt = (
            f"Write a brief 2-3 sentence AI narrative performance report for "
            f"{student.name}. Attendance rate: {attendance_rate}%. "
            f"Average quiz score: {avg_quiz}%.{remark_str} "
            f"Suggest exactly one focus area."
        )

        ai_narrative = (
            f"Showing great progress. Focus on consistent practice "
            f"in recent quiz topics.{remark_str}"
        )
        try:
            ai_narrative = call_gemini(teacher, prompt, default_model='gemini-1.5-flash')
        except AIUnavailableError:
            pass
        except Exception as e:
            logger.warning("Gemini error in dispatch: %s", e)

        # Generate PDF
        try:
            pdf_bytes = generate_monthly_report_pdf(
                student_profile=student,
                batch=batch,
                quiz_attempts=attempts,
                earned_badges=earned_badges,
                teacher=teacher,
                attendance_model=Attendance,
                db=db,
                ai_narrative=ai_narrative,
                teacher_comment=teacher_remark,
            )
        except Exception as e:
            logger.error(
                "PDF generation failed for student %s: %s", student.id, e
            )
            pdf_bytes = None

        # Send email with PDF attachment
        recipient = (
            student.parent.username
            if student.parent
            else student.name + "@thetutortrack.com"
        )
        if recipient and "@" in recipient:
            subject = f"Monthly Report for {student.name} — TutorTrack AI"
            if pdf_bytes:
                safe_name = student.name.replace(" ", "_")
                month_tag = datetime.date.today().strftime("%b_%Y")
                body_html = (
                    f"<p>Hi,</p>"
                    f"<p>Please find attached the monthly progress report "
                    f"for <strong>{student.name}</strong>.</p>"
                    f"<p>— TutorTrack AI</p>"
                )
                send_report_email(
                    recipient,
                    subject,
                    body_html,
                    pdf_bytes,
                    f"TutorTrack_Report_{safe_name}_{month_tag}.pdf",
                )
            else:
                # Fallback: plain text email if PDF generation fails
                send_smart_email(
                    recipient, subject, 'homework_assigned',
                    title=f"Monthly Academic Report for {student.name}",
                    description=ai_narrative,
                )
            dispatched += 1


    return {'dispatched': dispatched, 'remaining': remaining}
