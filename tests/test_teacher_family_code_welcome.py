"""
Unit tests for Teacher Family Access Code generation & Parent Welcome Message.

Validates:
1. Class creation automatically generates a default Batch for student enrollment.
2. Enrolling students via batch, course, student_records, or API generates family_access_code and access_token.
3. WhatsApp access link endpoint includes family_access_code in JSON response and in the pre-filled wa.me message.
4. Legacy Student model exposes .family_access_code and .access_token properties correctly.
"""
import urllib.parse
from werkzeug.security import generate_password_hash

from app import Batch, CourseClass, StudentProfile, User
from app.services.whatsapp_service import whatsapp_service
from services.enrollment_service import enroll_student_to_batch, enroll_student_to_course


def _make_teacher(db, username="teacher_fc_test@test.com", plan_type="starter"):
    teacher = User(
        username=username,
        password_hash=generate_password_hash("teacherpass123"),
        role="teacher",
        plan_type=plan_type,
        is_verified=True,
        is_approved=True,
        ai_credits=50,
    )
    db.session.add(teacher)
    db.session.commit()
    return teacher


def _login_as(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)


def test_create_course_auto_generates_default_batch(client, db):
    """When a teacher creates a course, a default Batch is automatically created."""
    teacher = _make_teacher(db, "teacher_create_class@test.com")
    _login_as(client, teacher)

    resp = client.post(
        "/create_course",
        data={"grade_level": "9", "subject": "Biology"},
        follow_redirects=True,
    )
    assert resp.status_code == 200

    course = CourseClass.query.filter_by(user_id=teacher.id, grade_level=9, subject="Biology").first()
    assert course is not None
    assert course.class_code is not None

    # Check that default batch exists
    assert len(course.batches) >= 1
    default_batch = course.batches[0]
    assert default_batch.name == "Main Batch"
    assert default_batch.course_class_id == course.id


def test_enroll_student_to_batch_generates_family_code(db):
    """enroll_student_to_batch generates unique family_access_code and access_token."""
    teacher = _make_teacher(db, "teacher_batch_enroll@test.com")
    course = CourseClass(grade_level=10, subject="Math", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Morning Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    sp, family_code = enroll_student_to_batch(
        teacher=teacher,
        batch=batch,
        name="Vikram Seth",
        age=15,
        parent_phone="+919876543210",
    )

    assert sp is not None
    assert sp.name == "Vikram Seth"
    assert sp.family_access_code == family_code
    assert len(family_code) == 8
    assert sp.access_token is not None
    assert len(sp.access_token) > 10


def test_enroll_student_to_course_generates_family_code_and_syncs_profile(db):
    """enroll_student_to_course creates legacy Student and synced StudentProfile with family code."""
    teacher = _make_teacher(db, "teacher_course_enroll@test.com")
    course = CourseClass(grade_level=11, subject="Physics", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    student, family_code = enroll_student_to_course(
        teacher=teacher,
        course=course,
        name="Sunita Rao",
        roll_number="Roll 101",
        parent_phone="+919811223344",
    )

    assert student is not None
    assert student.name == "Sunita Rao"
    assert family_code is not None
    assert len(family_code) == 8

    # Check Student properties
    assert student.family_access_code == family_code
    assert student.access_token is not None

    # Check StudentProfile in default batch
    assert len(course.batches) >= 1
    sp = StudentProfile.query.filter_by(name="Sunita Rao", batch_id=course.batches[0].id).first()
    assert sp is not None
    assert sp.family_access_code == family_code
    assert sp.access_token == student.access_token


def test_student_records_post_returns_family_access_code(client, db):
    """POST /student-records returns family_access_code and portal_url in response."""
    teacher = _make_teacher(db, "teacher_records_api@test.com")
    course = CourseClass(grade_level=8, subject="Science", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Science Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()

    _login_as(client, teacher)
    resp = client.post(
        "/student-records",
        json={
            "batchId": batch.id,
            "student_name": "Deepak Patel",
            "parent_contact": "+919876500000",
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert "family_access_code" in data
    assert len(data["family_access_code"]) == 8
    assert "access_token" in data
    assert "/portal/p/" in data["portal_url"]


def test_api_students_post_returns_family_access_code(client, db):
    """POST /api/students returns family_access_code and portal_url for course enrollment."""
    teacher = _make_teacher(db, "teacher_api_fc@test.com")
    course = CourseClass(grade_level=12, subject="Economics", user_id=teacher.id)
    db.session.add(course)
    db.session.commit()

    _login_as(client, teacher)
    resp = client.post(
        "/api/students",
        json={
            "classId": course.id,
            "name": "Priya Nair",
            "roll_number": "12A",
            "parent_phone": "+919800112233",
        },
    )
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["success"] is True
    assert "family_access_code" in data
    assert len(data["family_access_code"]) == 8
    assert "access_token" in data
    assert "/portal/p/" in data["portal_url"]


def test_whatsapp_send_access_link_includes_family_code_in_welcome_message(client, monkeypatch, db):
    """POST /api/whatsapp/send_access_link includes family_access_code in wa_msg and JSON."""
    teacher = _make_teacher(db, "teacher_wa_fc@test.com", plan_type="pro_whatsapp")
    course = CourseClass(grade_level=10, subject="History", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="History Main", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    sp, family_code = enroll_student_to_batch(
        teacher=teacher,
        batch=batch,
        name="Kabir Khan",
        parent_phone="+919876549999",
    )
    db.session.commit()

    dispatched = []
    monkeypatch.setattr(
        whatsapp_service,
        "send_parent_class_invite",
        lambda to_number, parent_name, teacher_name, student_name, invite_code_or_link: (
            dispatched.append((to_number, student_name, invite_code_or_link)) or True
        ),
    )

    _login_as(client, teacher)
    resp = client.post(
        "/api/whatsapp/send_access_link",
        json={"student_id": sp.id, "phone_number": "+919876549999"},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["family_access_code"] == family_code
    assert data["access_token"] == sp.access_token
    assert "/portal/p/" in data["portal_url"]

    # Verify wa_url contains the Family Access Code
    wa_url = data["wa_url"]
    decoded_url = urllib.parse.unquote(wa_url)
    assert f"Family Access Code:* *{family_code}*" in decoded_url
    assert f"/portal/p/{sp.access_token}" in decoded_url
    assert "Kabir Khan" in decoded_url
    assert len(dispatched) == 1
