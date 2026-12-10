"""A roll number is typed by the teacher (often just "1", "2", ...), so it is not
a secret. It must never log anyone in or open a child's private portal."""
import pytest

from app.extensions import db
from app.models import CourseClass, StudentProfile, User


@pytest.fixture()
def enrolled_child(app):
    from services.enrollment_service import enroll_student_to_course

    teacher = User(username="roll_teacher@test.com", password_hash="x", role="teacher",
                   is_verified=True, plan_type="enterprise")
    db.session.add(teacher)
    db.session.commit()
    course = CourseClass(grade_level=8, subject="Maths", user_id=teacher.id)
    db.session.add(course)
    db.session.commit()
    enroll_student_to_course(teacher, course, "Roll Child", roll_number="1", parent_phone="+919876500001")
    return StudentProfile.query.filter_by(name="Roll Child").one()


def _logged_in(client):
    return "/login" not in (client.get("/dashboard").headers.get("Location") or "")


def test_roll_number_does_not_log_parent_in(client, enrolled_child):
    resp = client.post("/api/auth/parent/request-otp", json={"code": "1"})
    assert resp.status_code != 200
    assert enrolled_child.access_token not in resp.get_data(as_text=True)
    assert not _logged_in(client)


@pytest.mark.parametrize("url", ["/portal/p/1", "/api/portal/parent/1"])
def test_roll_number_does_not_open_portal(client, enrolled_child, url):
    assert client.get(url).status_code == 404


def test_family_access_code_still_logs_parent_in(client, enrolled_child):
    resp = client.post("/api/auth/parent/request-otp", json={"code": enrolled_child.family_access_code})
    assert resp.status_code == 200
    assert resp.get_json()["is_code"] is True
    assert _logged_in(client)
