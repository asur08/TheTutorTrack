"""Regression tests for the low findings of the Dec 2026 security audit."""

import datetime
import pathlib
from unittest.mock import MagicMock, patch

import pytest
import requests

from app.models.course import Batch
from app.models.finance import FeeLedger
from app.models.assessment import Homework, HomeworkStatus
from app.models.misc import SupportTicket
from app.models.quest import Entitlement, XpLedger
from app.models.student import StudentProfile, WhatsAppOnboardingState
from app.models.user import AuditLog, User
from app.services import InstituteService
from tests.test_security_main_problems import _child, _login, _user
from tests.test_security_remaining_fixes import centre  # noqa: F401 - a fixture

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Our web server adds the real address after whatever the visitor typed.
FAKE_IP = {"X-Forwarded-For": "6.6.6.6, 9.9.9.9", "CF-Connecting-IP": "6.6.6.6"}


# --- Records and start-up ------------------------------------------------------

def test_a_blocked_request_is_logged_with_the_real_address_and_kept_short(client, db):
    _login(client, _user(db, "t@example.com"))
    client.post("/settings/update-profile", headers=FAKE_IP, json={"is_admin": True, **{f"{i}_role" + "x" * 300: 1 for i in range(50)}})
    row = AuditLog.query.filter_by(action="mass_assignment_blocked").first()
    assert row is not None and row.ip_address != "6.6.6.6"
    assert len(row.details) <= 500


def test_no_page_trusts_an_address_the_visitor_can_type():
    for path in [*ROOT.glob("blueprints/**/*.py"), ROOT / "app/security.py"]:
        assert "X-Forwarded-For" not in path.read_text(), path


def test_scheduled_calls_work_with_form_protection_on(app, client, monkeypatch):
    monkeypatch.setenv("N8N_INTERNAL_SECRET", "t" * 40)
    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", True)
    url = "/api/n8n/plan-expiry?dry_run=1"
    assert client.post(url, headers={"X-N8N-Internal-Token": "t" * 40}).status_code == 200
    assert client.post(url, headers={"X-N8N-Internal-Token": "wrong"}).status_code == 401


def test_the_database_password_is_not_printed():
    assert "Using Database" not in (ROOT / "app/__init__.py").read_text()


def test_pages_with_a_form_are_not_kept_by_the_cdn(client):
    resp = client.get("/login")
    assert "public" not in resp.headers.get("Cache-Control", "")


# --- Bot check -------------------------------------------------------------------

@pytest.fixture()
def bot_check(app, monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    for key, value in (("TESTING", False), ("CF_TURNSTILE_SECRET_KEY", "s"), ("CF_TURNSTILE_SITE_KEY", "k")):
        monkeypatch.setitem(app.config, key, value)
    from app.services.turnstile_service import verify_turnstile
    with app.test_request_context("/login", method="POST"):
        yield verify_turnstile


@pytest.mark.parametrize("token", ["x" * 3000, "bad\u2603token"])
def test_a_malformed_bot_token_is_refused(bot_check, token):
    with patch("app.services.turnstile_service.requests.post", side_effect=UnicodeError):
        assert bot_check(token)[0] is False


@pytest.mark.parametrize("status,allowed", [(400, False), (413, False), (503, True)])
def test_only_an_outage_lets_people_past_the_bot_check(bot_check, status, allowed):
    with patch("app.services.turnstile_service.requests.post", return_value=MagicMock(status_code=status)):
        assert bot_check("token")[0] is allowed
    with patch("app.services.turnstile_service.requests.post", side_effect=requests.Timeout):
        assert bot_check("token")[0] is True


# --- Support, contact, profile ------------------------------------------------------

def test_a_support_ticket_has_a_size_limit(client, db):
    _login(client, _user(db, "t@example.com"))
    assert client.post("/submit_ticket", json={"subject": "s" * 500, "message": "m"}).status_code == 400
    assert client.post("/submit_ticket", json={"subject": "s", "message": "m" * 20000}).status_code == 400
    assert SupportTicket.query.count() == 0


@pytest.mark.parametrize("field", ["name", "role", "email"])
def test_the_contact_form_limits_every_field(client, field):
    data = {"name": "A", "role": "b", "email": "a@example.com", "message": "hi"}
    data[field] = "x" * 400 + "@example.com"
    with patch("app.send_email_async", return_value=True) as send:
        assert client.post("/api/contact", json=data).status_code == 400
    assert not send.called


def test_an_ai_insight_cannot_be_started_by_a_link(client, centre):  # noqa: F811
    _login(client, centre.one)
    assert client.get(f"/ai_insight/{centre.child.id}").status_code == 405


def test_an_email_change_link_dies_with_a_password_change(client, db):
    from blueprints import pages
    user = _user(db, "old@example.com")
    _login(client, user)
    with patch.object(pages, "send_email_async") as send:
        client.post("/settings/update-profile", json={"email": "new@example.com", "current_password": "Str0ng!Pass"})
    bodies = " ".join(str(c.args[0].body) + str(c.args[0].html) for c in send.call_args_list)
    link = "/settings/confirm-email/" + bodies.split("/settings/confirm-email/")[1].split()[0].split('"')[0]
    user.password_hash = "changed"
    user.end_all_sessions()
    db.session.commit()
    _login(client, user)
    client.get(link)
    db.session.expire_all()
    assert db.session.get(User, user.id).username == "old@example.com"


def test_saving_a_name_does_not_skip_a_students_age_check(client, db):
    student = _user(db, "kid@example.com", role="student", has_completed_profile_onboarding=False)
    _login(client, student)
    client.post("/settings/update-profile", json={"display_name": "Kid"})
    db.session.expire_all()
    assert not db.session.get(User, student.id).has_completed_profile_onboarding


def test_a_child_cannot_make_themselves_an_adult(client, db):
    kid = _user(db, "kid@example.com", role="student", age=13, parent_guardian_email="p@example.com",
                has_completed_profile_onboarding=True)
    _login(client, kid)
    client.post("/student/onboarding", data={"age": "19"})
    db.session.expire_all()
    kid = db.session.get(User, kid.id)
    assert kid.age == 13 and not kid.consent_granted


def test_a_student_cannot_give_parental_consent(client, db):
    kid = _user(db, "kid@example.com", role="student", age=13)
    _child(db, _user(db, "t@example.com"), parent_id=kid.id)
    _login(client, kid)
    assert client.post("/api/parent/grant-consent").status_code == 403


# --- Students ----------------------------------------------------------------------

def _homework(db, batch, child):
    hw = Homework(batch_id=batch.id, title="Sums", due_date=datetime.date(2027, 1, 9))
    db.session.add(hw)
    db.session.flush()
    row = HomeworkStatus(homework_id=hw.id, student_id=child.id)
    db.session.add(row)
    db.session.commit()
    return row


def test_homework_needs_a_live_login(client, centre, db):  # noqa: F811
    row = _homework(db, centre.batch, centre.child)
    with client.session_transaction() as s:
        s["student_profile_id"] = centre.child.id
    assert client.post(f"/homework/{row.id}/toggle").status_code in (302, 401)
    stranger = _user(db, "kid@example.com", role="student")
    _login(client, stranger)
    with client.session_transaction() as s:
        s["student_profile_id"] = centre.child.id
    assert client.post(f"/homework/{row.id}/toggle").status_code in (302, 401, 403)
    db.session.expire_all()
    assert not db.session.get(HomeworkStatus, row.id).is_completed


def test_wrong_pins_are_counted_on_the_claim_page(client, centre, db):  # noqa: F811
    from werkzeug.security import generate_password_hash
    centre.child.student_pin = generate_password_hash("4321")
    db.session.commit()
    code = centre.child.family_access_code
    for _ in range(5):
        client.post("/claim-student", data={"family_access_code": code, "student_pin": "0000", "confirm_pin": "0000"})
    centre.child.account_status = "pending"
    db.session.commit()
    client.post("/claim-student", data={"family_access_code": code, "student_pin": "4321", "confirm_pin": "4321"})
    db.session.expire_all()
    assert db.session.get(StudentProfile, centre.child.id).account_status == "pending"


def test_leaving_a_class_removes_every_student_login(client, centre, db):  # noqa: F811
    one = _user(db, "kid1@example.com", role="student", age=20, has_completed_profile_onboarding=True)
    two = _user(db, "kid2@example.com", role="student", age=20, has_completed_profile_onboarding=True)
    centre.child.student_user_id, centre.child.parent_id = one.id, two.id
    db.session.commit()
    _login(client, one)
    client.post("/student/exit-class")
    db.session.expire_all()
    child = db.session.get(StudentProfile, centre.child.id)
    assert child.student_user_id is None and child.parent_id is None


def test_leaving_a_class_keeps_the_parent(client, centre, db):  # noqa: F811
    kid = _user(db, "kid1@example.com", role="student", age=20, has_completed_profile_onboarding=True)
    parent = _user(db, "mum@example.com", role="parent")
    centre.child.student_user_id, centre.child.parent_id = kid.id, parent.id
    db.session.commit()
    _login(client, kid)
    client.post("/student/exit-class")
    db.session.expire_all()
    assert db.session.get(StudentProfile, centre.child.id).parent_id == parent.id


def test_deleting_a_child_deletes_the_quest_records(centre, db):  # noqa: F811
    from services.enrollment_service import _delete_profiles
    now = datetime.datetime(2027, 1, 1)
    db.session.add(Entitlement(student_profile_id=centre.child.id, product="quest_pass", status="active",
                               starts_at=now, ends_at=now))
    db.session.commit()
    _delete_profiles([centre.child.id])
    db.session.commit()
    assert Entitlement.query.count() == 0 and XpLedger.query.count() == 0


def test_a_parents_delete_request_keeps_the_fees_and_removes_the_rest(client, centre, db):  # noqa: F811
    parent = _user(db, "mum@example.com", role="parent")
    centre.child.parent_id = parent.id
    _homework(db, centre.batch, centre.child)
    db.session.add(FeeLedger(class_id=centre.course.id, student_profile_id=centre.child.id,
                             month_year="December 2026", amount_due=500, status="confirmed"))
    now = datetime.datetime(2027, 1, 1)
    db.session.add(Entitlement(student_profile_id=centre.child.id, product="quest_pass", status="active",
                               starts_at=now, ends_at=now))
    db.session.commit()
    _login(client, parent)
    from flask import url_for
    with client.application.test_request_context():
        url = url_for("student.purge_student_compliance")
    assert client.post(url, json={"student_id": centre.child.id}).status_code == 200
    db.session.expire_all()
    assert StudentProfile.query.count() == 0 and Entitlement.query.count() == 0
    assert FeeLedger.query.one().student_profile_id is None


# --- Payments ------------------------------------------------------------------------

def _subscription(user_id, status="active", **kw):
    return {"id": "sub_1", "status": status, "notes": {"user_id": user_id, "plan_type": "pro"}, **kw}


def _verify(client, sub):
    from blueprints import payment
    service = MagicMock()
    service.verify_subscription_signature.return_value = True
    service.client.subscription.fetch.return_value = sub
    with patch.object(payment, "payment_service", service), patch.object(payment, "_fire_plan_purchase_event_webhook"):
        return client.post("/payment/verify_subscription", json={
            "razorpay_payment_id": "pay_1", "razorpay_subscription_id": "sub_1", "razorpay_signature": "x"})


def test_a_subscription_goes_only_to_its_buyer(client, db):
    buyer, other = _user(db, "b@example.com"), _user(db, "o@example.com", plan_type="starter")
    _login(client, other)
    assert _verify(client, _subscription(buyer.id)).status_code == 403
    db.session.expire_all()
    assert db.session.get(User, other.id).plan_type == "starter"


def test_a_subscription_receipt_fills_the_ai_credits_once(client, db):
    buyer = _user(db, "b@example.com", plan_type="starter")
    _login(client, buyer)
    assert _verify(client, _subscription(buyer.id)).status_code == 200
    db.session.get(User, buyer.id).ai_credits = 1
    db.session.commit()
    assert _verify(client, _subscription(buyer.id)).status_code == 200
    db.session.expire_all()
    assert db.session.get(User, buyer.id).ai_credits == 1


def _webhook(client, event, entity, payment=None):
    from blueprints import payment as pay
    service = MagicMock()
    service.verify_webhook_signature.return_value = True
    payload = {"subscription": {"entity": entity}, "payment": {"entity": payment or {}}}
    with patch.object(pay, "payment_service", service), patch.object(pay, "_fire_plan_purchase_event_webhook"), \
            patch("app.services.referral_service.referral_service.process_referral_on_paid_conversion") as reward:
        client.post("/payment/razorpay-webhook", json={"event": event, "payload": payload})
    return reward


def test_a_payment_does_not_reopen_a_deleted_account(client, db):
    user = _user(db, "b@example.com", plan_type="starter", account_status="deleted")
    _webhook(client, "subscription.charged", _subscription(user.id))
    db.session.expire_all()
    user = db.session.get(User, user.id)
    assert user.account_status == "deleted" and user.plan_type == "starter"


def test_a_referral_reward_waits_for_money(client, db):
    user = _user(db, "b@example.com")
    assert not _webhook(client, "subscription.authenticated", _subscription(user.id)).called
    assert _webhook(client, "subscription.charged", _subscription(user.id), {"id": "pay_1", "amount": 100}).called


def test_a_trial_subscription_ends_if_nothing_more_arrives(client, db):
    user = _user(db, "b@example.com", paid_until=None)
    _webhook(client, "subscription.authenticated", _subscription(user.id, "authenticated", start_at=1900000000))
    db.session.expire_all()
    assert db.session.get(User, user.id).paid_until is not None


def test_a_subscription_adds_no_free_time(client, db):
    from app.services.payment_service import RazorpayService
    from blueprints import payment
    user = _user(db, "b@example.com", trial_ends_at=datetime.datetime(2026, 1, 1), is_trial=True)
    _login(client, user)
    service, razorpay = RazorpayService(), MagicMock()
    razorpay.subscription.create.return_value = {"id": "sub_1"}
    with patch.object(payment, "payment_service", service), \
            patch.object(RazorpayService, "client", razorpay):
        resp = client.post("/payment/api/create-subscription", json={"plan_type": "pro"})
    assert resp.status_code == 200
    assert "start_at" not in razorpay.subscription.create.call_args.kwargs["data"]


def test_the_referral_discount_is_for_monthly_plans(db):
    from app.services.referral_service import referral_service
    user = _user(db, "b@example.com", referral_discount_cycles_remaining=3)
    assert referral_service.get_referral_discount_amount(user, "pro", 100.0, "monthly") == (50.0, True)
    assert referral_service.get_referral_discount_amount(user, "pro", 1000.0, "annual") == (1000.0, False)


def test_a_paying_teacher_cannot_add_a_referral_later(db):
    from app.services.referral_service import referral_service
    _user(db, "r@example.com", referral_code="FRIEND1")
    paid = _user(db, "b@example.com", paid_until=datetime.datetime(2027, 6, 1))
    assert referral_service.link_teacher_referral(paid, "FRIEND1") is None


def test_two_teachers_cannot_refer_each_other(db):
    from app.services.referral_service import referral_service
    a, b = _user(db, "a@example.com", referral_code="AAA1"), _user(db, "b@example.com", referral_code="BBB1")
    assert referral_service.link_teacher_referral(b, "AAA1") is not None
    assert referral_service.link_teacher_referral(a, "BBB1") is None


def _order(user_id, **notes):
    return {"id": "order_1", "amount": 29900, "amount_paid": 29900, "status": "paid",
            "notes": {"user_id": str(user_id), **notes}}


def _fulfil(order, payment_id="pay_1"):
    from blueprints import payment
    service = MagicMock()
    service.client.order.fetch.return_value = order
    service.client.payment.fetch.return_value = {"id": payment_id, "order_id": "order_1", "amount": order["amount"],
                                                 "status": "captured"}
    with patch.object(payment, "payment_service", service), patch.object(payment, "_fire_plan_purchase_event_webhook"):
        return payment.fulfill_order("order_1", payment_id)


def test_a_credit_pack_is_added_once_even_if_two_calls_overlap(app, db):
    from blueprints import payment
    user = _user(db, "b@example.com", ai_credits=5)
    order = _order(user.id, payment_type="ai_credits_topup", credits="100")
    with app.test_request_context():
        _fulfil(order)
        with patch.object(payment, "_already_fulfilled", return_value=False):  # the second call looked too early
            _fulfil(order)
    db.session.expire_all()
    assert db.session.get(User, user.id).ai_credits == 105


def test_a_credit_pack_keeps_credits_spent_meanwhile(app, db):
    from blueprints import payment
    user = _user(db, "b@example.com", ai_credits=50)
    order = _order(user.id, payment_type="ai_credits_topup", credits="100")

    def spend(*_a):  # another request spends 10 credits after this one read the balance
        db.session.execute(db.text("UPDATE users SET ai_credits = ai_credits - 10"))
        return True
    with app.test_request_context(), patch.object(payment, "_payment_matches_order", side_effect=spend):
        assert user.ai_credits == 50
        _fulfil(order)
    db.session.expire_all()
    assert db.session.get(User, user.id).ai_credits == 140


def test_a_short_higher_plan_does_not_upgrade_a_long_cheap_one(app, db):
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    user = _user(db, "b@example.com", plan_type="pro", is_trial=False, paid_until=now + datetime.timedelta(days=300),
                 trial_ends_at=now + datetime.timedelta(days=300))
    with app.test_request_context():
        _fulfil(_order(user.id, payment_type="plan_upgrade", plan_type="center", billing_cycle="monthly"))
    db.session.expire_all()
    from services.plan_expiry import _effective_end
    left = _effective_end(db.session.get(User, user.id)) - now
    assert datetime.timedelta(days=29) < left < datetime.timedelta(days=299)


def test_a_full_refund_takes_back_what_was_bought(app, client, db):
    from blueprints import payment as pay
    user = _user(db, "b@example.com", plan_type="starter")
    order = _order(user.id, payment_type="plan_upgrade", plan_type="pro", billing_cycle="monthly")
    with app.test_request_context():
        _fulfil(order)
    service = MagicMock()
    service.verify_webhook_signature.return_value = True
    service.client.order.fetch.return_value = order

    def refund(status):
        with patch.object(pay, "payment_service", service):
            client.post("/payment/razorpay-webhook", json={"event": "refund.processed", "payload": {
                "payment": {"entity": {"id": "pay_1", "order_id": "order_1", "refund_status": status}}}})
        db.session.expire_all()
        return db.session.get(User, user.id).plan_type
    assert refund("partial") == "pro"
    assert refund("full") == "starter"


def test_a_refunded_fee_is_open_again(app, client, centre, db):  # noqa: F811
    from blueprints import payment as pay
    fee = FeeLedger(class_id=centre.course.id, student_profile_id=centre.child.id, month_year="December 2026",
                    amount_due=299, status="unpaid")
    db.session.add(fee)
    db.session.commit()
    order = _order(centre.one.id, payment_type="student_fee", item_id=str(fee.id))
    with app.test_request_context(), patch.object(pay, "_fire_fee_event_webhook"):
        _fulfil(order)
    assert db.session.get(FeeLedger, fee.id).status == "confirmed"
    service = MagicMock()
    service.verify_webhook_signature.return_value = True
    service.client.order.fetch.return_value = order
    with patch.object(pay, "payment_service", service):
        client.post("/payment/razorpay-webhook", json={"event": "refund.processed", "payload": {
            "payment": {"entity": {"id": "pay_1", "order_id": "order_1", "refund_status": "full"}}}})
    db.session.expire_all()
    assert db.session.get(FeeLedger, fee.id).status == "unpaid"


# --- Teachers who left or are blocked ---------------------------------------------------

def test_a_blocked_teacher_gets_no_scheduled_mail(centre, db):  # noqa: F811
    from blueprints.n8n_internal import _teacher_email
    assert _teacher_email(centre.course) == "one@example.com"
    centre.one.is_suspended = True
    db.session.commit()
    assert _teacher_email(centre.course) == ""


def test_parents_are_not_asked_to_pay_a_blocked_teacher(db):
    teacher = _user(db, "t@example.com", upi_id="t@upi")
    course, _, _ = _child(db, teacher)
    assert FeeLedger.payee_for(course)[1] == "t@upi"
    teacher.is_suspended = True
    db.session.commit()
    assert FeeLedger.payee_for(course)[1] is None


def test_an_invitation_ends_with_the_person_who_sent_it(centre, db):  # noqa: F811
    from app.models.institute import InstituteInvitation, InstituteTeacher
    InstituteTeacher.query.filter_by(user_id=centre.two.id).update({"role": "coordinator"})
    guest = _user(db, "guest@example.com")
    inv = InstituteService.invite_teacher(centre.inst.id, "guest@example.com", "coordinator", centre.two.id)
    token = inv.token
    InstituteTeacher.query.filter_by(user_id=centre.two.id).update({"role": "instructor"})
    db.session.commit()
    assert InstituteService.accept_invitation(token, guest.id)[0] is False

    InstituteService.invite_teacher(centre.inst.id, "other@example.com", "instructor", centre.two.id)
    InstituteService.remove_teacher(centre.inst.id, centre.two.id)
    assert InstituteInvitation.query.filter_by(email="other@example.com").count() == 0


def test_the_owners_invitation_still_works(centre, db):  # noqa: F811
    guest = _user(db, "guest@example.com")
    inv = InstituteService.invite_teacher(centre.inst.id, "guest@example.com", "instructor", centre.owner.id)
    assert InstituteService.accept_invitation(inv.token, guest.id)[0] is True


def test_admin_rights_count_only_for_the_teachers_own_institute(client, centre, db):  # noqa: F811
    other = InstituteService.create_institute("Other", _user(db, "x@example.com").id)
    centre.two.institute_admin_of = other.id  # left behind by a race
    db.session.commit()
    _login(client, centre.two)
    assert client.get("/institute/teachers").status_code in (302, 403)


# --- WhatsApp -----------------------------------------------------------------------------

def _inbound(text, number="+919876543210"):
    from blueprints import whatsapp_api as wa
    replies = []
    with patch.object(wa, "_reply_whatsapp", side_effect=lambda to, msg, *a, **k: replies.append(msg)), \
            patch.object(wa, "_send_concierge_menu", side_effect=lambda *a, **k: replies.append("MENU")), \
            patch.object(wa, "_send_with_menu_button", side_effect=lambda **k: replies.append(k["body_text"])), \
            patch("services.family_access.send_child_link_email"):
        wa._handle_inbound_message(number, text)
    return " ".join(replies)


@pytest.mark.parametrize("parent,known", [
    ({"phone_verified": True}, True), ({"phone_verified": False}, False),
    ({"phone_verified": True, "account_status": "deleted"}, False)])
def test_the_chat_answers_only_a_proved_number_of_a_live_account(app, centre, db, parent, known):  # noqa: F811
    mum = _user(db, "mum@example.com", role="parent", phone_number="+919811112222", **parent)
    centre.child.parent_id, centre.child.parent_phone = mum.id, None
    db.session.commit()
    with app.test_request_context():
        reply = _inbound("menu", "+919811112222")
    assert ("could not find" not in reply) is known


def _waiting(db, centre, **kw):  # noqa: F811
    db.session.add(WhatsAppOnboardingState(phone_number="+919811112222", teacher_id=centre.one.id,
                                           batch_id=centre.batch.id, step="AWAITING_PARENT_EMAIL",
                                           student_name="New Child", **kw))
    db.session.commit()


def test_the_chat_keeps_to_the_plans_student_limit(app, centre, db):  # noqa: F811
    _waiting(db, centre)
    with app.test_request_context(), patch("app.plan_limits.can_add_student", return_value=(False, "full")):
        _inbound("mum@example.com", "+919811112222")
    assert StudentProfile.query.filter_by(name="New Child").count() == 0


def test_a_removed_teachers_chat_invite_stops_working(app, centre, db):  # noqa: F811
    _waiting(db, centre)
    InstituteService.remove_teacher(centre.inst.id, centre.one.id)
    with app.test_request_context():
        _inbound("mum@example.com", "+919811112222")
    assert StudentProfile.query.filter_by(name="New Child").count() == 0


def test_an_old_chat_invite_stops_working(app, centre, db):  # noqa: F811
    _waiting(db, centre)
    WhatsAppOnboardingState.query.update({"updated_at": datetime.datetime(2026, 1, 1)})
    db.session.commit()
    with app.test_request_context():
        _inbound("mum@example.com", "+919811112222")
    assert StudentProfile.query.filter_by(name="New Child").count() == 0


def test_an_invite_that_is_current_still_adds_the_child(app, centre, db):  # noqa: F811
    _waiting(db, centre)
    with app.test_request_context():
        _inbound("mum@example.com", "+919811112222")
    assert StudentProfile.query.filter_by(name="New Child").count() == 1


def test_an_access_link_is_not_sent_without_messages_left(client, centre, db):  # noqa: F811
    from blueprints import whatsapp_api as wa
    _login(client, centre.one)
    from flask import url_for
    with client.application.test_request_context():
        url = url_for("whatsapp_api.send_student_access_link")
    with patch.object(wa, "whatsapp_service", MagicMock()) as service, \
            patch("services.whatsapp_quota_service.get_user_whatsapp_status", return_value={"can_send": False, "plan_id": "pro", "usage_count": 9, "extra_credits": 0}):
        service.clean_phone.return_value = "919876543210"
        resp = client.post(url, json={"student_id": centre.child.id, "phone_number": "+919876543210"})
    assert resp.status_code == 200 and resp.get_json()["wa_url"]
    assert not service.send_parent_class_invite.called


def test_a_very_long_reply_is_not_an_error():
    from app.services.whatsapp_service import whatsapp_service
    assert whatsapp_service.send_with_menu_button("+919876543210", "x" * 5000) is False


# --- Files, limits, automation ----------------------------------------------------------------

def test_homework_cannot_point_at_an_internal_file(client, centre, db):  # noqa: F811
    _login(client, centre.one)
    for url in ("/uploads/homework/other.pdf", "https://thetutortrack.com/uploads/homework/other.pdf",
                "https://evil.example/uploads/homework/other.pdf", "javascript:alert(1)"):
        client.post(f"/batch/{centre.batch.id}/create_homework",
                    data={"title": "A", "due_date": "2027-02-01", "resource_url": url})
    assert Homework.query.filter(Homework.resource_url.isnot(None)).count() == 0
    client.post(f"/batch/{centre.batch.id}/create_homework",
                data={"title": "A", "due_date": "2027-02-01", "resource_url": "https://example.com/a.pdf"})
    assert Homework.query.filter_by(resource_url="https://example.com/a.pdf").count() == 1


@pytest.mark.parametrize("endpoint", [
    "api.submit_ticket", "api.ai_insight", "auth.student_onboarding", "pages.update_profile",
    "payment.create_subscription", "teacher_content.create_homework", "teacher_content.take_attendance",
    "whatsapp_api.send_student_access_link"])
def test_these_pages_have_a_limit(app, endpoint):
    from flask_limiter.util import get_qualified_name
    from app.extensions import limiter
    assert limiter.limit_manager.decorated_limits(get_qualified_name(app.view_functions[endpoint]))


def test_an_access_log_line_cannot_be_forged():
    import json
    import gunicorn_config as g
    from gunicorn.glogging import SafeAtoms
    base = {"U": '/a","status":500,"x":"', "q": "", "f": "-", "m": "GET", "a": 'x" \\ \n{"level":"critical"}',
            "h": "1.1.1.1", "s": "200", "b": "1", "D": 5}
    logger = object.__new__(g.PrivateLogger)
    with patch.object(g.Logger, "atoms", return_value=dict(base)):
        line = g.access_log_format % SafeAtoms(logger.atoms(None, None, {}, None))
    assert "\n" not in line and json.loads(line)["status"] == 200


def test_only_the_real_browser_test_can_start_a_deployment():
    text = (ROOT / ".github/workflows/deploy.yml").read_text()
    assert "startsWith(github.event.workflow_run.path, '.github/workflows/journey.yml')" in text
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in text


def test_the_home_page_has_no_outside_tracker():
    hits = [p for p in ROOT.glob("**/*.html") if "node_modules" not in p.parts and "venv" not in p.parts
            and "data-arena-views" in p.read_text(errors="ignore")]
    assert hits == []


def test_previews_do_not_share_the_live_database():
    assert "previewsEnabled: true" not in (ROOT / "render.yaml").read_text()


def test_a_new_batch_counts_against_the_class_limit(client, centre, db):  # noqa: F811
    _login(client, centre.one)
    with patch("app.plan_limits.can_create_course", return_value=(False, "full")):
        resp = client.post("/api/batches/create", json={"batch_name": "New", "subject": "Art", "grade": "7"})
    assert resp.status_code in (402, 403, 404)
    assert Batch.query.count() == 1
