import pytest
import uuid
from app.models.user import User
from app.models.course import CourseClass, Batch
from app.models.student import StudentProfile

def _make_teacher(db, username="teacher_portal@test.com"):
    from werkzeug.security import generate_password_hash
    teacher = User(
        username=username,
        password_hash=generate_password_hash("pass1234"),
        role="teacher",
        plan_type="enterprise",
        is_verified=True,
        is_approved=True,
        ai_credits=10
    )
    db.session.add(teacher)
    db.session.flush()
    return teacher

def test_parent_portal_public_and_api(client, db):
    # 1. Create teacher, course, batch, student profile
    teacher = _make_teacher(db)
    course = CourseClass(grade_level=11, subject="Math", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Portal Morning Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    access_token = str(uuid.uuid4())
    student = StudentProfile(
        name="Abhijith Nair",
        age=16,
        batch_id=batch.id,
        parent_phone="+919876543210",
        access_token=access_token,
        family_access_code="STU-998877",
        account_status="pending"
    )
    db.session.add(student)
    db.session.commit()

    # 2. Access public portal route (HTML render)
    # This must completely bypass standard auth
    resp = client.get(f"/portal/p/{access_token}")
    assert resp.status_code == 200
    assert b"Abhijith Nair" in resp.data
    assert b"TutorTrack AI" in resp.data

    # 3. Access public portal with invalid token -> 404
    resp_invalid = client.get("/portal/p/invalid-token-123")
    assert resp_invalid.status_code == 404

    # 4. Access secure parent JSON API with valid token
    resp_api = client.get(f"/api/portal/parent/{access_token}")
    assert resp_api.status_code == 200
    data = resp_api.get_json()
    assert data["success"] is True
    assert data["student_name"] == "Abhijith Nair"
    assert data["batch_name"] == "Portal Morning Batch"
    assert "attendance_rate" in data
    assert "pending_balance_ledger" in data
    assert "quest_map" in data

    # 5. Access parent JSON API with invalid token -> 404
    resp_api_invalid = client.get("/api/portal/parent/invalid-token-xyz")
    assert resp_api_invalid.status_code == 404
