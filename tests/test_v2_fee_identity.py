"""A fee must only ever be shown to the family it belongs to."""
import datetime

from app.models import Batch, CourseClass, FeeLedger, StudentProfile, User
from app.utils import fee_month_key, whatsapp_chat_link


def _user(db, email, role="teacher"):
    u = User(username=email, password_hash="x", role=role, display_name=email.split("@")[0])
    db.session.add(u)
    db.session.flush()
    return u


def _class(db, teacher):
    c = CourseClass(grade_level=10, subject="Maths", user_id=teacher.id, monthly_fee=1500)
    db.session.add(c)
    db.session.flush()
    b = Batch(name="Evening", course_class_id=c.id)
    db.session.add(b)
    db.session.flush()
    return c, b


def test_fee_lookup_never_mixes_user_ids_with_profile_ids(app, db):
    teacher = _user(db, "t@example.com")
    parent = _user(db, "p@example.com", "parent")
    c, b = _class(db, teacher)
    # The bystander's profile id equals the parent's *user* id.
    bystander = StudentProfile(id=parent.id, name="Meera", batch_id=b.id, family_access_code="AAA111")
    child = StudentProfile(id=99, name="Aarav", batch_id=b.id, parent_id=parent.id, family_access_code="BBB222")
    db.session.add_all([bystander, child])
    db.session.flush()
    new = FeeLedger(class_id=c.id, student_profile_id=child.id, student_id=parent.id, month_year="December 2026", amount_due=1500)
    old = FeeLedger(class_id=c.id, student_id=parent.id, month_year="November 2026", amount_due=1500)
    db.session.add_all([new, old])
    db.session.commit()

    def fees(p):
        return {f.month_year for f in FeeLedger.query.filter(FeeLedger.belongs_to_profile(p))}

    assert fees(child) == {"December 2026", "November 2026"}
    assert fees(bystander) == set()
    assert new.payer_name == "Aarav"
    assert old.payer_name == "p"


def test_month_labels_sort_by_date_not_alphabet():
    labels = ["October 2026", "December 2026", "November 2026", "January 2027"]
    assert sorted(labels, key=fee_month_key) == ["October 2026", "November 2026", "December 2026", "January 2027"]
    assert fee_month_key("rubbish") == datetime.date.min


def test_whatsapp_link_needs_a_real_number():
    assert whatsapp_chat_link("98765 00001", "Hi & bye") == "https://wa.me/919876500001?text=Hi%20%26%20bye"
    assert whatsapp_chat_link("+91 98765 00001", "x").startswith("https://wa.me/919876500001")
    assert whatsapp_chat_link("12345", "x") is None
    assert whatsapp_chat_link(None, "x") is None
