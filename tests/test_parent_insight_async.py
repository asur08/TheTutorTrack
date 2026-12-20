"""Parent dashboard draws without waiting for AI; the summary comes from a
separate call and is cached for a day (audit point 11)."""
from unittest.mock import patch

from app.models.course import Batch, CourseClass
from app.models.student import StudentProfile
from app.models.user import User


def _setup(db, deep=True):
    teacher = User(username="pi_teacher@test.com", password_hash="x", role="teacher")
    parent = User(username="pi_parent@test.com", password_hash="x", role="parent",
                  consent_granted=True, ai_credits=10)
    db.session.add_all([teacher, parent])
    db.session.commit()
    c = CourseClass(grade_level=7, subject="English", user_id=teacher.id)
    db.session.add(c)
    db.session.commit()
    b = Batch(name="A", course_class_id=c.id)
    db.session.add(b)
    db.session.commit()
    child = StudentProfile(name="Meera", batch_id=b.id, parent_id=parent.id,
                           family_access_code="PI1", has_deep_insight=deep)
    db.session.add(child)
    db.session.commit()
    return parent.id, child.id


def _login(client, uid):
    with client.session_transaction() as s:
        s["_user_id"] = str(uid)


def test_dashboard_does_not_call_ai(client, db):
    parent_id, child_id = _setup(db)
    _login(client, parent_id)
    with patch("blueprints.parent.call_gemini") as ai:
        resp = client.get("/parent/dashboard")
    assert resp.status_code == 200
    ai.assert_not_called()
    assert f"/parent/insight/{child_id}".encode() in resp.data


def test_insight_endpoint_caches_for_a_day(client, db):
    parent_id, child_id = _setup(db)
    _login(client, parent_id)
    with patch("blueprints.parent.call_gemini", return_value="Meera is doing well.") as ai:
        first = client.get(f"/parent/insight/{child_id}").get_json()
        second = client.get(f"/parent/insight/{child_id}").get_json()
    assert first == {"insight": "Meera is doing well.", "cached": False}
    assert second["cached"] is True
    assert ai.call_count == 1
    with patch("blueprints.parent.call_gemini") as ai:
        page = client.get("/parent/dashboard")
    ai.assert_not_called()
    assert b"Meera is doing well." in page.data


def test_insight_needs_the_paid_unlock(client, db):
    parent_id, child_id = _setup(db, deep=False)
    _login(client, parent_id)
    with patch("blueprints.parent.call_gemini") as ai:
        resp = client.get(f"/parent/insight/{child_id}")
    assert resp.status_code == 402
    ai.assert_not_called()
