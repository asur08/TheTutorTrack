"""The smaller audit findings, second group: sign-in, phones, limits, reports."""
import datetime
import json
import pathlib
from unittest.mock import MagicMock, patch

import pytest
from werkzeug.security import generate_password_hash

from app.models import AuditLog, Batch, CourseClass, StudentProfile, User
from tests.test_security_main_problems import _login, _user
from tests.test_security_remaining_fixes import centre  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parent.parent


# --- Phone numbers -------------------------------------------------------------

def test_a_typed_number_does_not_block_its_owner(client, db):
    squatter = _user(db, "squatter@example.com", phone_number="+919876500001", phone_verified=False)
    owner = _user(db, "owner@example.com")
    _login(client, owner)
    with patch("blueprints.whatsapp_api._send_whatsapp_message", return_value=True), \
            patch("blueprints.auth.secrets.randbelow", return_value=23456):
        assert client.post("/api/auth/teacher/request-otp", json={"phone": "9876500001"}).status_code == 200
    assert client.post("/api/auth/teacher/verify-otp", json={"otp": "123456"}).status_code == 200
    db.session.expire_all()
    assert db.session.get(User, owner.id).phone_number == "+919876500001"
    assert db.session.get(User, squatter.id).phone_number is None


def test_a_foreign_number_does_not_open_a_family(centre, db):  # noqa: F811
    from services.enrollment_service import _resolve_parent_user_id
    from services.family_access import child_of, children_of
    centre.child.parent_phone = "9876543210"
    foreign = _user(db, "abroad@example.com", role="parent", phone_number="+449876543210", phone_verified=True)
    assert centre.child not in children_of(foreign)
    assert child_of(foreign, centre.child.id) is None
    assert StudentProfile.query_for_verified_phone(foreign).count() == 0
    assert _resolve_parent_user_id("9876543210") is None
    real = _user(db, "real@example.com", role="parent", phone_number="+919876543210", phone_verified=True)
    assert centre.child in children_of(real)
    assert StudentProfile.query_for_verified_phone(real).count() == 1
    assert _resolve_parent_user_id("98765 43210") == real.id


# --- Sign-in ---------------------------------------------------------------------

def test_a_stranger_cannot_use_up_a_sign_up_code(app, client, db):
    user = _user(db, "new@example.com", is_verified=False, otp_code="123456",
                 otp_expiry=datetime.datetime.now(datetime.UTC).replace(tzinfo=None) + datetime.timedelta(minutes=9))
    for _ in range(6):
        client.post(f"/verify/{user.id}", data={"otp": "000000"})
    with client.session_transaction() as s:
        s["verify_user_id"] = user.id
    client.post(f"/verify/{user.id}", data={"otp": "123456"})
    db.session.expire_all()
    assert db.session.get(User, user.id).is_verified


def _sign_in(client, password, username="t@example.com"):
    return client.post("/login", data={"username": username, "password": password})


def test_wrong_passwords_are_limited_for_each_account(app, client, db):
    _user(db, "t@example.com")
    for _ in range(10):
        _sign_in(client, "wrong")
    _sign_in(app.test_client(), "Str0ng!Pass")
    assert b"Too many wrong passwords" in _sign_in(client, "Str0ng!Pass").data


def test_guesses_by_a_stranger_do_not_lock_a_known_device(app, client, db):
    user = _user(db, "t@example.com")
    assert _sign_in(client, "Str0ng!Pass").status_code == 302
    client.get("/logout")
    stranger = app.test_client()
    for _ in range(11):
        _sign_in(stranger, "wrong")
    _sign_in(client, "Str0ng!Pass")
    with client.session_transaction() as s:
        assert s.get("_user_id") == str(user.id)


def test_signing_in_does_not_change_the_payout_id(client, db):
    user = _user(db, "t@example.com", upi_id="me@bank")
    client.post("/login", data={"username": "t@example.com", "password": "Str0ng!Pass", "upi_id": "thief@bank"})
    db.session.expire_all()
    assert db.session.get(User, user.id).upi_id == "me@bank"


def test_logging_out_ends_a_copied_session(app, client, db):
    user = _user(db, "t@example.com", session_token="a" * 32)
    _login(client, user)
    copy = app.test_client()
    _login(copy, user)
    client.get("/logout")
    assert "/login" in copy.get("/ledger").headers.get("Location", "")


def test_a_deleted_account_gets_no_session(app, db):
    from flask import session
    from werkzeug.exceptions import HTTPException
    from blueprints.auth import _start_session
    gone = _user(db, "gone@example.com", account_status="deleted")
    with app.test_request_context(), pytest.raises(HTTPException):
        _start_session(gone)
        assert "_user_id" not in session


def test_parent_lookup_says_the_same_for_every_number(client, centre, db):  # noqa: F811
    centre.child.parent_phone = "9876543210"
    db.session.commit()
    with patch("app.services.whatsapp_service.whatsapp_service.send_student_family_code_welcome") as send:
        known = client.post("/api/auth/parent/request-otp", json={"phone": "9876543210"})
        unknown = client.post("/api/auth/parent/request-otp", json={"phone": "9876543299"})
        assert known.status_code == unknown.status_code == 200
        assert set(known.get_json()) == set(unknown.get_json())
        for _ in range(5):
            client.post("/api/auth/parent/request-otp", json={"phone": "9876543210"})
    assert send.call_count <= 3


def _pin_login(client, db, centre, age):  # noqa: F811
    centre.child.student_pin = generate_password_hash("4321")
    centre.child.account_status, centre.child.age = "active", age
    centre.child.family_access_code = "FAMCODE123"
    db.session.commit()
    resp = client.post("/login", data={"login_type": "student", "family_access_code": "FAMCODE123", "student_pin": "4321"})
    db.session.expire_all()
    return resp, db.session.get(User, db.session.get(StudentProfile, centre.child.id).student_user_id)


def test_pin_accounts_keep_the_age_and_get_their_own_student_id(client, centre, db):  # noqa: F811
    _, account = _pin_login(client, db, centre, 12)
    assert account.age == 12
    assert account.student_code and account.student_code != "FAMCODE123"


def test_onboarding_gives_no_institute_without_its_plan(client, db, institutes_on):
    user = _user(db, "t@example.com", plan_type="starter", has_completed_profile_onboarding=False)
    _login(client, user)
    client.post("/teacher/onboarding", data={"display_name": "Asha", "institute_name": "Asha Classes"})
    db.session.expire_all()
    user = db.session.get(User, user.id)
    assert user.institute_name == "Asha Classes" and user.institute_admin_of is None


def test_google_accounts_cannot_set_a_password_from_an_open_session(client, db):
    user = _user(db, "g@gmail.com", app_metadata={"provider": "google"})
    old = user.password_hash
    _login(client, user)
    r = client.post("/settings/change-password", json={"new_password": "Brand-New-Pass-77", "confirm_password": "Brand-New-Pass-77"})
    assert r.status_code == 400
    db.session.expire_all()
    assert db.session.get(User, user.id).password_hash == old


# --- Who may do what ---------------------------------------------------------------

def test_a_child_waiting_for_consent_cannot_use_class_pages(client, centre, db):  # noqa: F811
    kid = _user(db, "kid@example.com", role="student", age=12, consent_granted=False,
                has_completed_profile_onboarding=True)
    centre.child.student_user_id = kid.id
    db.session.commit()
    _login(client, kid)
    r = client.get(f"/course/{centre.course.id}")
    assert r.status_code == 302 and "onboarding" in r.headers["Location"]


def test_only_teachers_change_classes(centre, db):  # noqa: F811
    from app.services import DataScopingService
    owner = db.session.get(User, centre.course.user_id)
    assert DataScopingService.can_manage(owner, Batch, centre.batch.id)
    owner.role = "parent"
    db.session.commit()
    assert not DataScopingService.can_manage(owner, Batch, centre.batch.id)


def test_workspace_needs_access_to_the_real_batch(client, centre, db):  # noqa: F811
    from app.models import DashboardBatch
    from app.models.curriculum import SyllabusTopic
    topic = SyllabusTopic(topic_name="Secret chapter", batch_id=centre.batch.id, status="pending", order_index=1)
    other = _user(db, "other@example.com")
    db.session.add_all([topic, DashboardBatch(id=centre.batch.id, teacher_id=other.id, batch_name="Mine", subject="Maths")])
    db.session.commit()
    _login(client, other)
    url = f"/api/classes/{centre.batch.id}/syllabus/toggle"
    assert client.post(url, json={"chapter_id": topic.id}).status_code == 404


# --- Limits ---------------------------------------------------------------------------

@pytest.mark.parametrize("path, rule", [
    ("blueprints/teacher_api.py", "def remind_fee"), ("blueprints/teacher_api.py", "def api_remind_fee"),
    ("blueprints/institute/teachers.py", "def invite("), ("blueprints/institute/teachers.py", "def resend("),
    ("blueprints/teacher_content/ai_tools.py", "def generate_ai_quiz"),
    ("blueprints/teacher_content/ai_tools.py", "def generate_ai_questions"),
    ("blueprints/teacher_content/ai_tools.py", "def regenerate_single_question"),
    ("blueprints/teacher_content/homework.py", "def api_create_homework"),
])
def test_routes_that_send_or_cost_money_have_a_limit(path, rule):
    head = (ROOT / path).read_text().split(rule)[0].rsplit("@bp.route", 1)[1]
    assert "@limiter.limit(" in head


def test_one_absence_message_for_each_class_and_child(client, centre, db):  # noqa: F811
    from app.models import ClassSession
    from app.utils import ist_today
    cs = ClassSession(batch_id=centre.batch.id, date=ist_today())
    centre.child.parent_phone = "9876543210"
    db.session.add(cs)
    db.session.commit()
    _login(client, db.session.get(User, centre.course.user_id))
    with patch("app.services.background.run_each_in_background") as run:
        for present in ([], [str(centre.child.id)], []):
            client.post(f"/session/{cs.id}/attendance", data={"present": present})
    assert run.call_count == 1


def test_a_large_csv_is_refused(centre, db):  # noqa: F811
    import io
    from services.enrollment_service import bulk_enroll_from_csv
    data = "name\n" + "\n".join(f"Child {i}" for i in range(1001))
    teacher = db.session.get(User, centre.course.user_id)
    with pytest.raises(ValueError, match="1000"):
        bulk_enroll_from_csv(teacher, centre.batch, io.BytesIO(data.encode()))


def test_linking_by_code_respects_the_plan(centre, db):  # noqa: F811
    from services.enrollment_service import link_student_by_code
    _user(db, "kid@example.com", role="student", student_code="STU-ABC123")
    teacher = db.session.get(User, centre.course.user_id)
    with patch("services.enrollment_service.can_add_student", return_value=(False, "Plan is full")):
        ok, message = link_student_by_code(teacher, centre.batch, "STU-ABC123")
    assert not ok and message == "Plan is full"


def test_plan_limits_are_counted_behind_a_lock(centre, db):  # noqa: F811
    from sqlalchemy import event
    from app.plan_limits import can_add_student, can_create_course
    teacher = _user(db, "solo@example.com", plan_type="starter")
    seen = []
    event.listen(db.engine, "before_cursor_execute", lambda c, cur, sql, *a: seen.append(sql.split()[0]))
    for check in (can_add_student, can_create_course):
        seen.clear()
        check(teacher)
        assert "UPDATE" in seen and seen.index("UPDATE") < len(seen) - 1


def test_a_whatsapp_message_is_reserved_before_it_is_sent(db):
    from services.whatsapp_quota_service import send_counted
    teacher = _user(db, "t@example.com", plan_type="starter", whatsapp_extra_credits=1, is_trial=False)
    left_while_sending = []

    def send():
        db.session.refresh(teacher)
        left_while_sending.append(teacher.whatsapp_extra_credits)
        return len(left_while_sending) > 1
    assert not send_counted(teacher, send)          # failed: the message comes back
    db.session.refresh(teacher)
    assert teacher.whatsapp_extra_credits == 1
    assert send_counted(teacher, send)
    assert not send_counted(teacher, send)          # none left
    assert left_while_sending == [0, 0]


# --- Reports, logs and messages --------------------------------------------------------

def test_report_links_run_out(monkeypatch):
    from app.services import file_service
    bucket = MagicMock()
    bucket.create_signed_url.return_value = {"signedURL": "https://x/signed"}
    store = MagicMock()
    store.storage.from_.return_value = bucket
    monkeypatch.setattr(file_service, "supabase_client", store)
    assert file_service.upload_file(b"x", "monthly_reports/2027/5_a.pdf") == "https://x/signed"
    bucket.get_public_url.assert_not_called()


def test_deleting_a_child_deletes_their_reports(centre, db, monkeypatch):  # noqa: F811
    from app.services import file_service
    from services.enrollment_service import _delete_profiles
    bucket = MagicMock()
    bucket.list.side_effect = lambda path, options=None: (
        [{"name": "2027"}] if path == "monthly_reports"
        else [{"name": f"{centre_id}_a.pdf"}, {"name": f"{centre_id}9_b.pdf"}])
    centre_id = centre.child.id
    store = MagicMock()
    store.storage.from_.return_value = bucket
    monkeypatch.setattr(file_service, "supabase_client", store)
    _delete_profiles([centre_id])
    bucket.remove.assert_called_once_with([f"monthly_reports/2027/{centre_id}_a.pdf"])


def test_names_in_whatsapp_messages_are_cleaned():
    from app.services.whatsapp_service import WhatsAppService
    service = WhatsAppService()
    with patch.object(service, "_dispatch_template_or_sandbox_text", return_value=True) as sent:
        service.send_parent_class_invite("9876543210", teacher_name="*Win* now\n\nhttps://evil.example/x " + "a" * 300)
    everything = json.dumps(sent.call_args.kwargs or sent.call_args.args)
    assert "evil.example" not in everything
    assert "a" * 100 not in everything


def test_visitors_cannot_fake_errors_in_the_deploy_report():
    from scripts.parse_container_errors import analyse
    fake = json.dumps({"status": "200", "path": "/?q=AttributeError:"})
    real = json.dumps({"status": "500", "path": "/x"})
    assert not analyse(fake, "c", "5m").has_critical
    assert analyse(real, "c", "5m").has_critical
    assert analyse("AttributeError: x", "c", "5m").has_critical


def test_google_errors_are_logged_on_one_line(client):
    with patch("blueprints.auth.log") as log:
        client.get("/auth/google/callback?error=x%0AFAKE%20LINE")
    template, *values = log.warning.call_args.args
    assert "FAKE LINE" in template % tuple(values) and "\n" not in template % tuple(values)


# --- Files outside the app -----------------------------------------------------------------

def test_outside_files_are_tidy():
    read = lambda p: (ROOT / p).read_text()  # noqa: E731
    assert "674e2b02-5c21" not in read("frontend/src/components/CourseDetailsPage/CourseDetailsPage.tsx")
    assert "autoRefreshToken: false" in read("dashboard/app/auth/callback/route.ts")
    assert read("docs/supabase_schema.sql").count("is_suspended IS NOT TRUE") == 2
    visual = read(".github/workflows/visual.yml")
    assert "dependabot[bot]" in visual and "persist-credentials: false" in visual
    assert "real_ip_header CF-Connecting-IP;" in read("deploy/nginx-main.conf")
    for name in ("deploy", "post-deploy-health", "preview"):
        text = read(f".github/workflows/{name}.yml")
        assert "StrictHostKeyChecking=no" not in text and "_KNOWN_HOSTS" in text


def test_the_database_keeps_accounts_apart(db):
    from sqlalchemy import inspect
    assert CourseClass and AuditLog
    names = {i["name"] for i in inspect(db.engine).get_indexes("audit_logs")}
    assert "uq_audit_payment_fulfilled" in names


def test_leaving_a_class_takes_every_student_login_off(client, centre, db):  # noqa: F811
    real = _user(db, "kid@example.com", role="student", age=20, has_completed_profile_onboarding=True)
    pin_login = _user(db, f"student_{centre.child.id}@thetutortrack.com", role="student",
                      linked_batch_id=centre.batch.id)
    centre.child.parent_id, centre.child.student_user_id = real.id, pin_login.id
    db.session.commit()
    _login(client, real)
    client.post("/student/exit-class")
    db.session.expire_all()
    child = db.session.get(StudentProfile, centre.child.id)
    assert child.parent_id is None and child.student_user_id is None
    assert db.session.get(User, pin_login.id).linked_batch_id is None


def test_login_pages_for_tests_never_load_in_production(monkeypatch):
    import app
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("BASE_APP_URL", "https://thetutortrack.com")
    assert "testing" not in app.create_app().blueprints
