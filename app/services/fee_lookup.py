"""One place to answer "which fee rows belong to this child?".

Fee rows come from two places:

* the class page's fee requests (services/class_fee_service.py) store the
  child's StudentProfile id in ``student_profile_id`` and a *user* id
  (the student's own account, or the parent's) in ``student_id``;
* the Ledger page's "Generate dues" (blueprints/teacher_api.py) used to store
  only the student's user id in ``student_id``.

Several pages used to look fees up with ``student_id == profile.id``, which
mixes a profile id with a user id: a parent could see no fees, or another
family's rows when the two numbers happened to match. Every fee lookup now goes
through the helpers below (improvement plan A1 and A7).

Amounts in ``fee_ledger.amount_due`` and ``course_classes.monthly_fee`` are
whole rupees (never paise), so they are shown as stored (plan A2).
"""

from __future__ import annotations

import datetime

from sqlalchemy import and_, or_

from app.extensions import db


def fee_filter_for_profile(profile):
    """SQLAlchemy filter for the fee rows of one child (StudentProfile)."""
    from app.models.finance import FeeLedger

    clauses = [FeeLedger.student_profile_id == profile.id]
    batch = getattr(profile, "batch", None)
    class_id = getattr(batch, "course_class_id", None)
    if profile.student_user_id and class_id:
        # Older rows made on the Ledger page carry only the student's account
        # id. Keep them, but only for this child's own class.
        clauses.append(
            and_(
                FeeLedger.student_profile_id.is_(None),
                FeeLedger.student_id == profile.student_user_id,
                FeeLedger.class_id == class_id,
            )
        )
    return or_(*clauses)


def fees_for_profile(profile, unpaid_only: bool = False):
    """Query of a child's fee rows, newest first."""
    from app.models.finance import FeeLedger

    query = FeeLedger.query.filter(fee_filter_for_profile(profile))
    if unpaid_only:
        query = query.filter(FeeLedger.status != "confirmed")
    return query.order_by(FeeLedger.created_at.desc())


def profile_for_fee(record):
    """The child (StudentProfile) a fee row is for, or None."""
    from app.models.course import Batch
    from app.models.student import StudentProfile

    if record.student_profile_id:
        return db.session.get(StudentProfile, record.student_profile_id)
    if not record.student_id:
        return None
    return (
        StudentProfile.query.join(Batch, StudentProfile.batch_id == Batch.id)
        .filter(
            StudentProfile.student_user_id == record.student_id,
            Batch.course_class_id == record.class_id,
        )
        .first()
    )


def profile_for_enrollment(enrollment):
    """The child (StudentProfile) behind an approved class enrollment, or None."""
    from app.models.course import Batch
    from app.models.student import StudentProfile

    return (
        StudentProfile.query.join(Batch, StudentProfile.batch_id == Batch.id)
        .filter(
            StudentProfile.student_user_id == enrollment.student_id,
            Batch.course_class_id == enrollment.class_id,
        )
        .first()
    )


def user_can_see_fee(user, record) -> bool:
    """True when ``user`` may see or pay this fee row."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_superadmin", False):
        return True
    course = record.course
    if course and str(course.user_id) == str(user.id):
        return True
    profile = profile_for_fee(record)
    if profile is not None:
        if profile.parent_id and str(profile.parent_id) == str(user.id):
            return True
        if profile.student_user_id and str(profile.student_user_id) == str(user.id):
            return True
        return False
    # A row with no child attached: only the account it was made for.
    return bool(record.student_id) and str(record.student_id) == str(user.id)


def upi_for_course(course):
    """(upi_id, payee_name) for a class's fees, or (None, None).

    The institute's UPI ID wins when the class belongs to an institute that set
    one; otherwise the tutor's own (plan A3 and A8). Never a made-up address.
    """
    tutor = getattr(course, "tutor", None) if course else None
    institute = getattr(course, "institute", None) if course else None
    if institute is None and tutor is not None:
        institute = getattr(tutor, "primary_institute", None)
    if institute is not None and getattr(institute, "upi_id", None):
        return institute.upi_id, institute.name or "The Tutor Track"
    if tutor is not None and getattr(tutor, "upi_id", None):
        return tutor.upi_id, tutor.display_name or tutor.username
    return None, None


def month_sort_key(month_year):
    """Sort key for "September 2026"-style labels, by real date (plan A8).

    Labels that don't parse sort first so real months stay in order.
    """
    if not month_year:
        return datetime.date.min
    text = str(month_year).strip()
    for fmt in ("%B %Y", "%b %Y", "%Y-%m"):
        try:
            return datetime.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return datetime.date.min


def format_rupees(amount) -> str:
    """₹1,500 style text for a whole-rupee amount."""
    try:
        value = float(amount or 0)
    except (TypeError, ValueError):
        value = 0.0
    if value.is_integer():
        return f"{int(value):,}"
    return f"{value:,.2f}"
