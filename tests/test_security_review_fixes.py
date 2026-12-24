"""Regression tests for the Dec 2026 security review fixes (SEC-*)."""

from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models.course import Batch, CourseClass
from app.models.student import Student, StudentProfile
from app.models.user import User


def _teacher(username="sec_teacher@example.com", **kw):
    t = User(username=username, password_hash=generate_password_hash("Str0ng!Pass"),
             role="teacher", is_verified=True, is_approved=True, **kw)
    db.session.add(t)
    db.session.commit()
    return t


def _class_with_student(teacher, *, roll="1", parent_phone="9876543210", dob=None):
    course = CourseClass(grade_level=8, subject="Maths", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()
    batch = Batch(name="Main Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()
    legacy = Student(name="Asha", roll_number=roll, parent_phone=parent_phone, course_id=course.id)
    sp = StudentProfile(name="Asha", batch_id=batch.id, parent_phone=parent_phone,
                        access_token="a" * 32, family_access_code="ABCD1234",
                        date_of_birth=dob)
    db.session.add_all([legacy, sp])
    db.session.commit()
    return course, batch, sp


# --- C1: roll numbers are not secrets ------------------------------------

def test_portal_rejects_roll_number(client, app):
    _class_with_student(_teacher())
    assert client.get("/portal/p/1").status_code == 404
    assert client.get("/api/portal/parent/1").status_code == 404


def test_portal_accepts_real_token(client, app):
    _class_with_student(_teacher())
    assert client.get("/api/portal/parent/" + "a" * 32).status_code == 200


def test_parent_login_rejects_roll_number(client, app):
    _class_with_student(_teacher())
    resp = client.post("/api/auth/parent/request-otp", json={"code": "1"})
    assert resp.status_code in (400, 404)
    body = resp.get_json()
    assert "portal_url" not in str(body)


# --- C2: a family code can never sign into a teacher/admin account --------

def test_family_code_cannot_log_in_as_teacher(client, app):
    victim = _teacher("victim_admin@example.com", phone_number="+919876543210",
                      phone_verified=True)
    attacker = _teacher("attacker@example.com")
    _course, _batch, sp = _class_with_student(attacker, parent_phone="9876543210")
    sp.parent_id = victim.id  # what the old loose matching produced
    db.session.commit()

    resp = client.post("/api/auth/parent/request-otp", json={"code": "ABCD1234"})
    assert resp.status_code == 200
    with client.session_transaction() as sess:
        logged_in_as = sess.get("_user_id")
    assert logged_in_as is not None
    assert int(logged_in_as) != victim.id
    assert db.session.get(User, int(logged_in_as)).role == "parent"


def test_parent_link_needs_exact_verified_phone(app):
    from services.enrollment_service import _resolve_parent_user_id
    _teacher("digits99@example.com", phone_number="+919999999999", phone_verified=False)
    verified = _teacher("realparent@example.com", phone_number="+919876543210", phone_verified=True)
    assert _resolve_parent_user_id("99") is None            # fragment
    assert _resolve_parent_user_id("9999999999") is None     # unverified
    assert _resolve_parent_user_id("+91 98765 43210") == verified.id


# --- H2: PIN guessing is locked per family code -----------------------------

def test_student_login_locks_after_five_wrong_pins(client, app):
    _c, _b, sp = _class_with_student(_teacher())
    sp.family_access_code = "TT-LOCK01"
    sp.account_status = "active"
    sp.student_pin = generate_password_hash("4821")
    db.session.commit()

    def try_pin(pin):
        return client.post("/login", data={
            "login_type": "student", "family_access_code": "TT-LOCK01", "student_pin": pin})

    for guess in range(5):
        try_pin(f"000{guess}")
    try_pin("4821")
    with client.session_transaction() as sess:
        assert "_user_id" not in sess


def test_birthday_login_is_gone(client, app):
    r = client.post("/api/auth/student/login",
                    json={"parent_phone": "9876543210", "date_of_birth": "2014-05-17"})
    assert r.status_code == 404


# --- H6: unsigned WhatsApp webhooks are refused outside tests --------------

def test_whatsapp_webhook_has_no_default_verify_token(client, monkeypatch):
    monkeypatch.delenv("VERIFY_TOKEN", raising=False)
    monkeypatch.delenv("META_VERIFY_TOKEN", raising=False)
    r = client.get("/api/whatsapp/webhook", query_string={
        "hub.mode": "subscribe",
        "hub.verify_token": "tutortrack_meta_webhook_secret_2026",
        "hub.challenge": "<b>x</b>",
    })
    assert b"<b>x</b>" not in r.data


# --- L1: setup page closes once an admin exists -----------------------------

def test_setup_master_gone_once_admin_exists(client, app, monkeypatch):
    monkeypatch.setenv("MASTER_SETUP_TOKEN", "tok")
    db.session.add(User(username="boss@example.com", password_hash="x", role="admin",
                        is_superadmin=True, is_verified=True))
    t = _teacher("climber@example.com")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(t.id)
    r = client.post("/admin/setup-master", data={"token": "tok"})
    assert r.status_code == 404
    assert not db.session.get(User, t.id).is_superadmin


# --- M4: the paid insight is not free ---------------------------------------

def test_unlock_insight_goes_to_checkout(client, app):
    parent = User(username="p@example.com", password_hash="x", role="parent", is_verified=True)
    db.session.add(parent)
    db.session.commit()
    _c, _b, sp = _class_with_student(_teacher())
    sp.parent_id = parent.id
    db.session.commit()
    with client.session_transaction() as sess:
        sess["_user_id"] = str(parent.id)
    r = client.post(f"/parent/unlock-insight/{sp.id}")
    assert r.status_code == 302
    assert "/checkout/premium_insight/" in r.headers["Location"]
    assert not db.session.get(StudentProfile, sp.id).has_deep_insight


# --- M3: password reset links work once --------------------------------------

def test_reset_link_is_single_use(client, app):
    from app.helpers import send_reset_email  # noqa: F401  (import check)
    from itsdangerous import URLSafeTimedSerializer
    t = _teacher("reset_me@example.com")
    ts = URLSafeTimedSerializer(app.secret_key)
    token = ts.dumps({"e": t.username, "h": t.password_hash[-16:]}, salt="password-reset-salt")
    r = client.post(f"/reset-password/{token}",
                    data={"password": "N3w!Passw0rd#", "confirm_password": "N3w!Passw0rd#"})
    assert r.status_code == 302
    r2 = client.get(f"/reset-password/{token}")
    assert r2.status_code == 302
    assert "forgot-password" in r2.headers["Location"]


# --- H1: emailed links ignore forged host headers ----------------------------

def test_public_url_ignores_forwarded_host(app, monkeypatch):
    monkeypatch.setenv("BASE_APP_URL", "https://thetutortrack.com")
    from app.helpers import public_url
    with app.test_request_context("/", headers={"X-Forwarded-Host": "evil.example"}):
        assert public_url("auth.login").startswith("https://thetutortrack.com/")
