"""Overdue fee reminders: days 3, 7 and 14, then stop (audit point 6)."""
import datetime

from app.models.course import Batch, CourseClass
from app.models.finance import FeeLedger
from app.models.student import StudentProfile
from app.models.user import User
from services.fee_reminder_schedule import is_due_for_reminder


class _L:
    def __init__(self, due, count=0, last=None, status="unpaid"):
        self.status = status
        self.due_date = due
        self.created_at = None
        self.reminder_count = count
        self.last_reminded_at = last


def test_schedule_days():
    due = datetime.date(2026, 12, 1)
    day = lambda n: due + datetime.timedelta(days=n)  # noqa: E731
    assert not is_due_for_reminder(_L(due), day(2))
    assert is_due_for_reminder(_L(due), day(3))
    first = datetime.datetime.combine(day(3), datetime.time(9))
    assert not is_due_for_reminder(_L(due, 1, first), day(4))
    assert is_due_for_reminder(_L(due, 1, first), day(7))
    second = datetime.datetime.combine(day(7), datetime.time(9))
    assert not is_due_for_reminder(_L(due, 2, second), day(13))
    assert is_due_for_reminder(_L(due, 2, second), day(14))
    third = datetime.datetime.combine(day(14), datetime.time(9))
    assert not is_due_for_reminder(_L(due, 3, third), day(40))
    assert not is_due_for_reminder(_L(due, status="confirmed"), day(10))


def test_missed_days_catch_up_without_bunching():
    due = datetime.date(2026, 10, 1)
    # n8n was down; fee is 60 days overdue and never reminded.
    assert is_due_for_reminder(_L(due), datetime.date(2026, 11, 30))
    last = datetime.datetime(2026, 11, 30, 9)
    assert not is_due_for_reminder(_L(due, 1, last), datetime.date(2026, 12, 2))
    assert is_due_for_reminder(_L(due, 1, last), datetime.date(2026, 12, 4))


def test_endpoint_returns_each_fee_once_per_step(client, db, monkeypatch):
    monkeypatch.setenv("N8N_INTERNAL_SECRET", "test-token-123")
    t = User(username="fee_sched_t@test.com", password_hash="x", role="teacher")
    db.session.add(t)
    db.session.commit()
    c = CourseClass(grade_level=8, subject="Maths", user_id=t.id)
    db.session.add(c)
    db.session.commit()
    b = Batch(name="A", course_class_id=c.id)
    db.session.add(b)
    db.session.commit()
    sp = StudentProfile(name="Rahul", batch_id=b.id, family_access_code="FS1", parent_phone="+919800000009")
    db.session.add(sp)
    db.session.commit()
    ledger = FeeLedger(class_id=c.id, student_profile_id=sp.id, month_year="2026-12",
                       amount_due=1500, status="unpaid",
                       due_date=datetime.date.today() - datetime.timedelta(days=3))
    db.session.add(ledger)
    db.session.commit()

    headers = {"X-N8N-Internal-Token": "test-token-123"}
    first = client.get("/api/n8n/overdue-fees", headers=headers).get_json()
    assert first["count"] == 1
    row = first["fees"][0]
    assert row["student_name"] == "Rahul"
    assert row["amount_inr"] == 1500
    assert row["reminder_number"] == 1
    assert row["due_date"]

    again = client.get("/api/n8n/overdue-fees", headers=headers).get_json()
    assert again["count"] == 0
    assert db.session.get(FeeLedger, ledger.id).reminder_count == 1
