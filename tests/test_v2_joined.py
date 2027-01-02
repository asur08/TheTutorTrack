"""Rules that span the V2 pieces: classes, topics and payment history."""
import pytest

from app.models import Batch, CourseClass, FeeLedger, StudentProfile, SyllabusTopic, Topic, User


@pytest.fixture()
def teacher(client, db):
    u = User(username="t@example.com", password_hash="x", role="teacher", display_name="Priya",
             is_verified=True, is_approved=True, plan_type="enterprise", has_completed_onboarding=True,
             has_completed_profile_onboarding=True)
    db.session.add(u)
    db.session.commit()
    with client.session_transaction() as s:
        s["_user_id"] = str(u.id)
        s["_fresh"] = True
    return u


def _class_with_payment(db, teacher):
    c = CourseClass(grade_level=10, subject="Maths", user_id=teacher.id, monthly_fee=1500)
    db.session.add(c)
    db.session.flush()
    b = Batch(name="Evening", course_class_id=c.id)
    db.session.add(b)
    db.session.flush()
    p = StudentProfile(name="Aarav", batch_id=b.id, family_access_code="AAA111")
    db.session.add(p)
    db.session.flush()
    db.session.add(FeeLedger(class_id=c.id, student_profile_id=p.id, month_year="December 2026",
                             amount_due=1500, status="confirmed"))
    db.session.commit()
    return c.id, b.id


def test_two_subjects_for_the_same_class(client, db, teacher):
    for subject in ("Maths", "Science", " maths "):
        client.post("/create_course", data={"grade_level": "10", "subject": subject})
    assert sorted(c.subject for c in CourseClass.query.all()) == ["Maths", "Science"]
    page = client.get("/classes").get_data(as_text=True)
    assert page.count('id="class-card-10') == 2


@pytest.mark.parametrize("kind", ["class", "batch"])
def test_deleting_never_wipes_payments_silently(client, db, teacher, kind):
    class_id, batch_id = _class_with_payment(db, teacher)
    url = f"/teacher/class/delete/{class_id}" if kind == "class" else f"/batch/delete/{batch_id}"
    page = client.post(url, follow_redirects=True).get_data(as_text=True)
    assert "Nothing was deleted" in page and "confirm_fees" in page
    assert FeeLedger.query.count() == 1
    client.post(url, data={"confirm_fees": "1"})
    assert FeeLedger.query.count() == 0


def test_batch_chapter_does_not_toggle_the_class_chapter_with_the_same_id(client, db, teacher):
    class_id, batch_id = _class_with_payment(db, teacher)
    db.session.add_all([
        Topic(id=5, name="Class chapter", course_id=class_id),
        SyllabusTopic(id=5, topic_name="Batch chapter", batch_id=batch_id, status="pending", order_index=1),
    ])
    db.session.commit()
    client.post("/topic/5/toggle", data={"kind": "batch"})
    assert not db.session.get(Topic, 5).is_completed
    assert db.session.get(SyllabusTopic, 5).status == "completed"
    client.post("/topic/5/delete", data={"kind": "batch"})
    assert db.session.get(Topic, 5) is not None
    assert db.session.get(SyllabusTopic, 5) is None
