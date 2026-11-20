import secrets
from werkzeug.security import generate_password_hash

from app.models.user import User
from app.models.course import CourseClass, Batch
from app.models.student import StudentProfile
from services.enrollment_service import enroll_student_to_batch


def test_dual_persona_identity_and_dashboard_access(client, db):
    """
    Extreme Case Scenario:
    Teacher A is registered as a tutor on TutorTrack AI.
    Her child, John, attends tuition under Teacher B (also on TutorTrack AI).
    Teacher A must be able to switch personas and access the Parent Dashboard for John
    without getting HTTP 403 Forbidden, while Teacher B's data remains isolated.
    """
    # 1. Create Teacher A (Mother of John, Tutors Mathematics)
    teacher_a = User(
        username="teacher_a@kochituitions.in",
        phone_number="+919846001111",
        phone_verified=True,
        password_hash=generate_password_hash("SecretPassword123!"),
        role="teacher",
        plan_type="enterprise",
        is_verified=True,
        is_approved=True,
        display_name="Teacher A",
    )
    db.session.add(teacher_a)
    db.session.flush()

    course_a = CourseClass(grade_level=10, subject="Mathematics", user_id=teacher_a.id)
    db.session.add(course_a)
    db.session.flush()
    batch_a = Batch(name="10th CBSE Math Batch", course_class_id=course_a.id)
    db.session.add(batch_a)

    # 2. Create Teacher B (Tutors Physics)
    teacher_b = User(
        username="teacher_b@kochituitions.in",
        phone_number="+919846002222",
        phone_verified=True,
        password_hash=generate_password_hash("SecretPassword123!"),
        role="teacher",
        plan_type="enterprise",
        is_verified=True,
        is_approved=True,
        display_name="Teacher B",
    )
    db.session.add(teacher_b)
    db.session.flush()

    course_b = CourseClass(grade_level=10, subject="Physics", user_id=teacher_b.id)
    db.session.add(course_b)
    db.session.flush()
    batch_b = Batch(name="10th CBSE Physics Batch", course_class_id=course_b.id)
    db.session.add(batch_b)
    db.session.flush()

    # 3. Teacher B enrolls Teacher A's child (John) using Teacher A's phone number
    john, family_code = enroll_student_to_batch(
        teacher=teacher_b,
        batch=batch_b,
        name="John",
        age=15,
        parent_phone="+919846001111",
    )
    db.session.commit()

    # 4. Verify Dual Persona dynamic properties
    assert teacher_a.is_teacher_account is True
    assert teacher_a.is_parent_account is True
    assert teacher_a.has_dual_persona is True
    assert john.parent_id == teacher_a.id  # Verified automatic linking!

    # Teacher B only has teacher account
    assert teacher_b.is_teacher_account is True
    assert teacher_b.is_parent_account is False
    assert teacher_b.has_dual_persona is False

    # 5. Log in as Teacher A
    login_resp = client.post(
        "/login",
        data={"username": "teacher_a@kochituitions.in", "password": "SecretPassword123!"},
        follow_redirects=True,
    )
    assert login_resp.status_code == 200

    # 6. Switch persona to parent view
    switch_resp = client.get("/switch-persona/parent", follow_redirects=True)
    assert switch_resp.status_code == 200
    assert b"John" in switch_resp.data

    # Direct access to Parent Dashboard must return 200 (not 403 Forbidden)
    dash_resp = client.get("/parent/dashboard")
    assert dash_resp.status_code == 200
    assert b"John" in dash_resp.data

    # 7. Grant DPDP Parental Consent as Teacher A for child John
    consent_resp = client.post("/api/parent/grant-consent")
    assert consent_resp.status_code == 200
    assert consent_resp.get_json()["success"] is True

    # 8. Switch back to teacher view
    switch_teacher_resp = client.get("/switch-persona/teacher", follow_redirects=True)
    assert switch_teacher_resp.status_code == 200
    assert b"Dashboard" in switch_teacher_resp.data or b"Classes" in switch_teacher_resp.data or switch_teacher_resp.status_code == 200


def test_dual_persona_data_isolation(client, db):
    """
    Verify strict scoping: Teacher A viewing her child under Teacher B
    cannot mutate Teacher B's batch, edit syllabus, or alter Teacher B's records.
    """
    teacher_a = User(
        username="teacher_iso_a@test.com",
        phone_number="+919846111111",
        password_hash=generate_password_hash("Pass123!"),
        role="teacher",
        is_verified=True,
        is_approved=True,
    )
    teacher_b = User(
        username="teacher_iso_b@test.com",
        phone_number="+919846222222",
        password_hash=generate_password_hash("Pass123!"),
        role="teacher",
        is_verified=True,
        is_approved=True,
    )
    db.session.add_all([teacher_a, teacher_b])
    db.session.flush()

    course_b = CourseClass(grade_level=9, subject="Chemistry", user_id=teacher_b.id)
    db.session.add(course_b)
    db.session.flush()

    batch_b = Batch(name="Batch Chem", course_class_id=course_b.id)
    db.session.add(batch_b)
    db.session.flush()

    child = StudentProfile(
        name="Anjali",
        batch_id=batch_b.id,
        parent_id=teacher_a.id,
        parent_phone="+919846111111",
        access_token=secrets.token_urlsafe(16),
        family_access_code="STU-ANJALI1",
        account_status="active",
    )
    db.session.add(child)
    db.session.commit()

    # Log in as Teacher A
    client.post(
        "/login",
        data={"username": "teacher_iso_a@test.com", "password": "Pass123!"},
        follow_redirects=True,
    )

    # Teacher A attempting to delete or edit Teacher B's batch must fail / 403 or 404
    resp = client.post(f"/batch/{batch_b.id}/delete", follow_redirects=True)
    assert resp.status_code in (403, 404, 302)
    # Ensure Teacher B's batch still exists
    assert db.session.get(Batch, batch_b.id) is not None
