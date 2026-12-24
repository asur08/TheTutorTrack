"""Institute-level fee aggregation route."""

from flask import render_template
from flask_login import login_required, current_user

from app.extensions import db
from app.models import CourseClass, Institute, FeeLedger
from app.decorators import institute_admin_required
from app.utils import fee_month_key
from services.class_fee_service import rupees
from . import bp

MONTHS_PER_PAGE = 6


def _by_teacher(entries):
    """One month's fees as [teacher with subtotals and their classes], by name."""
    teachers = {}
    for fee in entries:
        course = fee.course
        tutor = course.tutor if course else None
        name = (tutor.display_name or tutor.username) if tutor else 'No teacher'
        row = teachers.setdefault(course.user_id if course else None, {
            'name': name, 'confirmed': 0, 'unpaid': 0, 'claimed_paid': 0, 'classes': {},
        })
        if fee.status in ('confirmed', 'unpaid', 'claimed_paid'):
            row[fee.status] += fee.amount_due or 0
        row['classes'].setdefault(fee.class_id, {'label': fee.class_label, 'entries': []})['entries'].append(fee)
    for row in teachers.values():
        row['classes'] = sorted(row['classes'].values(), key=lambda c: c['label'])
        for c in row['classes']:
            c['entries'].sort(key=lambda f: (f.status != 'unpaid', f.payer_name.lower()))
    return sorted(teachers.values(), key=lambda t: t['name'].lower())


@bp.route('/fees', methods=['GET'])
@login_required
@institute_admin_required
def fees():
    """Aggregate fee view across all institute students."""
    inst_id = current_user.primary_institute_id
    institute = db.session.get(Institute, inst_id)

    # Totals are summed by the database; the list shows a few months per
    # page instead of every fee row the institute ever had (audit point 14).
    from collections import defaultdict
    from flask import request
    from sqlalchemy.orm import selectinload

    rows = (
        db.session.query(FeeLedger.month_year, FeeLedger.status, db.func.sum(FeeLedger.amount_due))
        .filter(FeeLedger.institute_id == inst_id)
        .group_by(FeeLedger.month_year, FeeLedger.status)
        .all()
    )
    by_month = defaultdict(lambda: {'confirmed': 0, 'unpaid': 0, 'claimed_paid': 0, 'entries': []})
    totals = defaultdict(int)
    for month_year, status, amount in rows:
        amount = amount or 0
        totals[status] += amount
        if status in ('confirmed', 'unpaid', 'claimed_paid'):
            by_month[month_year][status] += amount
        else:
            by_month[month_year]  # make sure the month is listed

    total_due = sum(totals.values())
    total_confirmed = totals.get('confirmed', 0)
    total_unpaid = totals.get('unpaid', 0)
    total_claimed = totals.get('claimed_paid', 0)
    collection_pct = round((total_confirmed / total_due) * 100) if total_due > 0 else 0

    all_months = sorted(by_month, key=lambda m: (fee_month_key(m), m or ""), reverse=True)
    page = max(request.args.get('page', 1, type=int) or 1, 1)
    page_count = max((len(all_months) + MONTHS_PER_PAGE - 1) // MONTHS_PER_PAGE, 1)
    page = min(page, page_count)
    page_months = all_months[(page - 1) * MONTHS_PER_PAGE: page * MONTHS_PER_PAGE]

    if page_months:
        entries = (
            FeeLedger.query
            .options(
                selectinload(FeeLedger.student_profile), selectinload(FeeLedger.student_user),
                selectinload(FeeLedger.course).selectinload(CourseClass.tutor),
            )
            .filter(FeeLedger.institute_id == inst_id, FeeLedger.month_year.in_(page_months))
            .order_by(FeeLedger.id)
            .all()
        )
        for f in entries:
            by_month[f.month_year]['entries'].append(f)

    for m in page_months:
        by_month[m]['teachers'] = _by_teacher(by_month[m]['entries'])
    months = [(m, by_month[m]) for m in page_months]

    summary = {
        'total_due': rupees(total_due),
        'total_confirmed': rupees(total_confirmed),
        'total_unpaid': rupees(total_unpaid),
        'total_claimed': rupees(total_claimed),
        'collection_pct': collection_pct,
    }

    return render_template(
        'institute/fees.html',
        institute=institute,
        summary=summary,
        months=months,
        page=page,
        page_count=page_count,
    )
