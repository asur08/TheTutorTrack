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
    assert b"The Tutor Track" in resp.data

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


def test_parent_magic_link_request_success(client, db):
    """Test parent requesting magic access link via mobile number (Solution A).

    Verifies strict zero-knowledge response: portal_url and access_token are NEVER
    returned in the HTTP response to protect student privacy from snooping.
    """
    teacher = _make_teacher(db, username="teacher_ml@test.com")
    course = CourseClass(grade_level=10, subject="Science", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Batch 10A", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = StudentProfile(
        name="Rohan Verma",
        age=15,
        batch_id=batch.id,
        parent_phone="+919876543210",
        family_access_code="STU-776655",
        account_status="active"
    )
    db.session.add(student)
    db.session.commit()

    # 1. Request access link using raw 10-digit phone
    resp = client.post("/api/auth/parent/request-otp", json={"phone": "9876543210"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True

    # Critical privacy assertion: portal_url and access_token MUST NOT be leaked to public browser
    assert "portal_url" not in data
    assert "access_token" not in data
    assert "student_name" not in data
    assert data["masked_phone"] == "+91 98*** ***10"

    # 2. Verify token was auto-generated in DB for WhatsApp delivery
    db.session.refresh(student)
    assert student.access_token is not None

    # 3. Access portal via the privately delivered token URL (out-of-band via WhatsApp)
    portal_resp = client.get(f"/portal/p/{student.access_token}")
    assert portal_resp.status_code == 200
    assert b"Rohan Verma" in portal_resp.data


def test_parent_magic_link_multiple_siblings(client, db):
    """Test parent requesting link with multiple enrolled children (siblings).

    Verifies student identities remain private and unexposed to public HTTP callers.
    """
    teacher = _make_teacher(db, username="teacher_sibs@test.com")
    course = CourseClass(grade_level=9, subject="English", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Batch 9B", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    s1 = StudentProfile(
        name="Aarav Gupta",
        age=14,
        batch_id=batch.id,
        parent_phone="+919988776655",
        family_access_code="STU-112233",
        account_status="active"
    )
    s2 = StudentProfile(
        name="Diya Gupta",
        age=12,
        batch_id=batch.id,
        parent_phone="+919988776655",
        family_access_code="STU-445566",
        account_status="active"
    )
    db.session.add_all([s1, s2])
    db.session.commit()

    resp = client.post("/api/auth/parent/request-link", json={"phone": "+91 99887 76655"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert "portal_url" not in data
    assert "students" not in data
    assert data["masked_phone"] == "+91 99*** ***55"

    # Both students in DB have access tokens ready for WhatsApp dispatch
    db.session.refresh(s1)
    db.session.refresh(s2)
    assert s1.access_token is not None
    assert s2.access_token is not None


def test_parent_magic_link_validations(client, db):
    """Test phone validation edge cases and 404 for un-enrolled numbers."""
    # Empty phone
    resp_empty = client.post("/api/auth/parent/request-otp", json={"phone": ""})
    assert resp_empty.status_code == 400
    assert "Please enter your mobile number" in resp_empty.get_json()["error"]

    # Invalid length
    resp_short = client.post("/api/auth/parent/request-otp", json={"phone": "123"})
    assert resp_short.status_code == 400

    # Number not linked to any student
    resp_not_found = client.post("/api/auth/parent/request-otp", json={"phone": "9999999999"})
    assert resp_not_found.status_code == 404
    assert "No enrolled student found" in resp_not_found.get_json()["error"]


def test_parent_login_via_family_access_code(client, db):
    """Test parent login and portal lookup using Family Access Code."""
    teacher = _make_teacher(db, username="teacher_fac@test.com")
    course = CourseClass(grade_level=12, subject="Physics", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Physics Elite", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    code = "B6A058FC"
    student = StudentProfile(
        name="Ananya Sharma",
        age=17,
        batch_id=batch.id,
        parent_phone="+919123456789",
        family_access_code=code,
        account_status="active"
    )
    db.session.add(student)
    db.session.commit()

    # 1. Login via lowercase family access code in request-otp
    resp = client.post("/api/auth/parent/request-otp", json={"phone": "b6a058fc"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["student_name"] == "Ananya Sharma"
    assert data["family_access_code"] == code

    # 2. Access public portal directly via family access code
    portal_resp = client.get(f"/portal/p/{code}")
    assert portal_resp.status_code == 200
    assert b"Ananya Sharma" in portal_resp.data

    # 3. Access parent API directly via family access code
    api_resp = client.get(f"/api/portal/parent/{code}")
    assert api_resp.status_code == 200
    assert api_resp.get_json()["student_name"] == "Ananya Sharma"


def test_parent_login_legacy_student_resolution(client, db):
    """Test parent login gracefully handles legacy Student records without throwing AttributeError."""
    from app.models.student import Student

    teacher = _make_teacher(db, username="teacher_legacy@test.com")
    course = CourseClass(grade_level=8, subject="Math", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    legacy_student = Student(
        name="Karan Patel",
        roll_number="STU-LEGACY-01",
        course_id=course.id,
        parent_phone="+919811223344"
    )
    db.session.add(legacy_student)
    db.session.commit()

    # Try requesting access link with the legacy student's phone number (Solution A)
    resp = client.post("/api/auth/parent/request-otp", json={"phone": "9811223344"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["masked_phone"] == "+91 98*** ***44"
    assert "student_name" not in data
    # Verify StudentProfile was resolved and access token generated
    sp = StudentProfile.query.filter_by(name="Karan Patel").first()
    assert sp is not None
    assert sp.access_token is not None
    portal_resp = client.get(f"/portal/p/{sp.access_token}")
    assert portal_resp.status_code == 200
    assert b"Karan Patel" in portal_resp.data


