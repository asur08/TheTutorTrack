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

    # Basic metadata regarding pricing tiers for the UI
    plans_info = {
        'starter': {
            'name': 'Starter Plan',
            'limit_desc': 'Up to 1 course, 5 students, 50 AI credits/mo',
            'price': 'Free'
        },
        'pro': {
            'name': 'Pro Plan',
            'limit_desc': 'Up to 5 courses, 30 students, 200 AI credits/mo',
            'price': '₹499/mo'
        },
        'center': {
            'name': 'Center Plan',
            'limit_desc': 'Up to 8 teachers, 300 students, 800 AI credits/mo',
            'price': '₹2,499/mo'
        },
        'enterprise': {
            'name': 'Enterprise Plan',
            'limit_desc': 'Unlimited teachers, students, and customized AI limits',
            'price': 'Custom Pricing'
        }
    }

    current_plan_details = plans_info.get(institute.subscription_plan, {
        'name': institute.subscription_plan.title() if institute.subscription_plan else 'Unknown',
        'limit_desc': 'Standard limits apply',
        'price': 'N/A'
    })

    return render_template(
        'institute/billing.html',
        institute=institute,
        current_plan_details=current_plan_details,
        plans_info=plans_info
    )
