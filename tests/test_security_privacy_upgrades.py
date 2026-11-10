"""
Automated regression & verification tests for Teacher, Student & Parent Security and Privacy Upgrades.
Tests multi-tenant isolation, parent-student profile continuity, credential masking in logs,
DPDP consent gating, institute role segregation, and uploads access control.
"""
import datetime
import logging
from werkzeug.security import generate_password_hash

from app import db, User, StudentProfile, CourseClass, Batch, Homework
from app.services import InstituteService
from blueprints.uploads import _user_may_access


def _make_user(role="teacher", username=None, is_verified=True, consent_granted=False):
    if not username:
        username = f"{role}_{datetime.datetime.now(datetime.UTC).timestamp()}@test.com"
    user = User(
        username=username,
        password_hash=generate_password_hash("test-pass-1234"),
        role=role,
        is_verified=is_verified,
        is_approved=True,
        consent_granted=consent_granted,
    )
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, user):
    with client.session_transaction() as sess:
        print("SESS BEFORE:", dict(sess))
        sess.clear()
        sess["_user_id"] = str(user.id)
        print("SESS AFTER:", dict(sess))


def test_user_email_property():
    """Verify User.email getter and setter maintain compatibility with Razorpay and alerts."""
    user = User(username="admin@thetutortrack.com", password_hash="dummy")
    assert user.email == "admin@thetutortrack.com"
    user.email = "support@thetutortrack.com"
    assert user.username == "support@thetutortrack.com"


def test_parent_child_isolation_preserved_on_student_dob_login(app, client):
    """
    CRITICAL REGRESSION TEST:
    When a student logs in via DOB + parent mobile, the StudentProfile.parent_id
    must NOT be overwritten with the student_user.id. The parent must retain full
    visibility and ownership in the parent dashboard.
    """
    teacher = _make_user(role="teacher", username="teacher_owner@test.com")
    course = CourseClass(grade_level=10, subject="Math", user_id=teacher.id)
    db.session.add(course)
    db.session.commit()

    batch = Batch(name="Batch A", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()

    parent = _make_user(role="parent", username="parent_guardian@test.com", consent_granted=True)

    dob = datetime.date(2011, 4, 15)
    student = StudentProfile(
        name="Alex Smith",
        date_of_birth=dob,
        parent_phone="9876500001",
        batch_id=batch.id,
        parent_id=parent.id,
        family_access_code="XYZ999",
        account_status="active",
    )
    db.session.add(student)
    db.session.commit()

    # Verify initial state: parent_id points to parent
    assert student.parent_id == parent.id
    assert student.student_user_id is None

    # Student logs in via DOB and parent mobile on student device
    student_client = app.test_client()
    login_payload = {
        "parent_phone": "9876500001",
        "date_of_birth": "2011-04-15",
    }
    resp = student_client.post("/api/auth/student/login", json=login_payload)
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert "token" in data

    # Refresh student from DB
    db.session.refresh(student)

    # 1. Parent relationship must remain completely intact!
    assert student.parent_id == parent.id, "StudentProfile.parent_id was decoupled on student login!"

    # 2. Student user must be properly linked via student_user_id
    assert student.student_user_id is not None
    assert student.student_user_id != parent.id

    print(f"DEBUG: teacher.id={teacher.id}, parent.id={parent.id}, parent.role={parent.role}, student_user_id={student.student_user_id}")
    # 3. Verify Parent can STILL see the child in parent_dashboard on parent's session
    _login(client, parent)
    dash_resp = client.get("/parent/dashboard")
    assert dash_resp.status_code == 200
    assert b"Alex Smith" in dash_resp.data


def test_plaintext_pin_not_in_claim_logs(client, caplog):
    """
    Verify that claiming a student with a sensitive student_pin does NOT leak
    the raw plaintext PIN into application log files (OWASP CWE-532).
    """
    teacher = _make_user(role="teacher")
    course = CourseClass(grade_level=8, subject="Science", user_id=teacher.id)
    db.session.add(course)
    db.session.commit()

    batch = Batch(name="Batch Science", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()

    sp = StudentProfile(
        name="Charlie Brown",
        family_access_code="SEC123",
        batch_id=batch.id,
        account_status="pending",
    )
    db.session.add(sp)
    db.session.commit()

    secret_pin = "98765432"

    with caplog.at_level(logging.DEBUG):
        resp = client.post("/claim-student", data={
            "family_access_code": "SEC123",
            "student_pin": secret_pin,
            "confirm_pin": secret_pin,
        })
        assert resp.status_code in (200, 302)

    # Ensure the secret PIN does not appear anywhere in the captured logs
    for record in caplog.records:
        assert secret_pin not in record.message, f"Sensitive PIN leaked in log message: {record.message}"


def test_dpdp_consent_gate_on_parent_radar_api(client):
    """
    Verify that /api/parent/radar-data strictly requires DPDP parental consent
    and refuses data access with HTTP 403 if consent is withheld.
    """
    parent = _make_user(role="parent", consent_granted=False)
    teacher = _make_user(role="teacher")
    course = CourseClass(grade_level=9, subject="English", user_id=teacher.id)
    db.session.add(course)
    db.session.commit()

    batch = Batch(name="Batch Eng", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()

    child = StudentProfile(
        name="Daisy",
        family_access_code="DAI456",
        batch_id=batch.id,
        parent_id=parent.id,
        account_status="active",
    )
    db.session.add(child)
    db.session.commit()

    _login(client, parent)

    # 1. Without consent -> HTTP 403 Forbidden
    resp = client.get(f"/api/parent/radar-data?student_id={child.id}")
    assert resp.status_code == 403
    assert resp.get_json()["error"] == "DPDP parental consent required"

    # 2. Grant consent -> HTTP 200 OK
    parent.consent_granted = True
    db.session.commit()

    resp = client.get(f"/api/parent/radar-data?student_id={child.id}")
    assert resp.status_code == 200
    assert "labels" in resp.get_json()


def test_institute_invitation_non_teacher_rejected(app):
    """
    Verify that non-teachers (students, parents) are rejected from accepting
    institute instructor invitations, and that email matching is verified.
    """
    admin = _make_user(role="teacher", username="inst_admin_sec@school.com")
    inst = InstituteService.create_institute("Security High", admin.id)

    inv = InstituteService.invite_teacher(
        institute_id=inst.id,
        email="invited_instructor@school.com",
        role="instructor",
        inviter_id=admin.id,
    )

    student = _make_user(role="student", username="student_user@school.com")
    parent = _make_user(role="parent", username="parent_user@school.com")
    wrong_teacher = _make_user(role="teacher", username="other_teacher@school.com")
    right_teacher = _make_user(role="teacher", username="invited_instructor@school.com")

    # Student cannot accept
    success, msg = InstituteService.accept_invitation(inv.token, student.id)
    assert success is False
    assert "Only teachers can join" in msg

    # Parent cannot accept
    success, msg = InstituteService.accept_invitation(inv.token, parent.id)
    assert success is False
    assert "Only teachers can join" in msg

    # Wrong teacher (email mismatch) cannot accept
    success, msg = InstituteService.accept_invitation(inv.token, wrong_teacher.id)
    assert success is False
    assert "issued to invited_instructor@school.com" in msg

    # Correct teacher accepts successfully
    success, msg = InstituteService.accept_invitation(inv.token, right_teacher.id)
    assert success is True


def test_institute_join_code_non_teacher_rejected(app):
    """Verify that students and parents cannot use join codes to become instructors."""
    admin = _make_user(role="teacher", username="inst_admin_code@school.com")
    inst = InstituteService.create_institute("Code Institute", admin.id)
    inst.join_code = "SECJOIN100"
    db.session.commit()

    student = _make_user(role="student")
    success, msg = InstituteService.accept_join_code("SECJOIN100", student.id)
    assert success is False
    assert "Only teachers can join" in msg


def test_parent_may_access_homework_upload(app):
    """Verify that parents can view homework files belonging to their enrolled children."""
    teacher = _make_user(role="teacher")
    course = CourseClass(grade_level=11, subject="History", user_id=teacher.id)
    db.session.add(course)
    db.session.commit()

    batch = Batch(name="History Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()

    parent = _make_user(role="parent")
    child = StudentProfile(
        name="Emma",
        family_access_code="EMM123",
        batch_id=batch.id,
        parent_id=parent.id,
        account_status="active",
    )
    db.session.add(child)

    hw = Homework(
        title="Chapter 1 Review",
        batch_id=batch.id,
        due_date=datetime.date.today(),
        resource_url="https://thetutortrack.com/uploads/homework/chapter1_review.pdf",
    )
    db.session.add(hw)
    db.session.commit()

    # Simulate parent logged in
    from flask_login import login_user
    with app.test_request_context():
        login_user(parent)
        can_access = _user_may_access("homework", "chapter1_review.pdf")
        assert can_access is True

        # Another parent with unlinked child
        unrelated_parent = _make_user(role="parent")
        login_user(unrelated_parent)
        assert _user_may_access("homework", "chapter1_review.pdf") is False


def test_public_portal_cache_headers(client):
    """
    Verify that public portal endpoints return anti-caching headers so student
    grades and records are not cached on public/shared proxy caches.
    """
    teacher = _make_user(role="teacher")
    course = CourseClass(grade_level=7, subject="Geography", user_id=teacher.id)
    db.session.add(course)
    db.session.commit()

    batch = Batch(name="Geo Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()

    child = StudentProfile(
        name="Finn",
        family_access_code="FIN789",
        batch_id=batch.id,
        access_token="test-unique-access-token-999",
        account_status="active",
    )
    db.session.add(child)
    db.session.commit()

    resp_html = client.get(f"/portal/p/{child.access_token}")
    assert resp_html.status_code == 200
    assert "no-store" in resp_html.headers.get("Cache-Control", "")

    resp_api = client.get(f"/api/portal/parent/{child.access_token}")
    assert resp_api.status_code == 200
    assert "no-store" in resp_api.headers.get("Cache-Control", "")
