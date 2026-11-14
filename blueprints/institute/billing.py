"""Institute billing management routes."""

from flask import render_template
from flask_login import login_required, current_user

from app.extensions import db
from app.models import Institute
from app.decorators import institute_admin_required
from . import bp


@bp.route('/billing', methods=['GET'])
@login_required
@institute_admin_required
def billing():
    inst_id = current_user.primary_institute_id
    institute = db.session.get(Institute, inst_id)

    # Derive tier metadata directly from canonical PLAN_CONFIG
    from app.plan_limits import PLAN_CONFIG

    plans_info = {}
    for plan_key in ['starter', 'pro_lite', 'center', 'institute', 'enterprise']:
        cfg = PLAN_CONFIG.get(plan_key)
        if not cfg:
            continue
        courses_str = f"Up to {cfg['max_courses']} courses" if cfg['max_courses'] else "Unlimited courses"
        students_str = f"{cfg['max_students']} students" if cfg['max_students'] else "unlimited students"
        credits_str = f"{cfg['ai_credits_monthly']} AI credits/mo" if cfg['ai_credits_monthly'] else "customized AI limits"
        
        if cfg['price_inr'] == 0 and plan_key == 'starter':
            price_str = 'Free'
        elif plan_key == 'enterprise':
            price_str = 'Custom Pricing'
        else:
            price_str = f"{cfg['price_display']}{cfg['period_display']}"

        plans_info[plan_key] = {
            'name': cfg['display_name'],
            'limit_desc': f"{courses_str}, {students_str}, {credits_str}",
            'price': price_str,
        }

    current_key = institute.subscription_plan or 'starter'
    if current_key == 'pro':
        current_key = 'pro_lite'

    current_plan_details = plans_info.get(current_key, {
        'name': current_key.title() if current_key else 'Unknown',
        'limit_desc': 'Standard limits apply',
        'price': 'N/A'
    })

    return render_template(
        'institute/billing.html',
        institute=institute,
        current_plan_details=current_plan_details,
        plans_info=plans_info
    )
