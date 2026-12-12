"""A family code must only ever log someone in as a parent.

Attack this guards against (hole #3): a teacher enrols a child using their own
phone number as the parent phone (common when testing). Anyone holding that
child's family code then calls the parent login, the server looks up "a user
with this phone number", finds the teacher, and logs the caller in AS THE
TEACHER, with full access to every class, student and fee record.
"""
import pytest

from app.extensions import db
from app.models import CourseClass, StudentProfile, User

TEACHER_PHONE = "+919812345678"


@pytest.fixture()
def teacher_and_child(app):
    from services.enrollment_service import enroll_student_to_course

    teacher = User(username="victim_teacher@test.com", password_hash="x", role="teacher",
                   is_verified=True, plan_type="enterprise", phone_number=TEACHER_PHONE)
    db.session.add(teacher)
    db.session.commit()
    course = CourseClass(grade_level=8, subject="Maths", user_id=teacher.id)
    db.session.add(course)
    db.session.commit()
    # Teacher tests enrolment with their own number as the parent phone.
    enroll_student_to_course(teacher, course, "Test Child", parent_phone=TEACHER_PHONE)
    child = StudentProfile.query.filter_by(name="Test Child").one()
    return teacher, child


def _whoami(client):
    with client.session_transaction() as sess:
        return sess.get("_user_id")


def test_family_code_does_not_log_in_as_teacher(client, teacher_and_child):
    teacher, child = teacher_and_child
    resp = client.post("/api/auth/parent/request-otp", json={"code": child.family_access_code})
    assert resp.status_code == 200
    logged_in_as = _whoami(client)
    assert logged_in_as is not None
    assert str(logged_in_as) != str(teacher.id)
    user = db.session.get(User, int(logged_in_as))
    assert user.role == "parent"


@pytest.mark.parametrize("role", ["teacher", "admin", "student"])
def test_family_code_ignores_non_parent_linked_account(client, app, role):
    """Even if a child's parent link points at a non-parent account, the family code
    must not log in as that account."""
    from services.enrollment_service import enroll_student_to_course

    owner = User(username=f"owner_{role}@test.com", password_hash="x", role="teacher",
                 is_verified=True, plan_type="enterprise")
    other = User(username=f"linked_{role}@test.com", password_hash="x", role=role, is_verified=True)
    db.session.add_all([owner, other])
    db.session.commit()
    course = CourseClass(grade_level=7, subject="Science", user_id=owner.id)
    db.session.add(course)
    db.session.commit()
    enroll_student_to_course(owner, course, f"Linked Child {role}", parent_phone="+919800000111")
    child = StudentProfile.query.filter_by(name=f"Linked Child {role}").one()
    child.parent_id = other.id
    db.session.commit()

    resp = client.post("/api/auth/parent/request-otp", json={"code": child.family_access_code})
    assert resp.status_code == 200
    logged_in_as = _whoami(client)
    assert str(logged_in_as) != str(other.id)
    assert db.session.get(User, int(logged_in_as)).role == "parent"


def test_family_code_reuses_real_parent_account(client, app):
    """A genuine parent account with the same phone is still reused (no duplicates)."""
    from services.enrollment_service import enroll_student_to_course

    teacher = User(username="t_reuse@test.com", password_hash="x", role="teacher",
                   is_verified=True, plan_type="enterprise")
    parent = User(username="real_parent@test.com", password_hash="x", role="parent",
                  is_verified=True, phone_number="+919811122233")
    db.session.add_all([teacher, parent])
    db.session.commit()
    course = CourseClass(grade_level=6, subject="English", user_id=teacher.id)
    db.session.add(course)
    db.session.commit()
    enroll_student_to_course(teacher, course, "Real Child", parent_phone="+919811122233")
    child = StudentProfile.query.filter_by(name="Real Child").one()

    resp = client.post("/api/auth/parent/request-otp", json={"code": child.family_access_code})
    assert resp.status_code == 200
    assert str(_whoami(client)) == str(parent.id)
