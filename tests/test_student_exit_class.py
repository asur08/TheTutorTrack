import pytest
import datetime
from unittest.mock import MagicMock
from werkzeug.security import generate_password_hash

from app.models.user import User
from app.models.institute import InstituteTeacher
from app.models.course import CourseClass, Batch
from app.models.student import StudentProfile
from app.models.assessment import Score, Exam
from app.models.attendance import Attendance, ClassSession
from app.services import InstituteService

def _make_teacher(db, username):
    teacher = User(
        username=username,
        password_hash=generate_password_hash("test-pass"),
        role="teacher",
        is_verified=True,
        is_approved=True,
    )
    db.session.add(teacher)
    db.session.commit()
    return teacher

def _make_student(db, username):
    student = User(
        username=username,
        password_hash=generate_password_hash("test-pass"),
        role="student",
        is_verified=True,
        is_approved=True,
        student_code="STUD-" + username.split("@")[0].upper()
    )
    db.session.add(student)
    db.session.commit()
    return student

def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)

def _login_pin(client, student_user, student_profile):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(student_user.id)
        sess["student_profile_id"] = student_profile.id
        sess["student_profile_name"] = student_profile.name

def test_exit_class_pin_login(client, db):
    # Setup institute, teacher, class, batch
    teacher = _make_teacher(db, "teacher_pin@test.com")
    inst = InstituteService.create_institute("PIN Inst", teacher.id)
    course = CourseClass(grade_level=10, subject="Math", user_id=teacher.id, institute_id=inst.id)
    db.session.add(course)
    db.session.commit()

    batch = Batch(name="Class A", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()

    # Create Exam
    exam = Exam(batch_id=batch.id, name="Midterm", date=datetime.date.today(), total_marks=100)
    db.session.add(exam)

    # Create ClassSession
    session_obj = ClassSession(batch_id=batch.id, date=datetime.date.today(), label="Lesson 1")
    db.session.add(session_obj)
    db.session.commit()

    # Create StudentProfile
    profile = StudentProfile(
        name="PIN Student",
        batch_id=batch.id,
        family_access_code="FAC-12345",
        student_pin=generate_password_hash("1234"),
        account_status="active",
        institute_id=inst.id
    )
    db.session.add(profile)
    db.session.commit()

    # Create dynamic PIN login student user
    student_user = User(
        username=f"student_{profile.id}@thetutortrack.com",
        password_hash=generate_password_hash("random"),
        role="student",
        is_verified=True,
        is_approved=True,
        linked_teacher_id=teacher.id,
        linked_batch_id=batch.id,
        student_code=profile.family_access_code
    )
    db.session.add(student_user)
    db.session.commit()

    # Link profile to student_user
    profile.parent_id = student_user.id
    db.session.commit()

    # Add child records that must survive
    score = Score(exam_id=exam.id, student_id=profile.id, marks_obtained=90)
    db.session.add(score)

    attendance = Attendance(session_id=session_obj.id, student_id=profile.id, is_present=True)
    db.session.add(attendance)
    db.session.commit()

    # Log in as the PIN student
    _login_pin(client, student_user, profile)

    # Exit Class
    resp = client.post('/student/exit-class')
    assert resp.status_code == 302
    assert '/login' in resp.headers.get('Location', '')

    # Leaving cuts the link; the teacher keeps the child's history.
    kept = db.session.get(StudentProfile, profile.id)
    assert kept is not None
    assert kept.parent_id is None and kept.student_user_id is None
    assert db.session.get(User, student_user.id).linked_batch_id is None
    assert Score.query.filter_by(student_id=profile.id).count() == 1
    assert Attendance.query.filter_by(student_id=profile.id).count() == 1

def test_exit_class_self_registered(client, db):
    # Setup institute, teacher, class, batch
    teacher = _make_teacher(db, "teacher_self@test.com")
    inst = InstituteService.create_institute("Self Inst", teacher.id)
    course = CourseClass(grade_level=10, subject="Science", user_id=teacher.id, institute_id=inst.id)
    db.session.add(course)
    db.session.commit()

    batch = Batch(name="Class B", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()

    # Create Exam
    exam = Exam(batch_id=batch.id, name="Final", date=datetime.date.today(), total_marks=100)
    db.session.add(exam)
    db.session.commit()

    # Create self-registered student
    student_user = _make_student(db, "student_self@test.com")
    student_user.linked_teacher_id = teacher.id
    student_user.linked_batch_id = batch.id
    student_user.linked_at = datetime.datetime.now(datetime.UTC)
    db.session.commit()

    profile = StudentProfile(
        name="Self Student",
        batch_id=batch.id,
        parent_id=student_user.id,
        family_access_code="FAC-54321",
        account_status="active",
        institute_id=inst.id
    )
    db.session.add(profile)
    db.session.commit()

    # Add child records
    score = Score(exam_id=exam.id, student_id=profile.id, marks_obtained=85)
    db.session.add(score)
    db.session.commit()

    # Log in as the self-registered student
    _login_pin(client, student_user, profile)

    # Exit Class
    resp = client.post('/student/exit-class')
    assert resp.status_code == 302
    assert '/student-dashboard' in resp.headers.get('Location', '')

    # The record stays with the teacher but no longer belongs to this login.
    kept = db.session.get(StudentProfile, profile.id)
    assert kept is not None and kept.parent_id is None

    # User object should not be deleted, but linked fields should be reset
    refreshed_user = db.session.get(User, student_user.id)
    assert refreshed_user is not None
    assert refreshed_user.linked_batch_id is None
    assert refreshed_user.linked_teacher_id is None
    assert refreshed_user.linked_at is None
    assert Score.query.filter_by(student_id=profile.id).count() == 1

def test_teacher_signup_with_join_code_requests_approval(client, db):
    # Setup institute, teacher to get join code
    admin = _make_teacher(db, "admin_join@test.com")
    inst = InstituteService.create_institute("Join Code Inst", admin.id)

    join_code = inst.join_code
    assert join_code is not None

    # Sign up new teacher with join code
    resp_signup = client.post('/signup', data={
        'username': 'new_teacher@test.com',
        'password': 'Password123',
        'role': 'teacher',
        'display_name': 'New Teacher',
        'join_code': join_code
    }, follow_redirects=False)

    assert resp_signup.status_code == 302
    # Verify redirects to verification page passing join code
    assert '/verify/' in resp_signup.headers.get('Location', '')
    assert f'join_code={join_code}' in resp_signup.headers.get('Location', '')

    # Get user object
    user = User.query.filter_by(username='new_teacher@test.com').first()
    assert user is not None
    assert user.is_verified is False
    assert user.otp_code is not None

    # Simulate OTP verification
    resp_verify = client.post(
        f'/verify/{user.id}?join_code={join_code}',
        data={'otp': user.otp_code},
        follow_redirects=False
    )
    assert resp_verify.status_code == 302
    assert '/login' in resp_verify.headers.get('Location', '')
    assert 'join-code' in resp_verify.headers.get('Location', '')  # asked there, after login

    # Verify user is verified and auto-mapped
    db.session.refresh(user)
    assert user.is_verified is True
    # A code in a link never joins, or even asks, by itself.
    assert user.primary_institute_id is None
    membership = InstituteTeacher.query.filter_by(institute_id=inst.id, user_id=user.id).first()
    assert membership is None
    from app.models.institute import InstituteJoinRequest
    req = InstituteJoinRequest.query.filter_by(institute_id=inst.id, user_id=user.id).first()
    assert req is None

@pytest.mark.usefixtures("institutes_on")
def test_teacher_google_oauth_with_join_code_requests_approval(client, db, monkeypatch):
    # Setup institute, teacher to get join code
    admin = _make_teacher(db, "admin_oauth@test.com")
    inst = InstituteService.create_institute("OAuth Inst", admin.id)
    join_code = inst.join_code

    # Set up session for Google OAuth
    with client.session_transaction() as sess:
        sess['oauth_role'] = 'teacher'
        sess['oauth_join_code'] = join_code

    # Mock the oauth client in blueprints.auth
    import app as application
    mock_oauth = MagicMock()
    mock_oauth.authorize_access_token.return_value = {
        'userinfo': {
            'sub': 'g-1',
            'email': 'oauth-teacher@test.com',
            'name': 'OAuth Teacher'
        }
    }

    monkeypatch.setattr(application, "google_oauth", mock_oauth)

    # Call google callback endpoint
    resp = client.get('/auth/google/callback')
    assert resp.status_code == 302
    assert 'join-code' in resp.headers.get('Location', '')  # the teacher decides there

    # Verify teacher is created and auto-mapped
    user = User.query.filter_by(username='oauth-teacher@test.com').first()
    assert user is not None
    assert user.role == 'teacher'
    # A code in a link never joins, or even asks, by itself.
    assert user.primary_institute_id is None
    membership = InstituteTeacher.query.filter_by(institute_id=inst.id, user_id=user.id).first()
    assert membership is None
    from app.models.institute import InstituteJoinRequest
    req = InstituteJoinRequest.query.filter_by(institute_id=inst.id, user_id=user.id).first()
    assert req is None
