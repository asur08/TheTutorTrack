"""Regression tests for the second set of Dec 2026 security audit fixes."""

import datetime
from unittest.mock import patch

import pytest
from flask import g
from werkzeug.security import generate_password_hash

from app.models.course import Enrollment
from app.models.finance import FeeLedger
from app.models.student import StudentProfile, WhatsAppOnboardingState
from app.models.user import User
from tests.test_security_main_problems import _child, _logged_in_id, _login, _user


def _now():
    return datetime.datetime.now(datetime.UTC).replace(tzinfo=None)


# --- Redirects ---------------------------------------------------------------

@pytest.mark.parametrize("target", ["////evil.example", "//evil.example", "/\\evil.example",
                                    "https://evil.example", "/\t/evil.example", "javascript:alert(1)"])
def test_unsafe_redirect_targets_are_refused(app, target):
    from app.helpers import is_safe_url
    with app.test_request_context("/login"):
        assert not is_safe_url(target)


@pytest.mark.parametrize("target", ["/dashboard", "/course/3?tab=fees", "http://localhost/dashboard"])
def test_own_pages_are_still_allowed(app, target):
    from app.helpers import is_safe_url
    with app.test_request_context("/login"):
        assert is_safe_url(target)


# --- Sign-in and accounts ----------------------------------------------------

@pytest.mark.parametrize("name", ["student_1@thetutortrack.com", "parent_9@tutortrack.local",
                                  "Student_2@TutorTrack.ai"])
def test_signup_refuses_internal_addresses(client, db, name):
    resp = client.post("/signup", json={"username": name, "password": "Str0ng!Pass", "role": "teacher"})

    assert resp.status_code == 400
    assert User.query.count() == 0


def test_email_change_refuses_internal_addresses(client, db):
    _login(client, _user(db, "mover@example.com"))

    resp = client.post("/settings/update-profile",
                       json={"email": "student_1@thetutortrack.com", "current_password": "Str0ng!Pass"})

    assert resp.status_code == 400


def test_pin_login_never_opens_a_teachers_account(client, db):
    teacher = _user(db, "owner@example.com")
    _, _, child = _child(db, teacher, account_status="active", student_pin=generate_password_hash("4321"))
    squatter = _user(db, f"student_{child.id}@thetutortrack.com", role="teacher")

    client.post("/login", data={"login_type": "student", "family_access_code": "ABCD1234", "student_pin": "4321"})

    assert _logged_in_id(client) != str(squatter.id)


def test_login_code_goes_to_the_accounts_own_address(client, db):
    _user(db, "victim@example.com", phone_number="+919876543210", is_verified=False)

    with patch("app.send_email_async") as send:
        client.post("/login", data={"username": "x9876543210@evil.example", "password": "Str0ng!Pass"})

    for call in send.call_args_list:
        assert call.args[0].recipients == ["victim@example.com"]


def test_phone_code_requests_have_a_daily_limit(client, db):
    user = _user(db, "otp@example.com")
    _login(client, user)
    statuses = []
    with patch("blueprints.whatsapp_api._send_whatsapp_message", return_value=True):
        for _ in range(7):
            statuses.append(client.post("/api/auth/teacher/request-otp", json={"phone": "9876543210"}).status_code)
            user.otp_cooldown_ends_at = None
            db.session.commit()

    assert statuses[0] == 200
    assert statuses[-1] == 429


def test_wrong_phone_codes_count_across_new_codes(client, db):
    user = _user(db, "guess@example.com")
    _login(client, user)
    statuses = []
    with patch("blueprints.whatsapp_api._send_whatsapp_message", return_value=True):
        for _ in range(4):
            client.post("/api/auth/teacher/request-otp", json={"phone": "9876543210"})
            for _ in range(3):
                statuses.append(client.post("/api/auth/teacher/verify-otp", json={"otp": "000000"}).status_code)
            user.otp_cooldown_ends_at = None
            user.otp_attempts = 0
            db.session.commit()

    assert statuses[0] == 401
    assert statuses[-1] == 429


@pytest.mark.parametrize("password", [None, "wrong"])
def test_email_change_needs_the_password(client, db, password):
    _login(client, _user(db, "keep@example.com"))
    body = {"email": "new@example.com"}
    if password:
        body["current_password"] = password

    with patch("blueprints.pages.send_email_async") as send:
        resp = client.post("/settings/update-profile", json=body)

    assert resp.status_code == 403
    send.assert_not_called()


def test_email_change_tells_the_old_address(client, db):
    _login(client, _user(db, "keep@example.com"))

    with patch("blueprints.pages.send_email_async") as send:
        resp = client.post("/settings/update-profile",
                           json={"email": "new@example.com", "current_password": "Str0ng!Pass"})

    assert resp.status_code == 200
    assert sorted(c.args[0].recipients[0] for c in send.call_args_list) == ["keep@example.com", "new@example.com"]


def test_saving_other_details_needs_no_password(client, db):
    _login(client, _user(db, "same@example.com"))

    resp = client.post("/settings/update-profile", json={"email": "same@example.com", "display_name": "Asha"})

    assert resp.status_code == 200


# --- Admin "view as" ---------------------------------------------------------

def _impersonate(client, db):
    admin = _user(db, "boss@example.com", role="admin", is_superadmin=True)
    target = _user(db, "target@example.com")
    _login(client, admin)
    client.post(f"/api/admin/impersonate/{target.id}")
    assert _logged_in_id(client) == str(target.id)
    g.pop("_login_user", None)  # the test context outlives each request
    return admin, target


def test_view_as_ends_when_the_admins_sessions_end(client, db):
    admin, _ = _impersonate(client, db)
    admin.end_all_sessions()
    db.session.commit()

    assert client.get("/dashboard").status_code == 302
    client.get("/admin/stop_impersonating")

    assert _logged_in_id(client) != str(admin.id)


def test_view_as_ends_when_admin_rights_are_removed(client, db):
    admin, _ = _impersonate(client, db)
    admin.is_superadmin = False
    db.session.commit()

    resp = client.get("/dashboard")

    assert resp.status_code == 302 and "/login" in resp.headers["Location"]


def test_an_admin_cannot_view_as_another_admin(client, db):
    admin = _user(db, "boss@example.com", role="admin", is_superadmin=True)
    other = _user(db, "boss2@example.com", role="admin", is_superadmin=True)
    _login(client, admin)

    client.post(f"/api/admin/impersonate/{other.id}")

    assert _logged_in_id(client) == str(admin.id)


# --- Records -----------------------------------------------------------------

def test_a_parents_purge_keeps_the_teachers_fee_records(client, db):
    teacher = _user(db, "fees@example.com")
    parent = _user(db, "parent@example.com", role="parent")
    course, _, child = _child(db, teacher, parent_id=parent.id)
    fee = FeeLedger(student_profile_id=child.id, class_id=course.id, month_year="December 2026", amount_due=900)
    db.session.add(fee)
    db.session.commit()
    fee_id, child_id = fee.id, child.id
    _login(client, parent)

    resp = client.post("/api/compliance/purge-student", json={"student_id": child_id})

    assert resp.status_code == 200
    db.session.expire_all()
    assert db.session.get(StudentProfile, child_id) is None
    assert db.session.get(FeeLedger, fee_id).student_profile_id is None


def test_removing_a_student_ends_their_class_enrollment(db):
    from services.enrollment_service import remove_student
    teacher = _user(db, "remover@example.com")
    student = _user(db, "pupil@example.com", role="student")
    course, _, child = _child(db, teacher, student_user_id=student.id)
    db.session.add(Enrollment(student_id=student.id, class_id=course.id, status="approved"))
    db.session.commit()

    ok, msg = remove_student(teacher, child.id)

    assert ok, msg
    assert Enrollment.query.filter_by(student_id=student.id, class_id=course.id).count() == 0


def test_removing_one_child_keeps_the_accounts_other_child_enrolled(db):
    from services.enrollment_service import remove_student
    teacher = _user(db, "remover2@example.com")
    student = _user(db, "pupil2@example.com", role="student")
    course, batch, child = _child(db, teacher, student_user_id=student.id)
    db.session.add_all([
        StudentProfile(name="Ravi", batch_id=batch.id, family_access_code="RAVI1234", student_user_id=student.id),
        Enrollment(student_id=student.id, class_id=course.id, status="approved"),
    ])
    db.session.commit()

    ok, msg = remove_student(teacher, child.id)

    assert ok, msg
    assert Enrollment.query.filter_by(student_id=student.id, class_id=course.id).count() == 1


def test_guessing_student_codes_is_limited(client, db):
    teacher = _user(db, "guesser@example.com")
    _, batch, _ = _child(db, teacher)
    student = _user(db, "real@example.com", role="student", student_code="REAL99")
    _login(client, teacher)
    for i in range(12):
        client.post(f"/batch/{batch.id}/link_student_by_code", data={"student_code": f"BAD{i}"})

    client.post(f"/batch/{batch.id}/link_student_by_code", data={"student_code": "REAL99"})

    db.session.expire_all()
    assert db.session.get(User, student.id).linked_batch_id is None


# --- Private codes and analytics ---------------------------------------------

def test_portal_page_does_not_show_the_family_code(client, db):
    _, _, child = _child(db, _user(db, "portal@example.com"), account_status="active")

    page = client.get(f"/portal/p/{child.access_token}")

    assert page.status_code == 200
    assert b"ABCD1234" not in page.data


def test_analytics_does_not_record_clicks_and_hides_tokens(client, app):
    with patch.dict(app.config, {"POSTHOG_KEY": "phc_test"}):
        page = client.get("/login").get_data(as_text=True)

    assert "posthog.init" in page
    assert "autocapture: false" in page
    assert "before_send" in page


def test_analytics_is_off_on_the_password_reset_page(client, db, app):
    user = _user(db, "reset@example.com")
    from app import ts
    token = ts.dumps({"e": user.username, "h": user.password_hash[-16:]}, salt="password-reset-salt")
    with patch.dict(app.config, {"POSTHOG_KEY": "phc_test"}):
        page = client.get(f"/reset-password/{token}")

    assert page.status_code == 200
    assert b"posthog.init" not in page.data


def test_analytics_is_off_for_invitation_signups(client, app):
    with patch.dict(app.config, {"POSTHOG_KEY": "phc_test"}):
        page = client.get("/signup?role=teacher&invite_token=secret")

    assert page.status_code == 200
    assert b"posthog.init" not in page.data


def test_analytics_is_off_for_signed_in_parents(app, db):
    from flask import render_template
    from flask_login import login_user
    parent = _user(db, "parent@example.com", role="parent")
    with patch.dict(app.config, {"POSTHOG_KEY": "phc_test"}), app.test_request_context("/parent"):
        login_user(parent)
        assert "posthog.init" not in render_template("_partials/posthog.html")


# --- WhatsApp ----------------------------------------------------------------

@pytest.mark.parametrize("module", ["app.services.whatsapp_service", "whatsapp_bot.sender"])
def test_foreign_ten_digit_numbers_are_not_made_indian(module):
    if module.endswith("sender"):
        from whatsapp_bot.sender import clean_phone
    else:
        from app.services.whatsapp_service import whatsapp_service
        clean_phone = whatsapp_service.clean_phone

    assert clean_phone("+65 9123 4567") == "6591234567"
    assert clean_phone("whatsapp:+6591234567") == "6591234567"
    assert clean_phone("98765 43210") == "919876543210"


def _inbound(number, text="MENU"):
    from blueprints.whatsapp_api import _handle_inbound_message
    with patch("blueprints.whatsapp_api._reply_whatsapp") as reply, \
         patch("blueprints.whatsapp_api._send_concierge_menu") as menu, \
         patch("blueprints.whatsapp_api._send_with_menu_button") as button:
        _handle_inbound_message(number, text)
    return reply, menu.called or button.called


def test_a_foreign_number_with_the_same_ending_sees_no_child(db):
    _child(db, _user(db, "wa@example.com"), parent_phone="+919876543210")

    reply, saw_child = _inbound("449876543210")

    assert not saw_child
    assert "could not find" in reply.call_args.args[1]


def test_the_real_parent_still_reaches_the_menu(db):
    _child(db, _user(db, "wa@example.com"), parent_phone="9876543210")

    _, saw_child = _inbound("919876543210")

    assert saw_child


def test_typing_a_childs_name_does_not_open_their_record(db):
    teacher = _user(db, "wa@example.com")
    _, batch, _ = _child(db, teacher, parent_phone="+919000000001")
    db.session.add(WhatsAppOnboardingState(phone_number="+919876543210", teacher_id=teacher.id,
                                           batch_id=batch.id, step="COMPLETED", student_name="Asha"))
    db.session.commit()

    _, saw_child = _inbound("919876543210")

    assert not saw_child


@pytest.mark.parametrize("url,body", [
    ("/api/whatsapp/invite", {"phone_number": "9876543210"}),
    ("/api/whatsapp/bulk_invite", {"raw_text": "9876543210"}),
])
def test_invites_refuse_another_teachers_batch(client, db, url, body):
    _, batch, _ = _child(db, _user(db, "owner@example.com"))
    _login(client, _user(db, "other@example.com", plan_type="pro_whatsapp"))

    with patch("blueprints.whatsapp_api.whatsapp_service.send_parent_class_invite", return_value=True), \
         patch("blueprints.whatsapp_api._send_whatsapp_message", return_value=True):
        resp = client.post(url, json={**body, "batch_id": batch.id})

    assert resp.status_code == 403
    assert WhatsAppOnboardingState.query.count() == 0


@pytest.mark.parametrize("url,body", [
    ("/api/whatsapp/invite", {"phone_number": "9876543210"}),
    ("/api/whatsapp/bulk_invite", {"raw_text": "9876543210"}),
])
@pytest.mark.parametrize("age_days,taken_over", [(0, False), (30, True)])
def test_an_open_invite_of_another_teacher_is_left_alone(client, db, url, body, age_days, taken_over):
    first = _user(db, "first@example.com", plan_type="pro_whatsapp")
    _, first_batch, _ = _child(db, first)
    second = _user(db, "second@example.com", plan_type="pro_whatsapp")
    _, batch, _ = _child(db, second, code="WXYZ5678")
    when = _now() - datetime.timedelta(days=age_days)
    db.session.add(WhatsAppOnboardingState(phone_number="+919876543210", teacher_id=first.id,
                                           batch_id=first_batch.id, step="AWAITING_PARENT_EMAIL",
                                           student_name="Asha", created_at=when, updated_at=when))
    db.session.commit()
    _login(client, second)

    with patch("blueprints.whatsapp_api.whatsapp_service.send_parent_class_invite", return_value=True), \
         patch("blueprints.whatsapp_api._send_whatsapp_message", return_value=True):
        client.post(url, json={**body, "batch_id": batch.id})

    db.session.expire_all()
    assert (WhatsAppOnboardingState.query.one().teacher_id == second.id) is taken_over


@pytest.mark.asyncio
@pytest.mark.parametrize("secret,header,expected", [("", None, 404), ("s3cret", None, 404), ("s3cret", "no", 404)])
async def test_bot_test_send_needs_the_secret(monkeypatch, secret, header, expected):
    from httpx import ASGITransport, AsyncClient
    from whatsapp_bot.sender import sender
    from whatsapp_bot.server import app as bot
    sent = []
    monkeypatch.setenv("WHATSAPP_TEST_SEND_SECRET", secret)
    monkeypatch.setattr(sender, "send_message", lambda **kw: sent.append(kw) or {"success": True})
    async with AsyncClient(transport=ASGITransport(app=bot), base_url="http://test") as http:
        resp = await http.post("/test-send", json={"to": "919876543210", "message": "Hi"},
                               headers={"X-Test-Secret": header} if header else {})

    assert resp.status_code == expected
    assert sent == []
