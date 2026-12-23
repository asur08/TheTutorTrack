"""
Classroom Fee Reconciliation Service.
Handles in-classroom fee generation, audit status tracking, offline payment verification,
and automated bulk/single WhatsApp payment reminders.
"""
from __future__ import annotations

import datetime
import logging
from typing import Optional, Dict, Any, List, Tuple

from app.services.fee_lookup import fee_filter_for_profile
from app.extensions import db
from app.models.course import CourseClass, Batch
from app.models.student import StudentProfile
from app.models.finance import FeeLedger
from app.models.user import User
from app.services.data_scoping_service import DataScopingService
from app.helpers import safe_commit, generate_upi_link
from app.services.whatsapp_service import whatsapp_service
from app.helpers import public_url  # noqa: E402

logger = logging.getLogger(__name__)


def get_current_month_year() -> str:
    """Return formatted current month and year, e.g. 'November 2026'."""
    return datetime.datetime.now().strftime("%B %Y")


def get_classroom_fee_reconciliation(
    course: CourseClass,
    month_year: Optional[str] = None,
    batch_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Build a complete fee reconciliation summary for the classroom.
    Maps all enrolled StudentProfiles against FeeLedger records for the specified month.
    """
    target_month = (month_year or "").strip() or get_current_month_year()

    # Query students in the course's batches
    if batch_id:
        batch = db.session.get(Batch, batch_id)
        if batch and batch.course_class_id == course.id:
            students = StudentProfile.query.filter_by(batch_id=batch.id).order_by(StudentProfile.name).all()
        else:
            students = []
    else:
        batch_ids = [b.id for b in course.batches]
        if batch_ids:
            students = StudentProfile.query.filter(
                StudentProfile.batch_id.in_(batch_ids)
            ).order_by(StudentProfile.name).all()
        else:
            students = []

    # Query all FeeLedger records for this course and month
    fee_records = FeeLedger.query.filter_by(
        class_id=course.id,
        month_year=target_month,
    ).all()

    # Index fee records by student_profile_id and student_id
    records_by_sp_id: Dict[int, FeeLedger] = {}
    records_by_user_id: Dict[int, FeeLedger] = {}
    for fr in fee_records:
        if fr.student_profile_id:
            records_by_sp_id[fr.student_profile_id] = fr
        # Rows already tied to a child are matched by profile only, so two
        # siblings in one class never share a row.
        if fr.student_id and not fr.student_profile_id:
            records_by_user_id[fr.student_id] = fr

    student_items: List[Dict[str, Any]] = []
    paid_count = 0
    claimed_count = 0
    unpaid_count = 0
    total_expected = 0
    total_collected = 0

    base_fee = int(course.monthly_fee or 0)

    for sp in students:
        # Match ledger record
        ledger = records_by_sp_id.get(sp.id)
        if not ledger and sp.student_user_id:
            ledger = records_by_user_id.get(sp.student_user_id)
        if not ledger and sp.parent_id:
            ledger = records_by_user_id.get(sp.parent_id)

        if ledger:
            fee_amount = int(ledger.amount_due)
            status = ledger.status or "unpaid"
            ledger_id = ledger.id
            paid_at_str = ledger.paid_at.strftime("%d %b %Y, %I:%M %p") if ledger.paid_at else None
            payment_method = ledger.payment_method
            transaction_ref = ledger.transaction_ref
        else:
            fee_amount = base_fee
            status = "not_requested"
            ledger_id = None
            paid_at_str = None
            payment_method = None
            transaction_ref = None

        total_expected += fee_amount

        if status == "confirmed":
            paid_count += 1
            total_collected += fee_amount
        elif status == "claimed_paid":
            claimed_count += 1
        else:
            unpaid_count += 1

        # Student Portal URL
        token = sp.access_token or sp.family_access_code
        try:
            portal_url = public_url("student.public_student_portal", access_token=token)
        except RuntimeError:
            portal_url = f"https://thetutortrack.com/portal/p/{token}"

        student_items.append({
            "student_id": sp.id,
            "student_name": sp.name,
            "parent_phone": sp.parent_phone or "",
            "family_access_code": sp.family_access_code,
            "ledger_id": ledger_id,
            "status": status,
            "status_label": {
                "confirmed": "Paid",
                "claimed_paid": "Awaiting Verification",
                "unpaid": "Unpaid",
                "not_requested": "Not Requested",
            }.get(status, status.title()),
            "amount_due": fee_amount,
            "paid_at": paid_at_str,
            "payment_method": payment_method or ("Online" if status == "confirmed" else None),
            "transaction_ref": transaction_ref,
            "portal_url": portal_url,
        })

    collection_pct = round((total_collected / total_expected) * 100) if total_expected > 0 else 0
    total_pending = max(0, total_expected - total_collected)

    summary = {
        "total_students": len(students),
        "total_expected": total_expected,
        "total_collected": total_collected,
        "total_pending": total_pending,
        "collection_pct": collection_pct,
        "paid_count": paid_count,
        "claimed_count": claimed_count,
        "unpaid_count": unpaid_count,
    }

    return {
        "month_year": target_month,
        "summary": summary,
        "students": student_items,
    }


def raise_classroom_fee_request(
    course: CourseClass,
    teacher: User,
    month_year: Optional[str] = None,
    amount_override: Optional[int] = None,
    send_whatsapp: bool = True,
    send_in_background: bool = False,
) -> Dict[str, Any]:
    """
    Raise monthly fee requests for all enrolled students in the course.
    Automatically dispatches WhatsApp payment links to parents with registered phone numbers.

    Fee records are saved first and messages sent afterwards, so a cut-off
    can never leave a parent reminded with no record. With
    ``send_in_background`` the messages go out after the page returns and
    ``notified_count`` is None; ``queued_count`` says how many were queued.
    """
    target_month = (month_year or "").strip() or get_current_month_year()
    fee_amount = int(amount_override if amount_override is not None else (course.monthly_fee or 0))

    batch_ids = [b.id for b in course.batches]
    if not batch_ids:
        return {"created_count": 0, "notified_count": 0, "month_year": target_month}

    students = StudentProfile.query.filter(
        StudentProfile.batch_id.in_(batch_ids)
    ).all()

    created_count = 0
    notified_count = 0
    reminders = []

    for sp in students:
        # Check if record already exists for this student and month
        # Same child, same class, same month: reuse the row, whichever page
        # made it (plan A7). The old check compared a user id with a profile id.
        existing = FeeLedger.query.filter(
            FeeLedger.class_id == course.id,
            FeeLedger.month_year == target_month,
            fee_filter_for_profile(sp),
        ).first()

        if not existing:
            ledger = FeeLedger(
                class_id=course.id,
                student_profile_id=sp.id,
                student_id=sp.student_user_id or sp.parent_id,
                month_year=target_month,
                amount_due=fee_amount,
                status="unpaid",
                institute_id=teacher.primary_institute_id,
            )
            db.session.add(ledger)
            created_count += 1
        else:
            ledger = existing

        # Send WhatsApp payment reminder if parent phone is present
        if send_whatsapp and sp.parent_phone:
            clean_phone = whatsapp_service.clean_phone(sp.parent_phone)
            token = sp.access_token or sp.family_access_code
            try:
                pay_url = public_url("student.public_student_portal", access_token=token)
            except RuntimeError:
                pay_url = f"https://thetutortrack.com/portal/p/{token}"

            # If tutor has upi_id, append direct UPI link parameter
            if teacher.upi_id:
                direct_upi = generate_upi_link(
                    teacher.upi_id,
                    teacher.display_name or teacher.username,
                    fee_amount,
                    f"Fee {target_month} {sp.name}"
                )
                if not pay_url:
                    pay_url = direct_upi

            reminders.append({
                "to_number": clean_phone,
                "parent_name": f"Parent of {sp.name}",
                "student_name": sp.name,
                "amount": str(fee_amount),
                "month_year": target_month,
                "upi_pay_link": pay_url,
            })

    # Save the fee records before any message goes out (audit point 9).
    safe_commit()

    queued_count = 0
    if reminders:
        from app.services.background import run_in_background, runs_inline
        if send_in_background and not runs_inline():
            run_in_background(_send_fee_reminders, reminders)
            queued_count = len(reminders)
            notified_count = None
        else:
            notified_count = _send_fee_reminders(reminders)

    logger.info(
        "raise_classroom_fee_request: Created %d dues, notified %s (queued %d) via WhatsApp for %s in class %d",
        created_count, notified_count, queued_count, target_month, course.id
    )

    return {
        "created_count": created_count,
        "notified_count": notified_count,
        "queued_count": queued_count,
        "month_year": target_month,
    }


def _send_fee_reminders(reminders) -> int:
    """Send WhatsApp fee payment links. Takes plain dicts, not ORM objects."""
    sent = 0
    for r in reminders:
        try:
            if whatsapp_service.send_fee_payment_reminder(**r):
                sent += 1
        except Exception as exc:  # noqa: BLE001
            logger.warning("Fee reminder WhatsApp failed for %s: %s", r.get("student_name"), exc)
    return sent


def verify_or_record_payment(
    ledger_id: int,
    teacher: User,
    action: str = "confirm",
    payment_method: str = "cash",
    transaction_ref: str = "",
) -> Tuple[bool, str]:
    """
    Teacher action to verify an offline claim or record a direct cash payment.
    """
    ledger = db.session.get(FeeLedger, ledger_id)
    if not ledger:
        return False, "Fee record not found."

    if not DataScopingService.has_resource_access(teacher, CourseClass, ledger.class_id):
        return False, "Unauthorized: You do not have access to this course."

    if action == "confirm":
        ledger.status = "confirmed"
        ledger.paid_at = datetime.datetime.now(datetime.UTC)
        ledger.payment_method = payment_method or ("cash" if not ledger.payment_method else ledger.payment_method)
        ledger.transaction_ref = transaction_ref or ledger.transaction_ref or "Verified by teacher in classroom"

        if safe_commit():
            try:
                from blueprints.payment import _fire_fee_event_webhook
                _fire_fee_event_webhook(ledger, ledger.transaction_ref or "offline_verified", event="fee_paid")
            except Exception as exc:
                logger.warning("Failed firing fee event webhook on manual verification: %s", exc)

            return True, f"Payment of ₹{ledger.amount_due} confirmed for {ledger.month_year}."
        return False, "Failed saving confirmation."

    elif action == "reject":
        ledger.status = "unpaid"
        ledger.transaction_ref = "Claim rejected by teacher"
        if safe_commit():
            return True, "Payment claim marked as unpaid."
        return False, "Failed rejecting claim."

    return False, f"Unknown action: {action}"


def nudge_student_fee(ledger_id: int, teacher: User) -> Tuple[bool, str]:
    """
    Send a single WhatsApp fee payment reminder for a specific student's ledger entry.
    """
    ledger = db.session.get(FeeLedger, ledger_id)
    if not ledger:
        return False, "Fee record not found."

    if not DataScopingService.has_resource_access(teacher, CourseClass, ledger.class_id):
        return False, "Unauthorized."

    # Resolve student profile
    from app.services.fee_lookup import profile_for_fee

    sp = profile_for_fee(ledger)  # plan A1: never a user id read as a profile id
    if not sp:
        return False, "Student details not found."

    if not sp.parent_phone:
        return False, f"No parent phone number registered for {sp.name}."

    token = sp.access_token or sp.family_access_code
    try:
        pay_url = public_url("student.public_student_portal", access_token=token)
    except RuntimeError:
        pay_url = f"https://thetutortrack.com/portal/p/{token}"

    clean_phone = whatsapp_service.clean_phone(sp.parent_phone)
    ok = whatsapp_service.send_fee_payment_reminder(
        to_number=clean_phone,
        parent_name=f"Parent of {sp.name}",
        student_name=sp.name,
        amount=str(ledger.amount_due),
        month_year=ledger.month_year,
        upi_pay_link=pay_url,
    )

    if ok:
        return True, f"WhatsApp reminder sent to {sp.name}'s parent ({sp.parent_phone})."
    return False, "Failed delivering WhatsApp reminder."
