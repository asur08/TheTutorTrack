"""Institute-level fee aggregation route."""

from flask import render_template
from flask_login import login_required, current_user

from app.services.fee_lookup import month_sort_key
from app.extensions import db
from app.models import Institute, FeeLedger
from app.decorators import institute_admin_required
from . import bp

MONTHS_PER_PAGE = 6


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

    # By real date, not alphabetically (plan A8).
    all_months = sorted(by_month, key=month_sort_key, reverse=True)
    page = max(request.args.get('page', 1, type=int) or 1, 1)
    page_count = max((len(all_months) + MONTHS_PER_PAGE - 1) // MONTHS_PER_PAGE, 1)
    page = min(page, page_count)
    page_months = all_months[(page - 1) * MONTHS_PER_PAGE: page * MONTHS_PER_PAGE]

    if page_months:
        entries = (
            FeeLedger.query
            .options(selectinload(FeeLedger.student_profile), selectinload(FeeLedger.student_user))
            .filter(FeeLedger.institute_id == inst_id, FeeLedger.month_year.in_(page_months))
            .order_by(FeeLedger.id)
            .all()
        )
        for f in entries:
            by_month[f.month_year]['entries'].append(f)

    months = [(m, by_month[m]) for m in page_months]

    summary = {
        'total_due': f"₹{total_due:,.0f}",
        'total_confirmed': f"₹{total_confirmed:,.0f}",
        'total_unpaid': f"₹{total_unpaid:,.0f}",
        'total_claimed': f"₹{total_claimed:,.0f}",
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
