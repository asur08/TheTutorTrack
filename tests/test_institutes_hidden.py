"""Institutes are hidden for now (Anand, Jan 2 2027): only the three plans for
one teacher are shown and sold, and Pro Lite has 100 WhatsApp messages."""
import datetime

import pytest

from app.models import Institute, User
from app.plan_limits import activate_plan, get_plan_config
from app.services import InstituteService
from blueprints import payment
from services.whatsapp_quota_service import get_user_whatsapp_status


def _teacher(db, name, plan="starter", **extra):
    user = User(username=f"{name}@example.com", password_hash="x", role="teacher", is_verified=True,
                is_approved=True, has_completed_profile_onboarding=True, plan_type=plan, **extra)
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)


@pytest.mark.parametrize("path", ["/", "/pricing", "/login", "/login?tab=institute", "/signup?role=teacher&type=institute",
                                  "/terms", "/refund", "/contact"])
def test_public_pages_do_not_offer_institutes(client, path):
    html = client.get(path, follow_redirects=True).get_data(as_text=True)
    for word in ("Coaching Center", "Institutions", "Enterprise<", "₹4,999", "₹2,000", "Register Institute",
                 "tab=institute", "type=institute", "See institute plans", 'id="tab-institute"', 'id="form-institute"',
                 'id="join_code"', 'id="grid-institution"'):
        assert word not in html, f"{word} on {path}"


def test_pricing_shows_the_three_plans_and_pro_lite_messages(client):
    html = client.get("/pricing").get_data(as_text=True)
    for word in ("Starter", "Pro Lite", "Pro WhatsApp", "100 WhatsApp Alerts / mo", "500 WhatsApp Alerts / mo"):
        assert word in html


def test_app_pages_do_not_offer_institutes(client, db):
    _login(client, _teacher(db, "app"))
    for path in ("/app/pricing?plan=center", "/settings", "/billing"):
        html = client.get(path).get_data(as_text=True)
        for word in ("Coaching Center", "Institutions", "Join Institute", "subscribe('center');\n    }, 500"):
            assert word not in html, f"{word} on {path}"
    assert "100 WhatsApp Alerts / mo" in client.get("/app/pricing").get_data(as_text=True)


@pytest.mark.parametrize("plan", ["center", "institute", "enterprise"])
def test_multi_teacher_plans_cannot_be_bought(app, client, db, monkeypatch, plan):
    teacher = _teacher(db, "buyer")
    monkeypatch.setattr(payment, "_authed_user", lambda: teacher)
    with app.test_request_context(), pytest.raises(payment.OrderRejected):
        payment._price_order({"notes": {"payment_type": "plan_upgrade", "plan_type": plan}})
    _login(client, teacher)
    assert client.post("/api/create-order", json={"notes": {"payment_type": "plan_upgrade", "plan_type": plan}}).status_code == 400
    assert client.post("/payment/api/create-subscription", json={"plan_type": plan}).status_code == 400


def test_solo_plans_can_still_be_bought(app, db, monkeypatch):
    teacher = _teacher(db, "solo")
    teacher.is_trial = False  # the free time is over
    monkeypatch.setattr(payment, "_authed_user", lambda: teacher)
    for plan, paise in (("pro_lite", 59900), ("pro_whatsapp", 99900)):
        assert payment._price_order({"notes": {"payment_type": "plan_upgrade", "plan_type": plan}})[0] == paise


def test_institute_pages_send_you_home(client, db):
    owner = _teacher(db, "owner", plan="pro_lite")
    InstituteService.create_institute("Old Centre", owner.id)
    _login(client, owner)
    for path in ("/institute/dashboard", "/institute/create", "/institute/join-code"):
        resp = client.get(path)
        assert resp.status_code == 302 and resp.location.endswith("/dashboard"), path


def test_typing_a_centre_name_only_saves_the_name(client, db):
    teacher = _teacher(db, "named")
    teacher.has_completed_profile_onboarding = False
    db.session.commit()
    _login(client, teacher)
    client.post("/teacher/onboarding", data={"display_name": "Meera", "institute_name": "Meera Tuitions"})
    db.session.refresh(teacher)
    assert teacher.has_completed_profile_onboarding
    assert teacher.institute_name == "Meera Tuitions"
    assert Institute.query.count() == 0 and teacher.primary_institute_id is None


def test_free_institute_does_not_cut_a_paid_teachers_limits(db):
    teacher = _teacher(db, "paid", is_trial=False)
    InstituteService.create_institute("Typed Name", teacher.id)
    activate_plan(teacher, "pro_whatsapp")
    db.session.commit()
    assert get_plan_config(teacher)["max_students"] == 100
    assert get_user_whatsapp_status(teacher)["base_quota"] == 500


def test_free_institute_does_not_lift_the_trial_message_cap(db):
    teacher = _teacher(db, "trial", plan="pro_whatsapp", is_trial=True,
                       trial_ends_at=datetime.datetime.utcnow() + datetime.timedelta(days=20))
    InstituteService.create_institute("Typed Name", teacher.id)
    assert get_user_whatsapp_status(teacher)["base_quota"] == 100


@pytest.mark.parametrize("plan", ["pro_lite", "pro"])
def test_pro_lite_has_100_messages_a_month(db, plan):
    teacher = _teacher(db, "lite", plan=plan, is_trial=False)
    assert get_user_whatsapp_status(teacher)["base_quota"] == 100


@pytest.mark.usefixtures("institutes_on")
def test_switching_institutes_on_brings_everything_back(client):
    pricing = client.get("/pricing").get_data(as_text=True)
    assert "Coaching Center" in pricing and 'id="grid-institution"' in pricing and "₹2,000" in pricing
    assert 'id="form-institute"' in client.get("/login").get_data(as_text=True)
    assert "Register Institute" in client.get("/signup?role=teacher&type=institute").get_data(as_text=True)
    assert "See institute plans" in client.get("/").get_data(as_text=True)
