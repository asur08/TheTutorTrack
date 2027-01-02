"""Regression tests for the main problems found in the Dec 2026 security audit."""

import datetime
import time
from unittest.mock import MagicMock, patch

import pytest
from werkzeug.security import check_password_hash, generate_password_hash

from app.models import InstituteTeacher
from app.models.course import Batch, CourseClass
from app.models.curriculum import Topic
from app.models.finance import FeeLedger
from app.models.student import StudentProfile, WhatsAppOnboardingState
from app.models.user import User
from app.security import SIGNUP_ALLOWED_FIELDS, detect_privilege_escalation
from app.services import DataScopingService, InstituteService


def _user(db, username, role="teacher", **kw):
    kw.setdefault("is_verified", True)
    kw.setdefault("is_approved", True)
    user = User(username=username, password_hash=generate_password_hash("Str0ng!Pass"), role=role, **kw)
    db.session.add(user)
    db.session.commit()
    return user


def _child(db, teacher, *, institute_id=None, batch_institute_id=None, code="ABCD1234", **kw):
    course = CourseClass(grade_level=8, subject="Maths", user_id=teacher.id, institute_id=institute_id)
    db.session.add(course)
    db.session.flush()
    stamp = batch_institute_id or institute_id
    batch = Batch(name="Main Batch", course_class_id=course.id, institute_id=stamp)
    db.session.add(batch)
    db.session.flush()
    child = StudentProfile(name="Asha", batch_id=batch.id, family_access_code=code,
                           access_token=code.lower() * 4, institute_id=stamp, **kw)
    db.session.add(child)
    db.session.commit()
    return course, batch, child


def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)
        sess["_fresh"] = True
        if user.session_token:
            sess["_sess_tok"] = user.session_token


def _logged_in_id(client):
    with client.session_transaction() as sess:
        return sess.get("_user_id")


def _google_login(client, app, email):
    app.config.update(GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET="secret")
    with patch("app.google_oauth", new_callable=MagicMock) as oauth:
        oauth.authorize_access_token.return_value = {
            "userinfo": {"email": email, "email_verified": True, "name": "Owner", "sub": f"g-{email}"}
        }
        return client.get("/auth/google/callback")


# --- 1. A family code opens one child's page and nothing else ---------------

def test_family_code_does_not_sign_in_to_the_parents_account(client, db):
    parent = _user(db, "parent@example.com", role="parent")
    attacker = _user(db, "attacker@example.com")
    _child(db, attacker, parent_phone="9876543210", parent_id=parent.id)

    resp = client.post("/api/auth/parent/request-otp", json={"code": "ABCD1234"})

    assert resp.status_code == 200
    assert resp.get_json()["portal_url"].endswith("/portal/p/" + "abcd1234" * 4)
    assert _logged_in_id(client) is None


def test_family_code_does_not_create_or_link_an_account(client, db):
    _, _, child = _child(db, _user(db, "t@example.com"), parent_phone="9876543210")
    before = User.query.count()

    client.post("/api/auth/parent/request-otp", json={"code": "ABCD1234"})

    db.session.refresh(child)
    assert child.parent_id is None
    assert User.query.count() == before


# --- 2. WhatsApp sign-up links an account only after its owner confirms -----

def _whatsapp_signup(db, email):
    from blueprints.whatsapp_api import _handle_inbound_message

    teacher = _user(db, "wa_teacher@example.com")
    _, batch, _ = _child(db, teacher)
    db.session.add(WhatsAppOnboardingState(
        phone_number="+919811111111", teacher_id=teacher.id, batch_id=batch.id,
        step="AWAITING_PARENT_EMAIL", student_name="Ravi"))
    db.session.commit()
    with patch("blueprints.whatsapp_api._reply_whatsapp"), \
            patch("app.helpers.send_email_async") as mail:
        _handle_inbound_message("+919811111111", email)
    return StudentProfile.query.filter_by(name="Ravi").one(), mail


def _confirm_path(mail):
    body = mail.call_args[0][0].body
    return "/auth/confirm-child/" + body.split("/auth/confirm-child/")[1].split()[0]


def test_whatsapp_signup_does_not_link_an_unconfirmed_email(app, db):
    victim = _user(db, "victim@example.com", role="parent")
    child, mail = _whatsapp_signup(db, "victim@example.com")

    assert child.parent_id is None
    assert child.parent_phone == "+919811111111"
    assert mail.call_args[0][0].recipients == [victim.username]


def test_whatsapp_signup_creates_no_account_for_an_unknown_email(app, db):
    _whatsapp_signup(db, "nobody@example.com")
    assert User.query.filter_by(username="nobody@example.com").first() is None


def test_email_owner_links_the_child_by_confirming(client, db):
    parent = _user(db, "mum@example.com", role="parent")
    child, mail = _whatsapp_signup(db, "mum@example.com")
    path = _confirm_path(mail)

    # Opening the link (mail scanners do this) changes nothing.
    assert client.get(path).status_code == 200
    db.session.refresh(child)
    assert child.parent_id is None

    client.post(path)
    db.session.refresh(child)
    assert child.parent_id == parent.id


def test_confirming_an_unknown_email_creates_its_parent_account(client, db):
    child, mail = _whatsapp_signup(db, "newmum@example.com")
    client.post(_confirm_path(mail))
    db.session.refresh(child)
    owner = User.query.filter_by(username="newmum@example.com").one()
    assert (owner.role, owner.is_verified, child.parent_id) == ("parent", True, owner.id)


def test_confirming_cannot_replace_an_existing_parent(client, db):
    first = _user(db, "first@example.com", role="parent")
    _user(db, "late@example.com", role="parent")
    child, mail = _whatsapp_signup(db, "late@example.com")
    child.parent_id = first.id
    db.session.commit()
    client.post(_confirm_path(mail))
    db.session.refresh(child)
    assert child.parent_id == first.id


def test_forged_confirmation_link_is_refused(client, db):
    assert client.post("/auth/confirm-child/not-a-real-token").status_code == 400


# --- 3. Suspended and deleted accounts are signed out at once ---------------

@pytest.mark.parametrize("change", [
    {"is_suspended": True}, {"account_status": "deleted"}, {"account_status": "suspended"},
])
def test_blocked_account_loses_its_live_session(client, db, change):
    teacher = _user(db, "blocked@example.com")
    _login(client, teacher)
    assert client.get("/export/students.csv").status_code != 401
    for key, value in change.items():
        setattr(teacher, key, value)
    db.session.commit()

    resp = client.get("/export/students.csv")
    assert resp.status_code == 302 and "/login" in resp.headers["Location"]


def test_sandbox_account_still_works(client, db):
    _login(client, _user(db, "sandbox@example.com", account_status="sandbox"))
    assert "/login" not in client.get("/export/students.csv").headers.get("Location", "")


@pytest.mark.parametrize("url", ["/admin/suspend_user/{}", "/admin/delete_user/{}"])
def test_admin_block_ends_old_sessions_for_good(client, db, url):
    admin = _user(db, "boss@example.com", role="admin", is_superadmin=True)
    teacher = _user(db, "sacked@example.com", session_token="old-token")
    _login(client, admin)
    client.post(url.format(teacher.id))
    db.session.refresh(teacher)
    assert teacher.session_token and teacher.session_token != "old-token"


def test_deleting_my_account_ends_my_other_sessions(client, db):
    teacher = _user(db, "leaver@example.com", session_token="old-token")
    _login(client, teacher)
    client.post("/delete_my_account")
    db.session.refresh(teacher)
    assert teacher.account_status == "deleted" and teacher.session_token != "old-token"


def test_deleted_account_cannot_come_back_through_google(client, app, db):
    _user(db, "gone@example.com", account_status="deleted")
    _google_login(client, app, "gone@example.com")
    assert _logged_in_id(client) is None


# --- 4. A teacher removed from an institute loses its classes ---------------

@pytest.fixture()
def removed(db):
    admin = _user(db, "head@example.com", upi_id="head@upi")
    inst = InstituteService.create_institute("Angle", admin.id)
    teacher = _user(db, "tutor@example.com", primary_institute_id=inst.id, upi_id="tutor@upi")
    db.session.add(InstituteTeacher(institute_id=inst.id, user_id=teacher.id, role="instructor"))
    db.session.commit()
    course, batch, child = _child(db, teacher, institute_id=inst.id)
    private = _child(db, teacher, batch_institute_id=inst.id, code="PRIV1234")
    assert DataScopingService.has_resource_access(teacher, CourseClass, course.id)
    InstituteService.remove_teacher(inst.id, teacher.id)
    return {"admin": admin, "inst": inst, "teacher": teacher, "course": course,
            "batch": batch, "child": child, "private": private}


def test_removed_teacher_cannot_reach_institute_records(app, db, removed):
    teacher = removed["teacher"]
    for model, row in ((CourseClass, "course"), (Batch, "batch"), (StudentProfile, "child")):
        assert not DataScopingService.has_resource_access(teacher, model, removed[row].id)
    assert removed["course"] not in DataScopingService.scope_courses(teacher).all()
    assert removed["child"] not in DataScopingService.scope_students(teacher).all()


def test_institute_admin_takes_over_the_classes(app, db, removed):
    assert removed["course"].user_id == removed["admin"].id
    assert DataScopingService.has_resource_access(removed["admin"], StudentProfile, removed["child"].id)


def test_removed_teacher_keeps_only_their_private_class(app, db, removed):
    course, batch, child = removed["private"]
    assert course.user_id == removed["teacher"].id
    assert DataScopingService.has_resource_access(removed["teacher"], StudentProfile, child.id)
    db.session.refresh(batch)
    db.session.refresh(child)
    assert batch.institute_id is None and child.institute_id is None
    assert not DataScopingService.has_resource_access(removed["admin"], StudentProfile, child.id)


def test_removed_teacher_cannot_erase_institute_students(client, db, removed):
    _login(client, removed["teacher"])
    resp = client.post("/api/compliance/purge-student", json={"student_id": removed["child"].id})
    assert resp.status_code == 403


@pytest.fixture()
def removed_before_the_fix(db):
    """A class still in the name of someone who already left the institute."""
    admin = _user(db, "head2@example.com", upi_id="head2@upi")
    inst = InstituteService.create_institute("Old", admin.id)
    teacher = _user(db, "exmember@example.com", upi_id="exmember@upi")
    return teacher, *_child(db, teacher, institute_id=inst.id)


def test_past_member_has_no_access_to_old_institute_classes(client, db, removed_before_the_fix):
    teacher, course, batch, child = removed_before_the_fix
    assert not DataScopingService.has_resource_access(teacher, StudentProfile, child.id)
    assert DataScopingService.scope_courses(teacher).all() == []
    assert DataScopingService.scope_batches(teacher).all() == []
    assert DataScopingService.scope_students(teacher).all() == []
    _login(client, teacher)
    resp = client.post("/api/compliance/purge-student", json={"student_id": child.id})
    assert resp.status_code == 403


def test_fees_are_never_paid_to_a_past_member(app, db, removed_before_the_fix):
    _, course, _, _ = removed_before_the_fix
    assert FeeLedger.payee_for(course)[1] != "exmember@upi"


def test_current_member_still_collects_when_institute_has_no_upi(app, db):
    admin = _user(db, "head3@example.com")
    inst = InstituteService.create_institute("Now", admin.id)
    teacher = _user(db, "member@example.com", primary_institute_id=inst.id, upi_id="member@upi")
    db.session.add(InstituteTeacher(institute_id=inst.id, user_id=teacher.id, role="instructor"))
    db.session.commit()
    course, _, _ = _child(db, teacher, institute_id=inst.id)
    assert FeeLedger.payee_for(course)[1] == "member@upi"


# --- 5. One request cannot freeze or crash the site -------------------------

@pytest.mark.parametrize("payload", [
    {"[" * 100_000: "x"},
    {"a" * 1_000_000: {str(i): {"role": 1} for i in range(200)}},
    {"role." * 20_000: "v" * 100_000},
    {"a" * 100_000 + ".role": [f"r{i}" for i in range(2_000)]},
    {f"k{i}": 1 for i in range(20_000)},
], ids=["brackets", "long-parent-key", "repeated-role", "role-list", "many-keys"])
def test_oversized_field_names_are_refused_quickly(payload):
    start = time.monotonic()
    found = detect_privilege_escalation(
        payload, allowed_fields=SIGNUP_ALLOWED_FIELDS, allowed_roles={"teacher"})
    assert time.monotonic() - start < 0.5
    assert found
    assert sum(len(f) for f in found) < 2_000


def test_deeply_nested_body_is_refused():
    payload = value = {}
    for _ in range(200):
        value["a"] = {}
        value = value["a"]
    assert detect_privilege_escalation(payload, allowed_fields={"a"})


def test_long_role_value_is_refused_without_being_copied():
    found = detect_privilege_escalation(
        {"role": "v" * 1_000_000}, allowed_fields={"role"}, allowed_roles={"teacher"})
    assert found and len(found[0]) < 200


@pytest.mark.parametrize("payload", [
    {"user[isAdmin]": 1}, {"user": {"is_admin": 1}}, {"user[profile][is_superadmin]": 1},
    {"role": "admin"}, {"role": ["admin"]},
])
def test_privileged_fields_are_still_caught(payload):
    assert detect_privilege_escalation(
        payload, allowed_fields=SIGNUP_ALLOWED_FIELDS, allowed_roles={"teacher"})


def test_normal_signup_is_still_accepted():
    assert not detect_privilege_escalation(
        {"username": "a@b.com", "password": "x" * 500, "role": "teacher"},
        allowed_fields=SIGNUP_ALLOWED_FIELDS, allowed_roles={"teacher"})


# --- 6. Emailed links never use the address the visitor sent ----------------

@pytest.mark.parametrize("testing", [True, False])
def test_links_ignore_a_foreign_host_header(app, monkeypatch, testing):
    from app.helpers import public_base_url

    monkeypatch.delenv("BASE_APP_URL", raising=False)
    monkeypatch.setitem(app.config, "TESTING", testing)
    with app.test_request_context("/", base_url="https://evil.example"):
        assert public_base_url() == "https://thetutortrack.com"


def test_links_work_on_a_developers_machine(app, monkeypatch):
    from app.helpers import public_base_url

    monkeypatch.delenv("BASE_APP_URL", raising=False)
    monkeypatch.setitem(app.config, "IS_PRODUCTION", False)
    with app.test_request_context("/", base_url="http://localhost:5000"):
        assert public_base_url() == "http://localhost:5000"


def test_links_ignore_a_localhost_header_in_production(app, monkeypatch):
    from app.helpers import public_base_url

    monkeypatch.delenv("BASE_APP_URL", raising=False)
    monkeypatch.setitem(app.config, "IS_PRODUCTION", True)
    with app.test_request_context("/", base_url="http://localhost:5000"):
        assert public_base_url() == "https://thetutortrack.com"


# --- 9. An emailed code cannot verify a phone number ------------------------

def test_emailed_code_cannot_verify_a_phone(client, db):
    user = _user(db, "phone@example.com")
    _login(client, user)
    client.post("/api/auth/teacher/request-otp", json={"phone": "+919876543210"})
    user.otp_code = "424242"  # what a password sign-in emails to an unverified account
    user.otp_expiry = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) + datetime.timedelta(minutes=10)
    db.session.commit()

    resp = client.post("/api/auth/teacher/verify-otp", json={"otp": "424242"})
    assert resp.status_code != 200
    db.session.refresh(user)
    assert not user.phone_verified


def _sent_code(client, phone):
    with patch("blueprints.whatsapp_api._send_whatsapp_message", return_value=True) as send:
        client.post("/api/auth/teacher/request-otp", json={"phone": phone})
    return send.call_args[0][1].split("*")[1]


def test_whatsapp_code_verifies_the_phone_it_was_sent_to(client, db):
    user = _user(db, "phone2@example.com")
    _login(client, user)
    code = _sent_code(client, "+919876543210")
    assert client.post("/api/auth/teacher/verify-otp", json={"otp": code}).status_code == 200
    db.session.refresh(user)
    assert user.phone_number == "+919876543210" and user.phone_verified


def test_whatsapp_code_is_tied_to_its_phone_number(client, db):
    user = _user(db, "phone3@example.com")
    _login(client, user)
    code = _sent_code(client, "+919876543210")
    user.temp_phone = "+919000000000"  # two requests racing each other
    db.session.commit()
    assert client.post("/api/auth/teacher/verify-otp", json={"otp": code}).status_code == 401


# --- 10. Becoming an admin ends every earlier session -----------------------

def test_google_promotion_ends_planted_sessions(client, app, db, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "owner@gmail.com")
    planted = _user(db, "owner@gmail.com", role="parent", session_token="planted", is_verified=False)
    _google_login(client, app, "owner@gmail.com")

    db.session.refresh(planted)
    assert planted.is_superadmin
    assert planted.session_token != "planted"
    assert _logged_in_id(client) == str(planted.id)
    assert client.get("/dashboard").headers.get("Location", "").find("/login") == -1


def test_google_sign_in_removes_a_password_set_by_someone_else(client, app, db):
    squatted = _user(db, "real@gmail.com", role="parent", is_verified=False, session_token="planted")
    _google_login(client, app, "real@gmail.com")
    db.session.refresh(squatted)
    assert squatted.is_verified
    assert not check_password_hash(squatted.password_hash, "Str0ng!Pass")
    assert squatted.session_token != "planted"


def test_google_sign_in_keeps_a_verified_users_password_and_sessions(client, app, db):
    user = _user(db, "regular@example.com", session_token="mine")
    _google_login(client, app, "regular@example.com")
    db.session.refresh(user)
    assert user.session_token == "mine"
    assert check_password_hash(user.password_hash, "Str0ng!Pass")


def test_role_change_ends_the_users_sessions(client, db):
    admin = _user(db, "boss2@example.com", role="admin", is_superadmin=True)
    user = _user(db, "promoted@example.com", session_token="old-token")
    _login(client, admin)
    client.post(f"/admin/update_role/{user.id}", data={"role": "admin"})
    db.session.refresh(user)
    assert user.role == "admin" and user.session_token != "old-token"


def test_first_admin_setup_ends_other_sessions_but_not_this_one(client, db, monkeypatch):
    monkeypatch.setenv("MASTER_SETUP_TOKEN", "master")
    user = _user(db, "first_admin@example.com", session_token="old-token")
    _login(client, user)
    client.post("/admin/setup-master", data={"token": "master"})
    db.session.refresh(user)
    assert user.is_superadmin and user.session_token != "old-token"
    with client.session_transaction() as sess:
        assert sess["_sess_tok"] == user.session_token


# --- 11. Signed-in downloads are never stored by Cloudflare -----------------

def test_student_list_download_is_never_cached(client, db):
    teacher = _user(db, "pro@example.com", plan_type="pro")
    _child(db, teacher)
    _login(client, teacher)
    resp = client.get("/export/students.csv")
    assert resp.mimetype == "text/csv"
    assert "no-store" in resp.headers["Cache-Control"] and "private" in resp.headers["Cache-Control"]


def test_signed_in_json_is_never_cached(client, db):
    _login(client, _user(db, "json@example.com"))
    resp = client.post("/api/auth/teacher/verify-otp", json={"otp": "1"})
    assert "no-store" in resp.headers.get("Cache-Control", "")


def test_public_pages_can_still_be_cached(client, db):
    assert "public" in client.get("/privacy").headers.get("Cache-Control", "")


# --- Places outside the shared access check that follow the same rules ------

def test_past_member_cannot_open_an_institute_fee(client, db, removed_before_the_fix):
    teacher, course, _, child = removed_before_the_fix
    fee = FeeLedger(class_id=course.id, student_profile_id=child.id, amount_due=500, month_year="Dec 2026")
    db.session.add(fee)
    db.session.commit()
    _login(client, teacher)
    assert client.get(f"/payment/{fee.id}").status_code == 403


def test_past_member_cannot_make_quizzes_for_an_institute_topic(client, db, removed_before_the_fix):
    teacher, course, _, _ = removed_before_the_fix
    topic = Topic(name="Algebra", course_id=course.id)
    db.session.add(topic)
    db.session.commit()
    _login(client, teacher)
    assert client.post(f"/ai/generate_quiz/{topic.id}").status_code == 403


def test_past_member_does_not_see_old_classes_in_the_menu(app, db, removed_before_the_fix):
    from flask_login import login_user

    from app.context_processors import _get_teacher_courses

    with app.test_request_context("/"):
        login_user(removed_before_the_fix[0])
        assert _get_teacher_courses() == []


def test_past_member_who_joined_another_institute_sees_no_old_rows(app, db, removed_before_the_fix):
    teacher, _, batch, child = removed_before_the_fix
    batch.institute_id = child.institute_id = None  # older rows have no stamp
    other = InstituteService.create_institute("Other", _user(db, "head4@example.com").id)
    teacher.primary_institute_id = other.id
    db.session.commit()
    assert DataScopingService.scope_batches(teacher).all() == []
    assert DataScopingService.scope_students(teacher).all() == []


def test_whatsapp_code_is_not_written_to_the_log(client, db, caplog):
    _login(client, _user(db, "log@example.com"))
    with caplog.at_level("INFO"):
        code = _sent_code(client, "+919876543210")
    assert code not in caplog.text


def test_new_teachers_need_no_approval_but_a_suspended_one_is_locked_out(client, db):
    """Jan 2027: teachers start straight away, even an old row still marked
    as waiting. Suspending still locks a teacher out at once."""
    teacher = _user(db, "pending@example.com", is_approved=False, plan_type="pro")
    _child(db, teacher)
    _login(client, teacher)
    assert client.get("/export/students.csv").status_code == 200
    page = client.get("/teacher/dashboard")
    assert page.status_code == 200 and b"Account Pending" not in page.data

    teacher.is_suspended = True
    teacher.end_all_sessions()
    db.session.commit()
    assert client.get("/export/students.csv").status_code == 302
