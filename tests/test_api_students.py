from app.models.user import User
from app.models.course import CourseClass, Batch
from app.models.student import Student, StudentProfile

def _make_teacher(db, *, username="teacher_api_students@test.com", plan_type="enterprise"):
    from werkzeug.security import generate_password_hash
    teacher = User(
        username=username,
        password_hash=generate_password_hash("pass1234"),
        role="teacher",
        plan_type=plan_type,
        is_verified=True,
        is_approved=True,
        ai_credits=10
    )
    db.session.add(teacher)
    db.session.flush()
    return teacher

def _login_as(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)

def test_create_student_unauthenticated(client, db):
    resp = client.post("/api/students", json={
        "name": "Jane Doe",
        "classId": 1
    })
    assert resp.status_code == 302  # Flask-Login redirect

def test_create_student_missing_fields(client, db):
    teacher = _make_teacher(db, username="teacher_api_missing@test.com")
    _login_as(client, teacher)

    # Missing classId
    resp = client.post("/api/students", json={
        "name": "Jane Doe"
    })
    assert resp.status_code == 400
    assert resp.get_json()["message"] == "Missing required field: classId or student details"

    # Missing name
    resp = client.post("/api/students", json={
        "classId": 1
    })
    assert resp.status_code == 400
    assert resp.get_json()["message"] == "Missing required field: classId or student details"

def test_create_student_success_course(client, db):
    teacher = _make_teacher(db, username="teacher_api_success@test.com")
    course = CourseClass(grade_level=10, subject="Math", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    _login_as(client, teacher)
    resp = client.post("/api/students", json={
        "name": "Arjun Sharma",
        "roll_number": "Roll 12",
        "parent_phone": "+919876543210",
        "classId": course.id
    })
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["success"] is True
    assert "id" in data

    # Verify database insertion
    student = Student.query.filter_by(name="Arjun Sharma").first()
    assert student is not None
    assert student.name == "Arjun Sharma"
    assert student.roll_number == "Roll 12"
    assert student.parent_phone == "+919876543210"
    assert student.course_id == course.id
    assert db.session.get(StudentProfile, data["id"]).name == "Arjun Sharma"

def test_create_student_success_batch(client, db):
    teacher = _make_teacher(db, username="teacher_api_batch@test.com")
    course = CourseClass(grade_level=11, subject="Chemistry", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Morning Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    _login_as(client, teacher)
    resp = client.post("/api/students", json={
        "name": "Malavika Roy",
        "age": 15,
        "roll_number": "Roll 24",
        "parent_whatsapp": "+919988776655",
        "classId": batch.id
    })
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["success"] is True

    # Verify StudentProfile insertion
    sp = db.session.get(StudentProfile, data["id"])
    assert sp is not None
    assert sp.name == "Malavika Roy"
    assert sp.age == 15
    assert sp.batch_id == batch.id
    assert sp.account_status == "pending"

def test_create_student_conflict(client, db):
    teacher = _make_teacher(db, username="teacher_api_conflict@test.com")
    course = CourseClass(grade_level=12, subject="Biology", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    existing_student = Student(name="Neha Singh", course_id=course.id)
    db.session.add(existing_student)
    db.session.commit()

    _login_as(client, teacher)
    resp = client.post("/api/students", json={
        "name": "Neha Singh",
        "classId": course.id
    })
    assert resp.status_code == 409
    assert "already enrolled" in resp.get_json()["message"]

def test_create_student_unauthorized(client, db):
    teacher1 = _make_teacher(db, username="teacher_api_u1@test.com")
    teacher2 = _make_teacher(db, username="teacher_api_u2@test.com")
    course = CourseClass(grade_level=12, subject="English", user_id=teacher1.id)
    db.session.add(course)
    db.session.commit()

    # Log in as teacher2 and attempt to enroll student in teacher1's course
    _login_as(client, teacher2)
    resp = client.post("/api/students", json={
        "name": "Infiltrator Student",
        "classId": course.id
    })
    assert resp.status_code == 403
