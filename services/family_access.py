"""Who may see and pay for which child.

One place for the rules, so no page invents its own:

* A parent sees a child when the child's record names them (``parent_id``), or
  when their *verified* phone is exactly the parent phone on the record.
  Typing a number into a profile proves nothing (anyone can do that).
* A student sees a record when it names their own account.
"""
from __future__ import annotations

import re
import secrets

from flask import current_app

from app.extensions import db
from app.models.attendance import Attendance
from app.models.finance import FeeLedger
from app.models.student import StudentProfile
from app.utils import fee_month_key


def last_ten_digits(phone) -> str:
    """The last 10 digits of a phone number, or "" if there are fewer."""
    digits = re.sub(r"\D", "", phone or "")
    return digits[-10:] if len(digits) >= 10 else ""


def children_of(user) -> list[StudentProfile]:
    """Every child this account may see as a parent."""
    children = StudentProfile.query.filter(StudentProfile.parent_id == user.id).all()
    phone = last_ten_digits(user.phone_number) if user.phone_verified else ""
    if phone:
        seen = {c.id for c in children}
        # The database narrows it down, the exact check below decides.
        maybe = StudentProfile.query.filter(StudentProfile.parent_phone.like(f"%{phone[-4:]}")).all()
        children += [c for c in maybe if c.id not in seen and last_ten_digits(c.parent_phone) == phone]
    return sorted(children, key=lambda c: c.id)


def child_of(user, student_id):
    """The child with this id if ``user`` is their parent, else None."""
    child = db.session.get(StudentProfile, student_id) if student_id else None
    if child is None:
        return None
    if child.parent_id == user.id:
        return child
    phone = last_ten_digits(user.phone_number) if user.phone_verified else ""
    return child if phone and last_ten_digits(child.parent_phone) == phone else None


def own_profiles(user) -> list[StudentProfile]:
    """A student's own class records, the ones naming their login first."""
    rows = StudentProfile.query.filter(
        db.or_(StudentProfile.student_user_id == user.id, StudentProfile.parent_id == user.id)
    ).all()
    return sorted(rows, key=lambda p: (p.student_user_id != user.id, p.id))


def fees_condition(user, profiles):
    """SQL condition: fees of these children, plus old fees made out directly
    to this account before children had their own records."""
    return db.or_(
        db.and_(FeeLedger.student_profile_id.is_(None), FeeLedger.student_id == user.id),
        *[FeeLedger.belongs_to_profile(p) for p in profiles],
    )


def family_fees(condition) -> list[FeeLedger]:
    """Fees as a family should see them: unpaid first (oldest month on top),
    then those waiting for the teacher, then paid ones, newest first."""
    order = {"unpaid": 0, "claimed_paid": 1}
    fees = FeeLedger.query.filter(condition).order_by(FeeLedger.id).all()
    fees.sort(key=lambda f: fee_month_key(f.month_year), reverse=True)
    paid = [f for f in fees if f.status not in order]
    waiting = sorted((f for f in reversed(fees) if f.status in order), key=lambda f: order[f.status])
    return waiting + paid


def may_pay(user, ledger) -> bool:
    """True if this fee is for the user's own child, or for the student themself."""
    profiles = {p.id: p for p in children_of(user) + own_profiles(user)}.values()
    return db.session.query(
        FeeLedger.query.filter(FeeLedger.id == ledger.id, fees_condition(user, profiles)).exists()
    ).scalar()


def portal_token(child) -> str:
    """The secret in the child's no-login family link. The short family code is
    never used in a link: it can be guessed."""
    if not child.access_token:
        child.access_token = secrets.token_urlsafe(24)
        db.session.commit()
    return child.access_token


def portal_link(child) -> str:
    """Full address of the child's no-login family page."""
    from app.helpers import public_url
    try:
        return public_url("student.public_student_portal", access_token=portal_token(child))
    except RuntimeError:  # outside a request, with no BASE_APP_URL
        return f"https://thetutortrack.com/portal/p/{portal_token(child)}"


def receipt_link(child, ledger) -> str:
    return f"{portal_link(child)}/receipt/{ledger.id}"


def attendance_summary(child) -> dict:
    """Attendance out of the classes where the teacher marked this child.

    Classes still to come, or where attendance was not taken, do not count.
    ``rate`` is None when nothing has been recorded.
    """
    rows = dict(
        db.session.query(Attendance.is_present, db.func.count(Attendance.id))
        .filter(Attendance.student_id == child.id)
        .group_by(Attendance.is_present)
        .all()
    )
    total = sum(rows.values())
    present = rows.get(True, 0)
    return {
        "present": present,
        "total": total,
        "rate": round(present / total * 100) if total else None,
    }


CLAIM_REF = re.compile(r"[A-Za-z0-9/._-]{4,30}")


def claim_paid(condition, ledger_id: int, reference: str = "") -> tuple[str, str]:
    """A family says "I've paid". Returns (result, message to show).

    ``condition`` limits which fees may be touched. The change is one
    "only if still unpaid" update, so pressing twice, or pressing just as the
    teacher confirms, can never undo a confirmed payment. The teacher always
    has the last word: this never marks a fee as received.
    """
    reference = re.sub(r"\s+", "", reference or "")
    if reference and not CLAIM_REF.fullmatch(reference):
        return "invalid", (
            "That payment number does not look right. Use only letters and numbers "
            "(30 at most), or leave it empty."
        )
    ledger = FeeLedger.query.filter(FeeLedger.id == ledger_id, condition).first()
    if ledger is None:
        return "not_found", "We could not find that fee."
    changed = (
        FeeLedger.query.filter(FeeLedger.id == ledger.id, FeeLedger.status == "unpaid")
        .update({"status": "claimed_paid", "transaction_ref": reference or None}, synchronize_session=False)
    )
    if not changed:
        db.session.refresh(ledger)
        if ledger.status == "claimed_paid":
            return "already", "Your teacher already knows. They will check and confirm it."
        return "closed", "Only unpaid fees can be claimed as paid. This one is already settled."
    try:
        db.session.commit()
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        current_app.logger.error("Could not save fee claim %s: %s", ledger_id, exc)
        return "error", "We could not save that. Please try again."
    _tell_teacher(ledger_id)
    return "claimed", "Thank you. Your teacher will check and confirm the payment."


def _tell_teacher(ledger_id: int) -> None:
    """Fire the n8n "fee claimed" event after the page returns. Never raises."""
    try:
        from app.services.background import run_in_background
        run_in_background(_fire_claim_event, ledger_id)
    except Exception as exc:  # noqa: BLE001
        current_app.logger.warning("fee_claimed event not queued: %s", exc)


def _fire_claim_event(ledger_id: int) -> None:
    from blueprints.payment import _fire_fee_event_webhook
    ledger = db.session.get(FeeLedger, ledger_id)
    if ledger:
        _fire_fee_event_webhook(ledger, None, event="fee_claimed")


_CHILD_LINK_SALT = "whatsapp-child-link"
_CHILD_LINK_MAX_AGE = 7 * 86400


def send_child_link_email(child, email: str) -> None:
    """Ask the owner of ``email`` to confirm before the child joins their account."""
    from flask_mail import Message

    from app import ts
    from app.helpers import public_url, send_email_async

    email = email.strip().lower()
    token = ts.dumps({"child": child.id, "email": email}, salt=_CHILD_LINK_SALT)
    msg = Message(subject="Confirm your The Tutor Track parent account", recipients=[email])
    msg.body = (
        f"Hi,\n\n"
        f"Someone signed up a child on WhatsApp and gave this email address for the parent.\n\n"
        f"If that was you, confirm here within 7 days:\n"
        f"{public_url('auth.confirm_child', token=token)}\n\n"
        f"If it wasn't you, ignore this email and nothing will change.\n\n"
        f"The Tutor Track Team"
    )
    try:
        send_email_async(msg)
    except Exception as exc:  # noqa: BLE001
        current_app.logger.warning("Child link email not sent: %s", exc)


def read_child_link(token: str):
    """(child, email) from a confirmation link, or None if it is not valid."""
    from itsdangerous import BadSignature

    from app import ts

    try:
        data = ts.loads(token, salt=_CHILD_LINK_SALT, max_age=_CHILD_LINK_MAX_AGE)
    except BadSignature:  # also covers an expired link
        return None
    child = db.session.get(StudentProfile, data["child"])
    return (child, data["email"]) if child else None


def link_confirmed_parent(child, email: str) -> bool:
    """Link the child to the account of a confirmed email address."""
    from werkzeug.security import generate_password_hash

    from app.models.user import User

    parent = User.query.filter(db.func.lower(User.username) == email).first()
    if child.parent_id is not None:
        return parent is not None and child.parent_id == parent.id
    if parent is None:
        parent = User(
            username=email, role="parent", is_verified=True, is_approved=True,
            password_hash=generate_password_hash(secrets.token_hex(32)),
        )
        db.session.add(parent)
        db.session.flush()
    elif parent.role not in ("parent", "teacher") or not parent.is_active_account:
        return False
    child.parent_id = parent.id
    db.session.commit()
    return True
