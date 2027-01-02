"""
Internal polling endpoints for n8n scheduled workflows.

These routes are NOT meant for browser use.  They are called by n8n cron
workflows via HTTP Request nodes and protected by a shared secret header:

    X-N8N-Internal-Token: <N8N_INTERNAL_SECRET env var>

All routes return JSON.  Failed auth returns 401.  No session required.

Endpoints
---------
GET  /api/n8n/overdue-fees           Workflow 04 — overdue fee reminders
GET  /api/n8n/low-credit-teachers    Workflow 05 — AI credit warnings
GET  /api/n8n/revenue-summary        Workflow 06 — weekly revenue report
GET  /api/n8n/daily-stats            Workflow 07 — admin daily digest
GET  /api/n8n/overdue-homework       Workflow 08 — homework overdue alerts
GET  /api/n8n/upcoming-exams         Workflow 09 — exam day-before reminders
GET  /api/n8n/inactive-students      Workflow 14 — students absent 7+ days
"""

import hmac
import os
import logging
from datetime import date, timedelta, datetime
from functools import wraps

from flask import Blueprint, jsonify, request

from app.extensions import db
from app.models.finance import FeeLedger
from app.utils import ist_today
from app.models.user import User
from app.models.student import StudentProfile
from app.models.course import CourseClass, Batch
from app.models.assessment import Homework, HomeworkStatus, Exam
from app.models.attendance import Attendance, ClassSession

logger = logging.getLogger(__name__)

n8n_internal_bp = Blueprint("n8n_internal", __name__, url_prefix="/api/n8n")


# ---------------------------------------------------------------------------
# Auth guard
# ---------------------------------------------------------------------------

def _require_internal_token(f):
    """Decorator: reject requests without a valid X-N8N-Internal-Token header."""
    @wraps(f)
    def decorated(*args, **kwargs):
        secret = os.environ.get("N8N_INTERNAL_SECRET", "")
        if not secret:
            # If env var not set, block all calls to prevent accidental exposure.
            logger.error("N8N_INTERNAL_SECRET not configured — blocking internal n8n endpoint")
            return jsonify({"error": "internal endpoints not configured"}), 503
        token = request.headers.get("X-N8N-Internal-Token", "")
        if not token or not hmac.compare_digest(token, secret):  # SEC-L5
            logger.warning(
                "Unauthorized n8n internal request from %s — bad or missing token",
                request.remote_addr,
            )
            return jsonify({"error": "unauthorized"}), 401
        return f(*args, **kwargs)
    return decorated


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _teacher_email(course_class: CourseClass) -> str:
    """Return the teacher's email for a CourseClass."""
    teacher = db.session.get(User, course_class.user_id)
    return teacher.username if teacher and teacher.is_active_account else ""


# For queries that join CourseClass: nobody gets mail from, or about the
# classes of, a teacher who is suspended or deleted.
_TEACHER = User.id == CourseClass.user_id
_TEACHER_ACTIVE = db.and_(
    User.is_suspended.isnot(True),
    db.or_(User.account_status.is_(None), User.account_status.notin_(("deleted", "suspended"))),
)


def _teacher_name(course_class: CourseClass) -> str:
    user = db.session.get(User, course_class.user_id)
    return user.display_name if (user and hasattr(user, "display_name")) else (
        user.username if user else "Teacher"
    )


def _parent_email(sp: StudentProfile) -> str:
    """Return the parent's email (username) for a StudentProfile, or empty string."""
    if sp.parent_id:
        parent = db.session.get(User, sp.parent_id)
        if parent:
            return parent.username
    return ""


# ---------------------------------------------------------------------------
# Workflow 04 — Overdue Fee Reminders
# ---------------------------------------------------------------------------

@n8n_internal_bp.get("/overdue-fees")
@_require_internal_token
def overdue_fees():
    """
    Returns unpaid fees that are due a reminder today. n8n emails the parent
    for each row.

    Each fee is reminded at most three times: 3, 7 and 14 days after its due
    date, then never again (audit point 6). Returning a row counts as
    reminding it, so the same fee is not returned again until its next step.

    Query params
    ------------
    days_overdue : int  (default 1)  — only return fees overdue by >= N days
    limit        : int  (default 100) — cap result set
    """
    from services.fee_reminder_schedule import (
        MAX_REMINDERS, REMINDER_DAYS, effective_due_date, is_due_for_reminder, record_reminder,
    )

    days_overdue_min = max(1, request.args.get("days_overdue", 1, type=int))
    limit = min(200, request.args.get("limit", 100, type=int))
    today = ist_today()
    earliest_due = today - timedelta(days=max(days_overdue_min, REMINDER_DAYS[0]))

    due_expr = db.func.coalesce(FeeLedger.due_date, db.func.date(FeeLedger.created_at))
    rows = (
        db.session.query(FeeLedger, CourseClass)
        .join(CourseClass, CourseClass.id == FeeLedger.class_id)
        .join(User, _TEACHER)
        .filter(
            _TEACHER_ACTIVE,
            FeeLedger.status == "unpaid",
            db.func.coalesce(FeeLedger.reminder_count, 0) < MAX_REMINDERS,
            due_expr <= earliest_due,
        )
        .order_by(FeeLedger.id)
        .limit(limit * 3)  # some rows are filtered out below
        .all()
    )

    now = datetime.utcnow()
    results = []
    for ledger, cc in rows:
        if len(results) >= limit:
            break
        if not is_due_for_reminder(ledger, today):
            continue
        sp = ledger.child
        student_user = ledger.student_user
        student_name = sp.name if sp else (student_user.display_name or student_user.username if student_user else "Unknown")
        parent_email = _parent_email(sp) if sp else (student_user.username if student_user else "")
        parent_phone = (sp.parent_phone or "") if sp else ""
        due = effective_due_date(ledger)
        days = (today - due).days if due else 0
        record_reminder(ledger, now)
        results.append(
            {
                "ledger_id": ledger.id,
                "student_name": student_name,
                "parent_email": parent_email,
                "parent_phone": parent_phone,
                "teacher_email": _teacher_email(cc),
                "teacher_name": _teacher_name(cc),
                # amount_due is stored in rupees (it was divided by 100 here,
                # so reminder emails showed ₹10 for a ₹1,000 fee).
                "amount_inr": ledger.amount_due or 0,
                "created_at": str(ledger.created_at),
                "due_date": due.strftime("%d %b %Y") if due else "",
                "days_overdue": days,
                "reminder_number": ledger.reminder_count,
                "is_final_reminder": ledger.reminder_count >= MAX_REMINDERS,
                "class_name": f"Grade {cc.grade_level} — {cc.subject}",
                "month_year": ledger.month_year or "",
            }
        )

    if results:
        db.session.commit()

    logger.info("n8n /overdue-fees returned %d rows", len(results))
    return jsonify({"fees": results, "count": len(results)})


# ---------------------------------------------------------------------------
# Workflow 05 — Low AI Credits Warning
# ---------------------------------------------------------------------------

@n8n_internal_bp.get("/low-credit-teachers")
@_require_internal_token
def low_credit_teachers():
    """
    Returns teachers whose ai_credits are below the warning threshold.
    n8n sends each an email nudge to top up or upgrade their plan.

    Query params
    ------------
    threshold : int  (default 3)
    """
    threshold = request.args.get("threshold", 3, type=int)

    teachers = (
        User.query.filter(
            User.role == "teacher",
            User.ai_credits <= threshold,
            User.is_suspended.is_(False),
        )
        .all()
    )

    results = [
        {
            "teacher_email": t.username,
            "teacher_name": getattr(t, "display_name", t.username) or t.username,
            "ai_credits": t.ai_credits,
            "plan_type": t.plan_type,
        }
        for t in teachers
    ]

    logger.info("n8n /low-credit-teachers: %d teachers below threshold %d", len(results), threshold)
    return jsonify({"teachers": results, "count": len(results), "threshold": threshold})


# ---------------------------------------------------------------------------
# Workflow 06 — Weekly Revenue Report
# ---------------------------------------------------------------------------

@n8n_internal_bp.get("/revenue-summary")
@_require_internal_token
def revenue_summary():
    """
    Returns confirmed fee totals for the past N days, per teacher.
    n8n sends each teacher a weekly revenue email every Monday.

    Query params
    ------------
    days : int  (default 7)
    """
    days = request.args.get("days", 7, type=int)
    since = date.today() - timedelta(days=days)

    # The day the money was confirmed; old rows without one count from creation.
    confirmed_on = db.func.date(db.func.coalesce(FeeLedger.paid_at, FeeLedger.created_at))
    rows = (
        db.session.query(FeeLedger, CourseClass)
        .join(CourseClass, CourseClass.id == FeeLedger.class_id)
        .join(User, _TEACHER)
        .filter(
            _TEACHER_ACTIVE,
            FeeLedger.status == "confirmed",
            confirmed_on >= since,
        )
        .all()
    )

    # Aggregate by teacher
    teachers: dict = {}
    for ledger, cc in rows:
        tid = cc.user_id
        if tid not in teachers:
            teachers[tid] = {
                "teacher_email": _teacher_email(cc),
                "teacher_name": _teacher_name(cc),
                "total_inr": 0,
                "confirmed_count": 0,
                "period_days": days,
                "since": str(since),
            }
        teachers[tid]["total_inr"] += ledger.amount_due or 0
        teachers[tid]["confirmed_count"] += 1

    results = list(teachers.values())
    logger.info("n8n /revenue-summary: %d teachers, last %d days", len(results), days)
    return jsonify({"teachers": results, "count": len(results)})


# ---------------------------------------------------------------------------
# Workflow 07 — Admin Daily Digest
# ---------------------------------------------------------------------------

@n8n_internal_bp.get("/daily-stats")
@_require_internal_token
def daily_stats():
    """
    Returns a snapshot for the admin daily digest:
    new enrollments today, confirmed revenue today, total pending fees,
    and teachers with very low credits.

    No query params needed.
    """
    today = date.today()

    confirmed_on = db.func.date(db.func.coalesce(FeeLedger.paid_at, FeeLedger.created_at))
    confirmed_today = (
        db.session.query(db.func.sum(FeeLedger.amount_due))
        .filter(
            FeeLedger.status == "confirmed",
            confirmed_on == today,
        )
        .scalar()
        or 0
    )

    pending_fees_total = (
        db.session.query(db.func.sum(FeeLedger.amount_due))
        .filter(FeeLedger.status == "unpaid")
        .scalar()
        or 0
    )

    overdue_count = (
        FeeLedger.query.filter(
            FeeLedger.status == "unpaid",
            FeeLedger.created_at.isnot(None),
            db.func.date(FeeLedger.created_at) < today,
        ).count()
    )

    total_teachers = User.query.filter_by(role="teacher", is_suspended=False).count()
    total_students = StudentProfile.query.count()

    critical_credit_teachers = User.query.filter(
        User.role == "teacher",
        User.ai_credits == 0,
    ).count()

    payload = {
        "date": str(today),
        "revenue_confirmed_today_inr": confirmed_today,
        "pending_fees_total_inr": pending_fees_total,
        "overdue_fee_count": overdue_count,
        "total_active_teachers": total_teachers,
        "total_students": total_students,
        "teachers_with_zero_credits": critical_credit_teachers,
    }

    logger.info("n8n /daily-stats served for %s", today)
    return jsonify(payload)


# ---------------------------------------------------------------------------
# Workflow 08 — Homework Overdue Alert
# ---------------------------------------------------------------------------

@n8n_internal_bp.get("/overdue-homework")
@_require_internal_token
def overdue_homework():
    """
    Returns homework that:
    - has a due_date in the past
    - is NOT completed by the student

    n8n sends a WhatsApp or email reminder to the parent.

    Query params
    ------------
    due_tomorrow : bool  (default false) — if true, return due TOMORROW instead
                                           (for day-before reminders, Workflow 12)
    limit        : int   (default 100)
    """
    due_tomorrow = request.args.get("due_tomorrow", "false").lower() == "true"
    limit = min(200, request.args.get("limit", 100, type=int))

    if due_tomorrow:
        target_date = ist_today() + timedelta(days=1)
        filter_cond = (Homework.due_date == target_date)
    else:
        filter_cond = (Homework.due_date < ist_today())

    rows = (
        db.session.query(Homework, HomeworkStatus, StudentProfile, Batch, CourseClass)
        .join(HomeworkStatus, HomeworkStatus.homework_id == Homework.id)
        .join(StudentProfile, StudentProfile.id == HomeworkStatus.student_id)
        .join(Batch, Batch.id == StudentProfile.batch_id)
        .join(CourseClass, CourseClass.id == Batch.course_class_id)
        .join(User, _TEACHER)
        .filter(
            _TEACHER_ACTIVE,
            filter_cond,
            HomeworkStatus.is_completed.is_(False),
        )
        .limit(limit)
        .all()
    )

    results = []
    for hw, hs, sp, batch, cc in rows:
        results.append(
            {
                "homework_id": hw.id,
                "homework_title": hw.title,
                "due_date": str(hw.due_date),
                "days_overdue": (ist_today() - hw.due_date).days if not due_tomorrow else 0,
                "student_name": sp.name,
                "parent_email": _parent_email(sp),
                "parent_phone": sp.parent_phone or "",
                "teacher_email": _teacher_email(cc),
                "class_name": f"Grade {cc.grade_level} — {cc.subject}",
                "is_due_tomorrow": due_tomorrow,
            }
        )

    label = "due tomorrow" if due_tomorrow else "overdue"
    logger.info("n8n /overdue-homework (%s): %d rows", label, len(results))
    return jsonify({"homeworks": results, "count": len(results)})


# ---------------------------------------------------------------------------
# Workflow 09 — Upcoming Exam Reminders
# ---------------------------------------------------------------------------

@n8n_internal_bp.get("/upcoming-exams")
@_require_internal_token
def upcoming_exams():
    """
    Returns exams scheduled in the next N hours.
    n8n sends parent a reminder the day before.

    Query params
    ------------
    hours_ahead : int  (default 24)
    limit       : int  (default 100)
    """
    hours_ahead = request.args.get("hours_ahead", 24, type=int)
    limit = min(200, request.args.get("limit", 100, type=int))

    now = datetime.utcnow()
    window_end = now + timedelta(hours=hours_ahead)

    rows = (
        db.session.query(Exam, Batch, CourseClass)
        .join(Batch, Batch.id == Exam.batch_id)
        .join(CourseClass, CourseClass.id == Batch.course_class_id)
        .join(User, _TEACHER)
        .filter(
            _TEACHER_ACTIVE,
            Exam.date.isnot(None),
            Exam.date >= now.date(),
            Exam.date <= window_end.date(),
        )
        .limit(limit)
        .all()
    )

    results = []
    for exam, batch, cc in rows:
        # Get all enrolled students for this batch
        students = StudentProfile.query.filter_by(batch_id=batch.id).all()
        for sp in students:
            results.append(
                {
                    "exam_id": exam.id,
                    "exam_title": exam.name or f"Exam — {cc.subject}",
                    "exam_date": str(exam.date),
                    "student_name": sp.name,
                    "parent_email": _parent_email(sp),
                    "parent_phone": sp.parent_phone or "",
                    "teacher_email": _teacher_email(cc),
                    "class_name": f"Grade {cc.grade_level} — {cc.subject}",
                    "batch_name": batch.name,
                }
            )

    logger.info("n8n /upcoming-exams: %d student-exam pairs in next %dh", len(results), hours_ahead)
    return jsonify({"exams": results, "count": len(results)})


# ---------------------------------------------------------------------------
# Workflow 14 — Inactive Students Alert
# ---------------------------------------------------------------------------

@n8n_internal_bp.get("/inactive-students")
@_require_internal_token
def inactive_students():
    """
    Returns students with no attendance records (present or absent) in the
    past N days — i.e., teacher hasn't logged a session for them.

    n8n sends teacher an alert: "These students haven't had class in 7+ days."

    Query params
    ------------
    days         : int  (default 7)
    limit        : int  (default 100)
    """
    days = request.args.get("days", 7, type=int)
    limit = min(200, request.args.get("limit", 100, type=int))
    cutoff = date.today() - timedelta(days=days)

    # Students who have NO attendance record in sessions after cutoff
    active_student_ids = (
        db.session.query(Attendance.student_id)
        .join(ClassSession, ClassSession.id == Attendance.session_id)
        .filter(ClassSession.date >= cutoff)
        .subquery()
    )

    inactive = (
        db.session.query(StudentProfile, Batch, CourseClass)
        .join(Batch, Batch.id == StudentProfile.batch_id)
        .join(CourseClass, CourseClass.id == Batch.course_class_id)
        .join(User, _TEACHER)
        .filter(
            _TEACHER_ACTIVE,
            StudentProfile.id.notin_(active_student_ids),
            Batch.is_dormant.is_(False),
        )
        .limit(limit)
        .all()
    )

    results = []
    for sp, batch, cc in inactive:
        results.append(
            {
                "student_name": sp.name,
                "parent_email": _parent_email(sp),
                "parent_phone": sp.parent_phone or "",
                "teacher_email": _teacher_email(cc),
                "teacher_name": _teacher_name(cc),
                "class_name": f"Grade {cc.grade_level} — {cc.subject}",
                "batch_name": batch.name,
                "inactive_days": days,
            }
        )

    logger.info("n8n /inactive-students: %d inactive for %d+ days", len(results), days)
    return jsonify({"students": results, "count": len(results), "inactive_days": days})


# ---------------------------------------------------------------------------
# Workflow 15 — monthly report dispatch (I9)
# ---------------------------------------------------------------------------

@n8n_internal_bp.route("/dispatch-monthly-reports", methods=["POST"])
@_require_internal_token
def dispatch_monthly_reports_internal():
    """Run monthly report dispatch for one teacher, off the request path.

    Body: {"teacher_id": int, "students": [{"id":..,"remark":..}, ...]?}

    Returns dispatched count plus a `remaining` list when the time budget
    (REPORT_DISPATCH_BUDGET_SECONDS) is hit — the n8n workflow re-calls with
    {"students": remaining} until the list comes back empty.
    """
    from services.report_dispatch import dispatch_monthly_reports_for

    data = request.get_json(silent=True) or {}
    teacher_id = data.get("teacher_id")
    if not teacher_id:
        return jsonify({"success": False, "message": "teacher_id required"}), 400

    teacher = db.session.get(User, int(teacher_id))
    if not teacher or teacher.role != "teacher" or not teacher.is_active_account:
        return jsonify({"success": False, "message": "teacher not found"}), 404

    try:
        result = dispatch_monthly_reports_for(teacher, data.get("students"))
    except Exception:
        logger.exception("[n8n] dispatch-monthly-reports failed for teacher %s", teacher_id)
        return jsonify({"success": False, "message": "dispatch failed"}), 500

    if result.get("error") == "no_students":
        return jsonify({"success": True, "dispatched": 0, "remaining": [],
                        "message": "no students for this teacher"})
    return jsonify({"success": True, "dispatched": result["dispatched"],
                    "remaining": result["remaining"]})


# ---------------------------------------------------------------------------
# Workflow 16 — Nightly plan expiry (audit point 10)
# ---------------------------------------------------------------------------

@n8n_internal_bp.route("/plan-expiry", methods=["POST"])
@_require_internal_token
def plan_expiry():
    """Warn accounts whose paid plan ends within 3 days and move expired ones
    to Starter. ``?dry_run=1`` only reports who would be affected."""
    from services.plan_expiry import run_plan_expiry

    dry_run = request.args.get("dry_run", "").lower() in ("1", "true", "yes")
    result = run_plan_expiry(dry_run=dry_run)
    try:
        from services.quest_pass import run_reminders
        result["quest_pass_reminders"] = run_reminders(dry_run=dry_run)
    except Exception as exc:  # noqa: BLE001 - reminders must never stop plan expiry
        logger.warning("Quest Pass reminders failed: %s", exc)
    logger.info("n8n /plan-expiry: %d downgraded, %d warned (dry_run=%s)",
                len(result["downgraded"]), len(result["warned"]), dry_run)
    return jsonify(result)


# ---------------------------------------------------------------------------
# Workflow 15 — Send Plan Invoice via WhatsApp
# ---------------------------------------------------------------------------

@n8n_internal_bp.route("/send-invoice-whatsapp", methods=["POST"])
@_require_internal_token
def send_invoice_whatsapp():
    """
    Receives an invoice dispatch request from n8n Workflow 15 and sends the
    official tax invoice PDF to the teacher via Meta WhatsApp Cloud API (or Gupshup fallback).

    Expected JSON body:
      - teacher_phone: str (required, e.g. "+919876543210")
      - teacher_name: str (optional)
      - plan_title: str (optional, e.g. "Pro Lite")
      - amount_inr: float | str (optional)
      - invoice_number: str (optional, e.g. "INV/2026/00001")
      - pdf_url: str (optional, public/direct download link to PDF)
      - media_id: str (optional, pre-uploaded Meta Cloud API media id)
      - payment_id: str (optional, e.g. "pay_XXXXX")
    """
    from app.services.whatsapp_service import whatsapp_service

    data = request.get_json(silent=True) or {}
    teacher_phone = (data.get("teacher_phone") or "").strip()
    if not teacher_phone:
        return jsonify({"success": False, "message": "teacher_phone required"}), 400

    teacher_name = data.get("teacher_name") or "Teacher"
    plan_title = data.get("plan_title") or "Subscription"
    invoice_number = data.get("invoice_number") or "Invoice"
    pdf_url = (data.get("pdf_url") or data.get("document_url") or "").strip()
    media_id = (data.get("media_id") or "").strip()
    payment_id = (data.get("payment_id") or "").strip()

    try:
        amount_inr = float(data.get("amount_inr") or 0.0)
    except (ValueError, TypeError):
        amount_inr = 0.0

    if not pdf_url and not media_id:
        return jsonify({"success": False, "message": "Either pdf_url or media_id is required"}), 400

    try:
        if media_id:
            caption = (
                f"🧾 *The Tutor Track — Subscription Invoice*\n\n"
                f"Hi {teacher_name}, thank you for your payment!\n\n"
                f"• Plan: {plan_title}\n"
                f"• Invoice No: {invoice_number}\n"
                f"• Amount Paid: ₹{amount_inr:.2f}\n"
            )
            if payment_id:
                caption += f"• Payment ID: {payment_id}\n"
            caption += "\nYour official tax invoice PDF from Odoo is attached above."

            safe_invoice_name = invoice_number.replace("/", "_").replace(" ", "_")
            filename = f"Invoice_{safe_invoice_name}.pdf"

            success = whatsapp_service.send_meta_document_media_id(
                to_number=teacher_phone,
                media_id=media_id,
                filename=filename,
                caption=caption,
            )
        else:
            success = whatsapp_service.send_invoice_document(
                to_number=teacher_phone,
                document_url=pdf_url,
                invoice_number=invoice_number,
                teacher_name=teacher_name,
                plan_title=plan_title,
                amount_inr=amount_inr,
                payment_id=payment_id,
            )

        if success:
            logger.info(
                "n8n /send-invoice-whatsapp: Successfully dispatched invoice %s to %s",
                invoice_number,
                whatsapp_service.clean_phone(teacher_phone),
            )
            return jsonify({
                "success": True,
                "message": "Invoice sent via WhatsApp",
                "invoice_number": invoice_number,
            }), 200
        else:
            logger.warning(
                "n8n /send-invoice-whatsapp: Failed sending invoice %s to %s",
                invoice_number,
                teacher_phone,
            )
            return jsonify({
                "success": False,
                "message": "Failed to send invoice via WhatsApp provider",
            }), 502

    except Exception as exc:
        logger.exception("n8n /send-invoice-whatsapp exception: %s", exc)
        return jsonify({"success": False, "message": str(exc)}), 500
