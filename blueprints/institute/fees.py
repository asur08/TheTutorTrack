"""Institute-level fee aggregation route."""

from flask import render_template
from flask_login import login_required, current_user

from app.extensions import db
from app.models import Institute, FeeLedger, InstituteTeacher
from app.decorators import institute_admin_required
from . import bp


@bp.route('/fees', methods=['GET'])
@login_required
@institute_admin_required
def fees():
    """Aggregate fee view across all institute students."""
    inst_id = current_user.primary_institute_id
    institute = db.session.get(Institute, inst_id)

    # All fee ledger entries scoped to institute
    all_fees = FeeLedger.query.filter_by(institute_id=inst_id).order_by(
        FeeLedger.month_year.desc()
    ).all()

    total_due = sum(f.amount_due for f in all_fees)
    total_confirmed = sum(f.amount_due for f in all_fees if f.status == 'confirmed')
    total_unpaid = sum(f.amount_due for f in all_fees if f.status == 'unpaid')
    total_claimed = sum(f.amount_due for f in all_fees if f.status == 'claimed_paid')
    collection_pct = round((total_confirmed / total_due) * 100) if total_due > 0 else 0

    # Group by month
    from collections import defaultdict
    by_month = defaultdict(lambda: {'confirmed': 0, 'unpaid': 0, 'claimed_paid': 0, 'entries': []})
    for f in all_fees:
        by_month[f.month_year]['entries'].append(f)
        by_month[f.month_year][f.status] += f.amount_due

    months = sorted(by_month.items(), reverse=True)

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
    )
