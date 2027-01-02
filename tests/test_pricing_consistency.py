"""Unit and integration tests verifying pricing consistency across all pages."""

import datetime
from app.plan_limits import (
    PLAN_CONFIG,
    ADDON_CONFIG,
    get_public_individual_plans,
    get_public_institution_plans,
    get_pricing_tiers_for_refund,
)
from app.helpers import calculate_teacher_bill
from app.models.user import User


def test_pricing_config_integrity():
    """Verify that PLAN_CONFIG has all required canonical fields and values."""
    required_keys = ['starter', 'pro_lite', 'pro', 'pro_whatsapp', 'center', 'institute', 'enterprise']
    for key in required_keys:
        assert key in PLAN_CONFIG, f"Missing key {key} in PLAN_CONFIG"
        cfg = PLAN_CONFIG[key]
        assert 'display_name' in cfg
        assert 'price_inr' in cfg
        assert 'price_display' in cfg
        assert 'period_display' in cfg
        assert 'trial_days' not in cfg  # the free time lives in app/free_period.py

    # Canonical prices
    assert PLAN_CONFIG['starter']['price_inr'] == 0
    assert PLAN_CONFIG['pro_lite']['price_inr'] == 599
    assert PLAN_CONFIG['pro']['price_inr'] == 599
    assert PLAN_CONFIG['pro_whatsapp']['price_inr'] == 999
    assert PLAN_CONFIG['center']['price_inr'] == 4999
    assert PLAN_CONFIG['institute']['price_inr'] == 2000

    # Addons integrity
    assert len(ADDON_CONFIG) == 5
    assert ADDON_CONFIG[0]['price_inr'] == 149
    assert ADDON_CONFIG[1]['price_inr'] == 199
    assert ADDON_CONFIG[2]['price_inr'] == 99
    assert ADDON_CONFIG[3]['price_inr'] == 299
    assert ADDON_CONFIG[4]['price_inr'] == 249

    # Helpers
    assert len(get_public_individual_plans()) == 3
    assert len(get_public_institution_plans()) == 0
    assert len(get_pricing_tiers_for_refund()) == 2


def test_public_pricing_pages_consistency(client):
    """Verify that /pricing, /refund, and /terms display identical, consistent prices."""
    from app.free_period import free_offer
    # 1. Main Pricing Page
    resp_pricing = client.get('/pricing')
    assert resp_pricing.status_code == 200
    pricing_html = resp_pricing.get_data(as_text=True)
    assert '₹599' in pricing_html
    assert '₹999' in pricing_html
    assert '₹4,999' not in pricing_html
    assert '₹2,000' not in pricing_html
    assert '₹149' in pricing_html
    assert free_offer()['badge'] in pricing_html
    assert '30-day free trial' not in pricing_html.lower()

    # 2. Refund & Cancellation Policy Page
    resp_refund = client.get('/refund')
    assert resp_refund.status_code == 200
    refund_html = resp_refund.get_data(as_text=True)
    assert '30-Day Free Trial' not in refund_html
    assert 'Each account gets one free period' in refund_html
    assert '14-Day Free Trial' not in refund_html
    assert '₹599' in refund_html
    assert '₹999' in refund_html
    assert '₹4,999' not in refund_html
    assert '₹499' not in refund_html
    assert '₹1,499' not in refund_html
    assert '₹2,999' not in refund_html

    # 3. Terms of Service Page
    resp_terms = client.get('/terms')
    assert resp_terms.status_code == 200
    terms_html = resp_terms.get_data(as_text=True)
    assert 'free for one month from the day they join' in terms_html
    assert '14-day free trial' not in terms_html


def test_authenticated_pricing_and_billing(client, db):
    """Verify /app/pricing and /billing reflect canonical plan prices."""
    from werkzeug.security import generate_password_hash

    teacher = User.query.filter_by(username='pricing_test_teacher@test.com').first()
    if not teacher:
        teacher = User(
            username='pricing_test_teacher@test.com',
            password_hash=generate_password_hash('pass1234'),
            role='teacher',
            is_verified=True,
            is_approved=True,
            has_completed_profile_onboarding=True,
            plan_type='pro_lite',
            trial_ends_at=datetime.datetime.utcnow() + datetime.timedelta(days=20),
        )
        db.session.add(teacher)
        db.session.commit()

    with client.session_transaction() as sess:
        sess['_user_id'] = str(teacher.id)

    # In-app pricing
    resp_app_pricing = client.get('/app/pricing')
    assert resp_app_pricing.status_code == 200
    app_html = resp_app_pricing.get_data(as_text=True)
    assert '₹599' in app_html
    assert '₹999' in app_html
    assert '₹4,999' not in app_html
    assert '₹2,000' not in app_html

    # Billing page
    resp_billing = client.get('/billing')
    assert resp_billing.status_code == 200
    billing_html = resp_billing.get_data(as_text=True)
    assert '₹75 / student' not in billing_html
    assert 'Pro Lite' in billing_html
    assert '₹599/mo' in billing_html


def test_calculate_teacher_bill_uses_plan_pricing(db):
    """Test calculate_teacher_bill returns flat plan price, ₹0 when trial active."""
    from werkzeug.security import generate_password_hash

    # Teacher with active trial
    t_trial = User(
        username='bill_trial@test.com',
        password_hash=generate_password_hash('pass1234'),
        role='teacher',
        is_verified=True,
        is_approved=True,
        plan_type='pro_lite',
        trial_ends_at=datetime.datetime.utcnow() + datetime.timedelta(days=15),
    )
    db.session.add(t_trial)
    db.session.commit()

    bill = calculate_teacher_bill(t_trial)
    assert bill['plan_name'] == 'Pro Lite'
    assert bill['plan_price'] == 599
    assert bill['total_due'] == 0  # No charge during trial

    # Teacher with expired trial on pro_whatsapp
    t_paid = User(
        username='bill_paid@test.com',
        password_hash=generate_password_hash('pass1234'),
        role='teacher',
        is_verified=True,
        is_approved=True,
        plan_type='pro_whatsapp',
        trial_ends_at=datetime.datetime.utcnow() - datetime.timedelta(days=5),
    )
    db.session.add(t_paid)
    db.session.commit()

    bill_paid = calculate_teacher_bill(t_paid)
    assert bill_paid['plan_name'] == 'Pro WhatsApp'
    assert bill_paid['plan_price'] == 999
    assert bill_paid['total_due'] == 999
