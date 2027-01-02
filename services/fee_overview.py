"""Everything the teacher's fee page shows: who owes, what is waiting, what came in."""
from __future__ import annotations

import datetime

from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models.course import CourseClass
from app.models.finance import FeeLedger
from app.models.student import StudentProfile
from app.services.data_scoping_service import DataScopingService
from app.utils import IST, current_fee_month, fee_month_key, ist_today
from services.class_fee_service import fees_by_child, month_list, receipt_chat_link, reminder_chat_link
from services.family_access import last_ten_digits, receipt_link

PAID_SHOWN = 30


def _age(fee) -> datetime.date:
    """When this fee started to be owed, for "oldest first"."""
    month = fee_month_key(fee.month_year)
    if month != datetime.date.min:
        return month
    return fee.due_date or (fee.created_at.date() if fee.created_at else month)


def _month_start_utc() -> datetime.datetime:
    first = datetime.datetime.combine(ist_today().replace(day=1), datetime.time())
    return IST.localize(first).astimezone(datetime.UTC).replace(tzinfo=None)


def fee_overview(user) -> dict:
    courses = DataScopingService.scope_courses(user).options(
        joinedload(CourseClass.tutor), joinedload(CourseClass.institute), joinedload(CourseClass.batches),
    ).all()
    by_id = {c.id: c for c in courses}
    children, owner = {}, {}

    fees = FeeLedger.query.filter(FeeLedger.class_id.in_(list(by_id)))
    open_fees = (
        fees.filter(FeeLedger.status.in_(("unpaid", "claimed_paid")))
        .options(joinedload(FeeLedger.student_user)).all()
    )
    paid = (
        fees.filter(FeeLedger.status == "confirmed").options(joinedload(FeeLedger.student_user))
        .order_by(FeeLedger.paid_at.is_(None), FeeLedger.paid_at.desc(), FeeLedger.id.desc())
        .limit(PAID_SHOWN).all()
    )

    # Which child each fee belongs to, worked out per class in one go.
    batch_course = {b.id: c.id for c in courses for b in c.batches}
    in_class: dict = {}
    for sp in StudentProfile.query.filter(StudentProfile.batch_id.in_(list(batch_course))).all():
        children[sp.id] = sp
        in_class.setdefault(batch_course[sp.batch_id], []).append(sp)
    rows_in_class: dict = {}
    for fee in open_fees + paid:
        rows_in_class.setdefault(fee.class_id, []).append(fee)
    for class_id, rows in rows_in_class.items():
        for child_id, mine in fees_by_child(in_class.get(class_id, []), rows).items():
            for fee in mine:
                owner[fee.id] = children.get(child_id)

    def describe(fee) -> dict:
        child = owner.get(fee.id)
        course = by_id[fee.class_id]
        label = f"Class {course.grade_level} {course.subject}"
        if course.user_id != user.id and course.tutor:
            label += f" · {course.tutor.display_name or course.tutor.username}"
        return {"fee": fee, "child": child, "name": child.name if child else fee.payer_name, "class_label": label}

    owing: dict = {}
    for fee in sorted((f for f in open_fees if f.status == "unpaid"), key=lambda f: (_age(f), f.id)):
        child = owner.get(fee.id)
        key = (fee.class_id, f"child{child.id}" if child else f"account{fee.student_id or fee.id}")
        row = owing.setdefault(key, {**describe(fee), "fees": [], "since": _age(fee)})
        row["fees"].append(fee)
    owing_rows = sorted(owing.values(), key=lambda r: (r["since"], r["name"].lower()))
    families = set()
    for row in owing_rows:
        child, rows = row["child"], row["fees"]
        row["total"] = sum(f.amount_due or 0 for f in rows)
        row["months"] = month_list(rows)
        row["late"] = any(f.is_late for f in rows)
        row["wa_url"] = reminder_chat_link(child, by_id[rows[0].class_id], rows)
        # Brothers and sisters are one family: same parent phone or account.
        phone = last_ten_digits(child.parent_phone) if child else ""
        families.add(phone or (f"parent{child.parent_id}" if child and child.parent_id else _row_key(row)))

    claims = [describe(f) for f in sorted(
        (f for f in open_fees if f.status == "claimed_paid"), key=lambda f: (_age(f), f.id))]

    paid_rows = []
    for fee in paid:
        row = describe(fee)
        row["receipt_url"] = receipt_link(row["child"], fee) if row["child"] else None
        row["wa_url"] = receipt_chat_link(row["child"], fee)
        paid_rows.append(row)

    # Older confirmations have no paid date; count those by the fee's month.
    collected = (
        db.session.query(db.func.sum(FeeLedger.amount_due))
        .filter(
            FeeLedger.class_id.in_(list(by_id)), FeeLedger.status == "confirmed",
            db.or_(
                FeeLedger.paid_at >= _month_start_utc(),
                db.and_(FeeLedger.paid_at.is_(None), FeeLedger.month_year == current_fee_month()),
            ),
        ).scalar()
    ) or 0

    return {
        "courses": courses,
        "current_month": current_fee_month(),
        "total_owed": sum(r["total"] for r in owing_rows),
        "family_count": len(families),
        "waiting_total": sum(c["fee"].amount_due or 0 for c in claims),
        "collected": collected,
        "claims": claims,
        "owing": owing_rows,
        "paid": paid_rows,
        "paid_limit": PAID_SHOWN,
        "missing_upi": [c for c in courses if not FeeLedger.payee_for(c)[1]],
        "payees": {c.id: FeeLedger.payee_for(c) for c in courses},
    }


def _row_key(row) -> str:
    return f"child{row['child'].id}" if row["child"] else f"account{row['fee'].student_id or row['fee'].id}"
