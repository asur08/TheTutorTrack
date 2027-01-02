from app.models.user import User
from app.models.course import CourseClass, Batch
from app.models.student import Student, StudentProfile
from app.models.assessment import Exam, Score
from unittest.mock import MagicMock

def _make_teacher(db, *, username="teacher_ai_insight@test.com", ai_credits=10):
    from werkzeug.security import generate_password_hash
    teacher = User(
        username=username,
        password_hash=generate_password_hash("pass1234"),
        role="teacher",
        plan_type="enterprise",
        is_verified=True,
        is_approved=True,
        ai_credits=ai_credits
    )
    db.session.add(teacher)
    db.session.flush()
    return teacher

def _login_as(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)

def test_ai_insight_unauthenticated(client, db):
    teacher = _make_teacher(db, username="teacher_ai_unauth@test.com", ai_credits=5)
    course = CourseClass(grade_level=12, subject="Physics", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()
    student = Student(name="John Unauth", course_id=course.id)
    db.session.add(student)
    db.session.commit()

    resp = client.post(f"/ai_insight/{student.id}")
    assert resp.status_code == 302 # Redirect to login

def test_ai_insight_endpoint(client, db, monkeypatch):
    # Setup mock Gemini client
    mock_gemini = MagicMock()
    mock_response = MagicMock()
    mock_response.text = "Mocked AI performance insight: improving in algebra."
    mock_gemini.models.generate_content.return_value = mock_response

    # Patch the app's gemini_client
    import app
    monkeypatch.setattr(app, "gemini_client", mock_gemini)

    # Create test data
    teacher = _make_teacher(db, username="teacher_ai_1@test.com", ai_credits=5)

    course = CourseClass(
        grade_level=12,
        subject="Physics",
        user_id=teacher.id
    )
    db.session.add(course)
    db.session.flush()

    batch = Batch(
        name="Batch A",
        course_class_id=course.id
    )
    db.session.add(batch)
    db.session.flush()

    student = StudentProfile(name="John Doe", batch_id=batch.id, family_access_code="TT-AI0001")
    db.session.add(student)
    db.session.flush()

    # Add a mark
    import datetime
    exam = Exam(batch_id=batch.id, name="Vectors", total_marks=100, date=datetime.date(2026, 5, 20))
    db.session.add(exam)
    db.session.flush()
    db.session.add(Score(exam_id=exam.id, student_id=student.id, marks_obtained=85))
    db.session.commit()

    # Access as teacher
    _login_as(client, teacher)
    resp = client.post(f"/ai_insight/{student.id}")
    assert resp.status_code == 200

    data = resp.get_json()
    assert "insight" in data
    assert data["insight"] == "Mocked AI performance insight: improving in algebra."

    # Verify credit deduction
    db.session.refresh(teacher)
    assert teacher.ai_credits == 4

def test_ai_insight_no_credits(client, db):
    teacher = _make_teacher(db, username="teacher_ai_2@test.com", ai_credits=0)

    course = CourseClass(
        grade_level=12,
        subject="Physics",
        user_id=teacher.id
    )
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Batch A", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = StudentProfile(name="No Credit Student", batch_id=batch.id, family_access_code="TT-AI0001")
    db.session.add(student)
    db.session.flush()

    # Add a mark to prevent 404 (no records) in the API
    import datetime
    exam = Exam(batch_id=batch.id, name="Vectors", total_marks=100, date=datetime.date(2026, 5, 20))
    db.session.add(exam)
    db.session.flush()
    db.session.add(Score(exam_id=exam.id, student_id=student.id, marks_obtained=85))
    db.session.commit()

    _login_as(client, teacher)
    resp = client.post(f"/ai_insight/{student.id}")
    assert resp.status_code == 402
    data = resp.get_json()
    assert "error" in data
    assert "used all your AI credits" in data["error"]
