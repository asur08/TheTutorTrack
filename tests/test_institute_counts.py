"""Institute dashboard, analytics and fee pages compute the right numbers
with database counts (audit point 14), and the fee list shows names."""
import datetime

from werkzeug.security import generate_password_hash

from app.models import (Attendance, Batch, ClassSession, CourseClass, Exam,
                        FeeLedger, Score, StudentProfile, User)
from app.services import InstituteService

import pytest

pytestmark = pytest.mark.usefixtures("institutes_on")


def _setup(db):
    admin = User(username="count_admin", password_hash=generate_password_hash("x"),
                 role="teacher", plan_type="starter", is_verified=True, is_approved=True)
    db.session.add(admin)
    db.session.commit()
    inst = InstituteService.create_institute("Count Inst", admin.id)
    course = CourseClass(grade_level=9, subject="Science", user_id=admin.id,
                         institute_id=inst.id, class_code="CNT9")
    db.session.add(course)
    db.session.commit()
    batch = Batch(name="A", course_class_id=course.id, institute_id=inst.id)
    db.session.add(batch)
    db.session.commit()
    s1 = StudentProfile(name="Asha", batch_id=batch.id, institute_id=inst.id, family_access_code="CNT1")
    s2 = StudentProfile(name="Binu", batch_id=batch.id, institute_id=inst.id, family_access_code="CNT2")
    db.session.add_all([s1, s2])
    db.session.commit()
    sess = ClassSession(batch_id=batch.id, date=datetime.date(2026, 12, 1))
    db.session.add(sess)
    db.session.commit()
    db.session.add_all([
        Attendance(session_id=sess.id, student_id=s1.id, is_present=True, institute_id=inst.id),
        Attendance(session_id=sess.id, student_id=s2.id, is_present=False, institute_id=inst.id),
    ])
    exam = Exam(batch_id=batch.id, name="Unit 1", date=datetime.date(2026, 12, 2),
                total_marks=50, institute_id=inst.id)
    db.session.add(exam)
    db.session.commit()
    db.session.add_all([
        Score(exam_id=exam.id, student_id=s1.id, marks_obtained=40, institute_id=inst.id),
        Score(exam_id=exam.id, student_id=s2.id, marks_obtained=30, institute_id=inst.id),
    ])
    db.session.add_all([
        FeeLedger(student_profile_id=s1.id, class_id=course.id, month_year="2026-12",
                  amount_due=1000, status="confirmed", institute_id=inst.id),
        FeeLedger(student_profile_id=s2.id, class_id=course.id, month_year="2026-12",
                  amount_due=1000, status="unpaid", institute_id=inst.id),
    ])
    db.session.commit()
    return admin.id


def _login(client, uid):
    with client.session_transaction() as s:
        s["_user_id"] = str(uid)


def test_dashboard_numbers(client, db):
    _login(client, _setup(db))
    html = client.get("/institute/dashboard").get_data(as_text=True)
    assert "50%" in html  # attendance 1 of 2 and fee collection 1000 of 2000
    assert "₹1,000" in html


def test_analytics_numbers(client, db):
    _login(client, _setup(db))
    resp = client.get("/institute/analytics")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "70%" in html  # (80% + 60%) / 2


def test_fee_list_shows_student_names(client, db):
    _login(client, _setup(db))
    html = client.get("/institute/fees").get_data(as_text=True)
    assert "Asha" in html and "Binu" in html
    assert "Unknown Student" not in html
    assert "50%" in html
