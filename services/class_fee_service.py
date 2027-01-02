"""
Classroom Fee Reconciliation Service.
Handles in-classroom fee generation, audit status tracking, offline payment verification,
and automated bulk/single WhatsApp payment reminders.
"""
from __future__ import annotations

import datetime
import logging
from typing import Optional, Dict, Any, List, Tuple

from app.extensions import db
from app.models.course import CourseClass, Batch, Enrollment
from app.models.student import StudentProfile
from app.models.finance import FeeLedger
from app.models.user import User
from app.services.data_scoping_service import DataScopingService
from app.helpers import safe_commit
from app.services.whatsapp_service import whatsapp_service
from app.utils import current_fee_month, fee_month_key, ist_today, to_ist, whatsapp_chat_link
from services.family_access import portal_link, receipt_link
from services.whatsapp_quota_service import get_user_whatsapp_status, send_counted

logger = logging.getLogger(__name__)


MAX_FEE = 1_000_000  # ₹10,00,000. Anything above is a typing mistake.
CLAIM_REJECTED = "Claim rejected by teacher"
NOT_SENT_HELP = 'WhatsApp sending is not set up. Use the "Open WhatsApp" button to message the parent yourself.'


def get_current_month_year() -> str:
    """The current month in India, e.g. 'November 2026'."""
    return current_fee_month()


def clean_month(label: Optional[str]) -> str:
    """The month as we store it ("dec 2026" -> "December 2026"). Empty means
    this month. A label we can't read comes back unchanged."""
    label = " ".join((label or "").split())
    if not label:
        return current_fee_month()
    day = fee_month_key(label)
    if day == datetime.date.min:
        try:
            day = datetime.datetime.strptime(label, "%Y-%m").date()  # <input type="month">
        except ValueError:
            return label
    return day.strftime("%B %Y")


def rupees(amount) -> str:
    """₹1,50,000: Indian commas."""
    digits = str(abs(int(amount or 0)))
    start, last = digits[:-3], digits[-3:]
    groups = []
    while start:
        groups.insert(0, start[-2:])
        start = start[:-2]
    return ("-" if (amount or 0) < 0 else "") + "₹" + ",".join(groups + [last])


def fees_by_child(students: List[StudentProfile], rows: List[FeeLedger]) -> Dict[int, List[FeeLedger]]:
    """Sort fee rows of one class into {child id: rows}, each row used once.

    ``students`` must be everyone in the class. Old rows have no child id, only
    an account: they go to the child who logs in with it, else to that parent's
    first child in the class.
    """
    by_child: Dict[int, List[FeeLedger]] = {}
    by_login: Dict[int, int] = {}
    by_parent: Dict[int, int] = {}
    for sp in sorted(students, key=lambda x: x.id):
        if sp.student_user_id:
            by_login.setdefault(sp.student_user_id, sp.id)
        if sp.parent_id:
            by_parent.setdefault(sp.parent_id, sp.id)
    for row in rows:
        child_id = row.student_profile_id or by_login.get(row.student_id) or by_parent.get(row.student_id)
        if child_id:
            by_child.setdefault(child_id, []).append(row)
    return by_child


def month_list(rows: List[FeeLedger]) -> str:
    """"November, December". The year is added when it is not this year."""
    this_year = ist_today().year
    names = []
    for row in sorted(rows, key=lambda r: fee_month_key(r.month_year)):
        day = fee_month_key(row.month_year)
        names.append(day.strftime("%B") if day.year == this_year else row.month_year)
    return ", ".join(dict.fromkeys(names))


def reminder_chat_link(child: Optional[StudentProfile], course: CourseClass, unpaid: List[FeeLedger]) -> Optional[str]:
    """wa.me link that opens the teacher's own WhatsApp with a reminder typed in."""
    if not child or not unpaid:
        return None
    tutor = course.tutor
    sign_off = f" - {tutor.display_name or tutor.username}" if tutor else ""
    total = rupees(sum(r.amount_due or 0 for r in unpaid))
    return whatsapp_chat_link(
        child.parent_phone,
        f"Namaste, a reminder that {child.name}'s {course.subject} fee of {total} ({month_list(unpaid)}) is due. "
        f"You can see and pay it here: {portal_link(child)}. "
        f"If you have already paid, please ignore this.{sign_off}",
    )


def receipt_chat_link(child: Optional[StudentProfile], ledger: FeeLedger) -> Optional[str]:
    """wa.me link that opens the teacher's own WhatsApp with the receipt link typed in."""
    if not child or ledger.status != "confirmed":
        return None
    return whatsapp_chat_link(
        child.parent_phone,
        f"Namaste, we have received {child.name}'s fee of {rupees(ledger.amount_due)} for {ledger.month_year}. "
        f"Here is the receipt: {receipt_link(child, ledger)}",
    )


def get_classroom_fee_reconciliation(
    course: CourseClass,
    month_year: Optional[str] = None,
    batch_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Build a complete fee reconciliation summary for the classroom.
    Maps all enrolled StudentProfiles against FeeLedger records for the specified month.
    """
    target_month = clean_month(month_year)

    # Everyone in the class: old fee rows can only be matched with all of them.
    everyone = _students_in(course)
    students = [sp for sp in everyone if sp.batch_id == batch_id] if batch_id else everyone

    rows = FeeLedger.query.filter(
        FeeLedger.class_id == course.id,
        db.or_(FeeLedger.month_year == target_month, FeeLedger.status == "unpaid"),
    ).order_by(FeeLedger.id).all()
    this_month = fees_by_child(everyone, [r for r in rows if r.month_year == target_month])
    all_unpaid = fees_by_child(everyone, [r for r in rows if r.status == "unpaid"])

    student_items: List[Dict[str, Any]] = []
    paid_count = 0
    claimed_count = 0
    unpaid_count = 0
    total_expected = 0
    total_collected = 0

    base_fee = int(course.monthly_fee or 0)

    for sp in students:
        ledger = next(iter(this_month.get(sp.id, [])), None)

        if ledger:
            fee_amount = int(ledger.amount_due)
            status = ledger.status or "unpaid"
            ledger_id = ledger.id
            paid_at_str = to_ist(ledger.paid_at).strftime("%d %b %Y, %I:%M %p") if ledger.paid_at else None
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

        portal_url = portal_link(sp)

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
            # Opens the teacher's own WhatsApp. It never means "sent".
            "wa_reminder_url": reminder_chat_link(sp, course, all_unpaid.get(sp.id, [])) if status == "unpaid" else None,
            "receipt_url": receipt_link(sp, ledger) if status == "confirmed" else None,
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


def _students_in(course: CourseClass) -> List[StudentProfile]:
    return (
        StudentProfile.query.join(Batch, StudentProfile.batch_id == Batch.id)
        .filter(Batch.course_class_id == course.id)
        .order_by(StudentProfile.name, StudentProfile.id)
        .all()
    )


def raise_classroom_fee_request(
    course: CourseClass,
    teacher: User,
    month_year: Optional[str] = None,
    amount_override: Optional[int] = None,
    send_whatsapp: bool = True,
    send_in_background: bool = False,
) -> Dict[str, Any]:
    """
    Create one month's fee for everyone in the class, and (optionally) message
    the families who still owe it. This is the only place fees are created.

    Safe to press twice: a child who already has a fee for the month keeps it,
    with its own amount and status. Only families whose fee is unpaid are
    messaged, with the amount on their own fee.

    Returns ``created_count``, ``notified_count``, ``queued_count``,
    ``month_year``, ``error`` (a sentence to show when nothing was done, else
    None) and ``whatsapp_ready``. Fees are saved before any message goes out;
    if saving fails nobody is messaged. With ``send_in_background`` messages go
    out after the page returns: ``notified_count`` is then None and
    ``queued_count`` says how many are waiting.
    """
    target_month = clean_month(month_year)
    result = {
        "created_count": 0, "notified_count": 0, "queued_count": 0,
        "month_year": target_month, "error": None,
        "whatsapp_ready": whatsapp_service.can_send,
    }
    if len(target_month) > 20 or fee_month_key(target_month) == datetime.date.min:
        result["month_year"] = current_fee_month()
        result["error"] = f"We could not read that month. Please write it like {current_fee_month()}."
        return result
    try:
        fee_amount = int(amount_override if amount_override is not None else (course.monthly_fee or 0))
    except (TypeError, ValueError):
        fee_amount = 0
    if fee_amount <= 0:
        result["error"] = "Please set the monthly fee for this class first."
        return result
    if fee_amount > MAX_FEE:
        result["error"] = f"That fee is too big. The most you can ask for is {rupees(MAX_FEE)}."
        return result

    institute_id = course.institute_id
    # Two presses at the same moment wait for each other here (Postgres), so
    # the second one sees the rows of the first.
    db.session.query(CourseClass.id).filter_by(id=course.id).with_for_update().first()

    students = _students_in(course)
    rows = FeeLedger.query.filter_by(class_id=course.id, month_year=target_month).order_by(FeeLedger.id).all()
    existing = fees_by_child(students, rows)
    # One row per account, class and month (unique index, migration 0008).
    used_accounts = {r.student_id for r in rows if r.student_id}

    def add_fee(profile_id, account_id):
        if account_id in used_accounts:
            account_id = None
        elif account_id:
            used_accounts.add(account_id)
        ledger = FeeLedger(
            class_id=course.id, student_profile_id=profile_id, student_id=account_id,
            month_year=target_month, amount_due=fee_amount, status="unpaid", institute_id=institute_id,
        )
        db.session.add(ledger)
        result["created_count"] += 1
        return ledger

    to_remind = []
    for sp in students:
        mine = existing.get(sp.id)
        # Never put the parent's account here: brothers and sisters share it,
        # and the unique index would refuse the second child.
        ledger = mine[0] if mine else add_fee(sp.id, sp.student_user_id)
        if ledger.status == "unpaid" and sp.parent_phone:
            to_remind.append((sp, ledger))

    # Students who joined with a class code but have no child record yet.
    known = {uid for sp in students for uid in (sp.student_user_id, sp.parent_id) if uid}
    for enrollment in Enrollment.query.filter_by(class_id=course.id, status="approved").all():
        if enrollment.student_id not in known | used_accounts:
            add_fee(None, enrollment.student_id)

    reminders = []
    if send_whatsapp:
        for sp, ledger in to_remind:
            _, upi_id = ledger.payee
            reminders.append({
                "to_number": sp.parent_phone,
                "parent_name": f"Parent of {sp.name}",
                "student_name": sp.name,
                "amount": str(ledger.amount_due),
                "month_year": target_month,
                "upi_pay_link": portal_link(sp),
                "class_name": course.subject,
                "teacher_upi": upi_id or "please ask your teacher",
            })

    # Save the fee records before any message goes out (audit point 9).
    if not safe_commit():
        result["created_count"] = 0
        result["error"] = "We could not save the fees, so nothing was created and nobody was messaged. Please try again."
        return result

    if reminders:
        from app.services.background import run_each_in_background, runs_inline
        if not send_in_background or runs_inline():
            result["notified_count"] = _send_fee_reminders(teacher.id, reminders)
        elif whatsapp_service.can_send:
            # B4: one saved job per parent, so a failed one is retried alone.
            run_each_in_background(_send_fee_reminders, reminders, teacher.id)
            result["queued_count"] = len(reminders)
            result["notified_count"] = None

    logger.info(
        "raise_classroom_fee_request: created %d, notified %s, queued %d for %s in class %d",
        result["created_count"], result["notified_count"], result["queued_count"], target_month, course.id,
    )
    return result


def _send_fee_reminders(teacher_id, reminders, strict: bool = False) -> int:
    """Send WhatsApp fee payment links, as many as the teacher's plan has left.
    Takes plain values, not ORM objects.

    ``strict`` (saved background jobs, one reminder each): raise when a
    message fails so the job is retried, and do nothing while WhatsApp is
    not set up on the server or the plan has no messages left.
    """
    if strict and not whatsapp_service.is_configured():
        return 0
    teacher = db.session.get(User, teacher_id)
    sent = 0
    for r in reminders:
        try:
            if send_counted(teacher, whatsapp_service.send_fee_payment_reminder, **r):
                sent += 1
            elif strict and get_user_whatsapp_status(teacher)["can_send"]:
                raise RuntimeError("WhatsApp did not accept the fee reminder")
        except Exception as exc:  # noqa: BLE001
            if strict:
                raise
            logger.warning("Fee reminder WhatsApp failed for %s: %s", r.get("student_name"), exc)
    return sent


def verify_or_record_payment(
    ledger_id: int,
    teacher: User,
    action: str = "confirm",
    payment_method: str = "cash",
    transaction_ref: str = "",
    notify: bool = True,
) -> Tuple[bool, str]:
    """
    The teacher confirms a payment (``confirm``), or says it did not arrive
    (``reject``). Confirming twice changes nothing the second time. After a
    first confirm the family gets a WhatsApp note when sending is set up.
    """
    ledger = db.session.get(FeeLedger, ledger_id)
    if not ledger:
        return False, "Fee record not found."

    if not DataScopingService.can_manage(teacher, CourseClass, ledger.class_id):
        return False, "Unauthorized: You do not have access to this course."

    if action == "confirm":
        if ledger.status == "confirmed":
            return True, f"The {ledger.month_year} fee was already confirmed."
        old_ref = "" if ledger.transaction_ref == CLAIM_REJECTED else ledger.transaction_ref
        ledger.status = "confirmed"
        ledger.paid_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
        ledger.payment_method = (payment_method or ledger.payment_method or "cash")[:30]
        ledger.transaction_ref = (transaction_ref or old_ref or "Verified by teacher in classroom")[:100]

        if not safe_commit():
            return False, "Failed saving confirmation."
        _after_confirm(ledger, notify)
        return True, f"Payment of {rupees(ledger.amount_due)} confirmed for {ledger.month_year}."

    if action == "reject":
        if ledger.status == "confirmed" and ledger.payment_method == "razorpay":
            return False, "This fee was paid online, so it can't be marked as unpaid."
        ledger.status = "unpaid"
        ledger.paid_at = None
        ledger.payment_method = None
        ledger.transaction_ref = CLAIM_REJECTED
        if safe_commit():
            return True, "Marked as not paid."
        return False, "Failed rejecting claim."

    return False, f"Unknown action: {action}"


def record_payments(ledger_ids: List[int], teacher: User, payment_method: str) -> Tuple[List[FeeLedger], List[str]]:
    """Mark several months paid at once. Returns (fees now paid, problems).
    The family gets one note for the whole amount, not one per month."""
    done, problems = [], []
    for ledger_id in dict.fromkeys(ledger_ids):
        ledger = db.session.get(FeeLedger, ledger_id)
        if ledger is not None and ledger.status == "confirmed":
            continue
        ok, message = verify_or_record_payment(ledger_id, teacher, "confirm", payment_method, notify=False)
        if ok:
            done.append(ledger)
        else:
            problems.append(message)
    by_child: Dict[Any, List[FeeLedger]] = {}
    for ledger in done:
        by_child.setdefault((ledger.class_id, ledger.student_profile_id, ledger.student_id), []).append(ledger)
    for ledgers in by_child.values():
        _notify_paid(ledgers)
    return done, problems


def _after_confirm(ledger: FeeLedger, notify: bool) -> None:
    """Things that follow a confirmed payment. None of them may undo it."""
    try:
        from app.services.background import run_in_background
        run_in_background(_fire_paid_event, ledger.id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed firing fee event webhook on manual verification: %s", exc)
    try:
        if ledger.student_profile_id:
            from types import SimpleNamespace
            from utils.badge_logic import check_fee_badges
            # Badges belong to the child's record; the badge code reads .student_id.
            check_fee_badges(SimpleNamespace(status="confirmed", student_id=ledger.student_profile_id))
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        logger.warning("Fee badge not given: %s", exc)
    if notify:
        _notify_paid([ledger])


def _fire_paid_event(ledger_id: int) -> None:
    from blueprints.payment import _fire_fee_event_webhook
    ledger = db.session.get(FeeLedger, ledger_id)
    if ledger:
        _fire_fee_event_webhook(ledger, ledger.transaction_ref or "offline_verified", event="fee_paid")


def _notify_paid(ledgers: List[FeeLedger]) -> None:
    """Queue one "we received your payment" WhatsApp for these fees of one child."""
    try:
        from app.services.background import run_in_background
        first = ledgers[0]
        child = first.child
        if not child or not child.parent_phone:
            return
        run_in_background(
            _send_paid_note,
            to_number=child.parent_phone,
            parent_name="Parent",
            student_name=child.name,
            amount=str(sum(x.amount_due or 0 for x in ledgers)),
            month_year=", ".join(x.month_year for x in sorted(ledgers, key=lambda x: fee_month_key(x.month_year))),
            receipt_id=", ".join(f"REC-{x.id}" for x in ledgers),
            teacher_name=first.payee[0],
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Payment note not queued: %s", exc)


def _send_paid_note(**message) -> None:
    try:
        whatsapp_service.send_fee_payment_confirmed(**message)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Payment note not sent: %s", exc)


def nudge_student_fee(ledger_id: int, teacher: User) -> Tuple[bool, str]:
    """
    Send a single WhatsApp fee payment reminder for a specific student's ledger entry.
    """
    ledger = db.session.get(FeeLedger, ledger_id)
    if not ledger:
        return False, "Fee record not found."

    if not DataScopingService.can_manage(teacher, CourseClass, ledger.class_id):
        return False, "Unauthorized."

    if ledger.status != "unpaid":
        return False, "No reminder needed: this fee is already paid or waiting for you to confirm."

    sp = ledger.child
    if not sp:
        return False, "Student details not found."

    if not sp.parent_phone:
        return False, f"No parent phone number registered for {sp.name}."

    _, upi_id = ledger.payee
    if not get_user_whatsapp_status(teacher)["can_send"]:
        return False, 'Your plan has no WhatsApp messages left. Use the "Open WhatsApp" button to message the parent.'
    ok = send_counted(
        teacher, whatsapp_service.send_fee_payment_reminder,
        to_number=sp.parent_phone,
        parent_name=f"Parent of {sp.name}",
        student_name=sp.name,
        amount=str(ledger.amount_due),
        month_year=ledger.month_year,
        upi_pay_link=portal_link(sp),
        class_name=ledger.course.subject,
        teacher_upi=upi_id or "please ask your teacher",
    )

    if ok:
        return True, f"WhatsApp reminder sent to {sp.name}'s parent ({sp.parent_phone})."
    if not whatsapp_service.can_send:
        return False, NOT_SENT_HELP
    return False, 'The reminder could not be sent. Use the "Open WhatsApp" button to message the parent yourself.'
