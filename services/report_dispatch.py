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

from markupsafe import escape

from app import (
    Attendance, Batch, CourseClass, QuizAttempt, StudentBadge,
    db, send_report_email, send_smart_email,
)
from app.services import DataScopingService
from app.helpers import has_real_email
from app.utils import ist_today
from services.enrollment_service import ensure_profiles
from services.ai_service import call_gemini, AIUnavailableError, InsufficientCreditsError
from services.report_pdf import generate_monthly_report_pdf

logger = logging.getLogger(__name__)


# Requests are killed by gunicorn after 45 s (gunicorn_config.py). A report
# run inside a request must stop well before that, and one Gemini call can
# take a while, so the default budget is 30 s (audit point 4).
DEFAULT_REQUEST_BUDGET_SECONDS = 30
# Runs started from the teacher's button go to the background, where there is
# no request limit; this only stops a runaway loop.
BACKGROUND_BUDGET_SECONDS = 30 * 60


def claim_report_run(teacher_id) -> bool:
    """Reserve this teacher's one report run. False if one is still going.

    A single "only if free" update, so two presses can never both win. A run
    that died is forgotten once its time budget is well past."""
    from app import User
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    given_up = now - datetime.timedelta(seconds=BACKGROUND_BUDGET_SECONDS + 600)
    won = User.query.filter(
        User.id == teacher_id,
        db.or_(User.reports_running_since.is_(None), User.reports_running_since < given_up),
    ).update({"reports_running_since": now}, synchronize_session=False)
    db.session.commit()
    return won == 1


def release_report_run(teacher_id) -> None:
    from app import User
    User.query.filter_by(id=teacher_id).update({"reports_running_since": None}, synchronize_session=False)
    db.session.commit()


def dispatch_monthly_reports_for(teacher, selected_students=None, budget_seconds=None):
    """Generate + email monthly reports for a teacher's students.

    Returns {'dispatched': int, 'remaining': [{'id','name'},...]} and
    {'error': 'no_students'} when the roster is empty. Stops at
    ``budget_seconds`` (default: REPORT_DISPATCH_BUDGET_SECONDS env, else
    30 s) and lists who is left so the caller can continue.
    """
    courses = [c for c in DataScopingService.scope_courses(teacher).all()
               if DataScopingService.can_manage(teacher, CourseClass, c.id)]

    ensure_profiles(courses)
    students = [sp for c in courses for b in c.batches for sp in b.students]
    student_remarks = {}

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
    # Stop before gunicorn's 45 s timeout kills the worker mid-loop and
    # report who is left so the caller can re-dispatch the remainder.
    import time as _time
    if budget_seconds is None:
        budget_seconds = int(os.environ.get(
            'REPORT_DISPATCH_BUDGET_SECONDS', str(DEFAULT_REQUEST_BUDGET_SECONDS)))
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
        # Say "none yet" instead of a made-up 0% or 100%.
        avg_quiz = f"{round(sum(quiz_scores) / len(quiz_scores))}%" if quiz_scores else "no quizzes yet"

        # Attendance rate (for AI prompt)
        att_total = Attendance.query.filter(
            Attendance.student_id == student.id
        ).count()
        att_present = Attendance.query.filter(
            Attendance.student_id == student.id,
            Attendance.is_present.is_(True),
        ).count()
        attendance_rate = f"{round(att_present / att_total * 100)}%" if att_total else "not recorded"

        # Quest Map: this child's own stars, in one plain line
        quest_summary = None
        try:
            from services.quest_service import quest_summary_line, student_chapters
            quest_summary = quest_summary_line(student_chapters(student))
        except Exception as e:
            logger.warning("Quest summary failed for %s: %s", student.id, e)

        # Badges earned
        earned_badges = StudentBadge.query.filter(
            StudentBadge.student_profile_id == student.id
        ).all()

        # AI narrative
        teacher_remark = student_remarks.get(student.id)
        remark_str = f" Teacher's remark: {teacher_remark}." if teacher_remark else ""
        prompt = (
            f"Write a brief 2-3 sentence AI narrative performance report for "
            f"{student.name}. Attendance rate: {attendance_rate}. "
            f"Average quiz score: {avg_quiz}.{remark_str} "
            f"Quest Map: {quest_summary or 'not set up'}. "
            f"Suggest exactly one focus area."
        )

        ai_narrative = (
            f"Showing great progress. Focus on consistent practice "
            f"in recent quiz topics.{remark_str}"
        )
        try:
            ai_narrative = call_gemini(teacher, prompt, credits=1)
        except (AIUnavailableError, InsufficientCreditsError):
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
                quest_summary=quest_summary,
            )
        except Exception as e:
            logger.error(
                "PDF generation failed for student %s: %s", student.id, e
            )
            pdf_bytes = None

        # Prepare report metadata
        safe_name = student.name.replace(" ", "_")
        month_tag = ist_today().strftime("%b_%Y")
        pdf_filename = f"TutorTrack_Report_{safe_name}_{month_tag}.pdf"
        report_url = None

        # Upload report PDF to storage for WhatsApp media delivery
        if pdf_bytes:
            try:
                from app.services.file_service import upload_file, compute_file_hash
                file_hash = compute_file_hash(pdf_bytes)
                storage_path = f"monthly_reports/{ist_today().year}/{student.id}_{file_hash[:8]}_{pdf_filename}"
                report_url = upload_file(pdf_bytes, storage_path, content_type="application/pdf")
            except Exception as upload_err:
                logger.warning("Failed to upload report PDF to storage: %s", upload_err)

            if not report_url:
                try:
                    upload_dir = os.path.join(os.getcwd(), 'public', 'uploads', 'reports')
                    os.makedirs(upload_dir, exist_ok=True)
                    local_path = os.path.join(upload_dir, pdf_filename)
                    with open(local_path, "wb") as f:
                        f.write(pdf_bytes)
                    base_domain = os.environ.get('APP_BASE_URL', 'https://thetutortrack.com').rstrip('/')
                    report_url = f"{base_domain}/uploads/reports/{pdf_filename}"
                except Exception as local_err:
                    logger.warning("Failed to save local fallback PDF: %s", local_err)

        # 1. Deliver via WhatsApp Document Message if parent phone is present and quota available
        whatsapp_sent = False
        parent_phone = student.parent_phone or (student.parent.phone_number if getattr(student, 'parent', None) else None)
        if parent_phone and report_url:
            from services.whatsapp_quota_service import get_user_whatsapp_status, record_whatsapp_dispatch
            wa_status = get_user_whatsapp_status(teacher)
            if wa_status["can_send"]:
                from blueprints.whatsapp_api import send_whatsapp_document_message
                inst_name = (
                    getattr(teacher, 'institute_name', None)
                    or (teacher.primary_institute.name if getattr(teacher, 'primary_institute', None) else None)
                    or "The Tutor Track"
                )
                caption = (
                    f"Academic Progress Report for {student.name} ({ist_today().strftime('%B %Y')})\n"
                    f"From: {inst_name}\n\n"
                    f"{ai_narrative}"
                )
                try:
                    whatsapp_sent = send_whatsapp_document_message(
                        to_number=parent_phone,
                        document_url=report_url,
                        filename=pdf_filename,
                        caption=caption
                    )
                    if whatsapp_sent and record_whatsapp_dispatch(teacher):
                        logger.info("Dispatched WhatsApp report to parent of %s (%s)", student.name, parent_phone)
                except Exception as wa_err:
                    logger.error("Failed to send WhatsApp document to %s: %s", parent_phone, wa_err)
            else:
                logger.info(
                    "WhatsApp monthly report skipped for %s: teacher %s quota exceeded. Falling back to email.",
                    student.name, teacher.id
                )

        # 2. Deliver via Email with PDF attachment
        email_sent = False
        # Only a real address a parent signed up with. (This used to email the
        # report to "<child's name>@thetutortrack.com" when there was none.)
        recipient = student.parent.username if student.parent else None
        if has_real_email(recipient):
            subject = f"Monthly Report for {student.name} — The Tutor Track"
            if pdf_bytes:
                body_html = (
                    f"<p>Hi,</p>"
                    f"<p>Please find attached the monthly progress report "
                    f"for <strong>{escape(student.name)}</strong>.</p>"
                    f"<p>— The Tutor Track</p>"
                )
                send_report_email(
                    recipient,
                    subject,
                    body_html,
                    pdf_bytes,
                    pdf_filename,
                )
                email_sent = True
            else:
                send_smart_email(
                    recipient, subject, 'homework_assigned',
                    title=f"Monthly Academic Report for {student.name}",
                    description=ai_narrative,
                )
                email_sent = True

        if whatsapp_sent or email_sent:
            dispatched += 1


    return {'dispatched': dispatched, 'remaining': remaining}


def dispatch_monthly_reports_in_background(teacher_id, selected_students=None):
    """Background entry point for the teacher's "send monthly reports"
    button. Takes an id because it runs outside the request."""
    from app import User

    teacher = db.session.get(User, teacher_id)
    if teacher is None:
        return None
    more_to_send = False
    try:
        result = dispatch_monthly_reports_for(
            teacher, selected_students, budget_seconds=BACKGROUND_BUDGET_SECONDS
        )
        remaining = result.get("remaining") or []
        more_to_send = bool(remaining and result.get("dispatched"))
    finally:
        db.session.rollback()
        release_report_run(teacher_id)
        if more_to_send:
            claim_report_run(teacher_id)  # a fresh lock for the next part
    logger.info(
        "Background monthly reports for teacher %s: %s dispatched, %s left",
        teacher_id, result.get("dispatched"), len(remaining),
    )
    if more_to_send:
        # B4: the ones the time budget left over used to be dropped. Queue
        # them as a new saved job (only when this round made progress, so a
        # broken send can't loop forever).
        from app.services.background import run_in_background
        run_in_background(
            dispatch_monthly_reports_in_background, teacher_id,
            [{"id": int(st["id"]), "remark": _remark_for(selected_students, st["id"])}
             for st in remaining],
        )
    return result


def _remark_for(selected_students, student_id):
    for st in selected_students or []:
        try:
            if int(st.get("id")) == int(student_id):
                return st.get("remark")
        except (TypeError, ValueError, AttributeError):
            continue
    return None
