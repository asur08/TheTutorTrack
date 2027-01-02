"""Fees, family pages and receipts: the money and privacy rules."""
import datetime

import pytest
from flask import g

from app.models import Batch, CourseClass, Enrollment, FeeLedger, StudentProfile, User
from app.models.attendance import Attendance, ClassSession
from app.services import whatsapp_service
from app.utils import current_fee_month
from services import class_fee_service


def _user(db, email, role="teacher", **extra):
    fields = {
        "username": email, "password_hash": "x", "role": role, "display_name": email.split("@")[0],
        "is_verified": True, "is_approved": True,
    }
    if role != "teacher":
        fields.update(has_completed_profile_onboarding=True, consent_granted=True, age=30)
    fields.update(extra)
    user = User(**{k: v for k, v in fields.items() if hasattr(User, k)})
    db.session.add(user)
    db.session.flush()
    return user


def _child(db, batch, name, **extra):
    child = StudentProfile(
        name=name, batch_id=batch.id, family_access_code=f"{name.upper():X<6}01",
        access_token=f"token-{name.lower()}-long", account_status="active", **extra,
    )
    db.session.add(child)
    db.session.flush()
    return child


def _fee(db, course, child, month="November 2026", status="unpaid", amount=1500, **extra):
    fee = FeeLedger(
        class_id=course.id, student_profile_id=child.id, month_year=month,
        amount_due=amount, status=status, **extra,
    )
    db.session.add(fee)
    db.session.flush()
    return fee


def _login(client, user):
    g.pop("_login_user", None)  # tests share one app context
    with client.session_transaction() as sess:
        sess.clear()
        sess["_user_id"] = str(user.id)


@pytest.fixture()
def sent(monkeypatch):
    """WhatsApp is set up, and every message is caught here."""
    messages = []

    def catch(**message):
        messages.append(message)
        return True

    monkeypatch.setattr(type(whatsapp_service), "can_send", property(lambda self: True))
    monkeypatch.setattr(whatsapp_service, "send_fee_payment_reminder", catch)
    monkeypatch.setattr(whatsapp_service, "send_fee_payment_confirmed", catch)
    return messages


@pytest.fixture()
def world(db):
    """One class; Aarav and Anika are siblings, Meera is another family."""
    teacher = _user(db, "teach@example.com", upi_id="teach@okaxis", whatsapp_extra_credits=50)
    parent = _user(db, "parent@example.com", "parent")
    course = CourseClass(grade_level=10, subject="Maths", user_id=teacher.id, monthly_fee=1500)
    db.session.add(course)
    db.session.flush()
    batch = Batch(name="Evening", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    class World:
        pass

    w = World()
    w.teacher, w.parent, w.course, w.batch = teacher, parent, course, batch
    w.aarav = _child(db, batch, "Aarav", parent_id=parent.id, parent_phone="+919800000001")
    w.anika = _child(db, batch, "Anika", parent_id=parent.id, parent_phone="+919800000001")
    w.meera = _child(db, batch, "Meera", parent_phone="+919800000002")
    db.session.commit()
    return w


# --- Raising fees ---------------------------------------------------------

def test_siblings_each_get_a_fee_and_the_parent_account_is_not_the_student(world, sent):
    result = class_fee_service.raise_classroom_fee_request(world.course, world.teacher, "December 2026")
    assert result["error"] is None and result["created_count"] == 3
    rows = FeeLedger.query.all()
    assert {r.student_profile_id for r in rows} == {world.aarav.id, world.anika.id, world.meera.id}
    assert all(r.student_id is None for r in rows)
    assert class_fee_service.raise_classroom_fee_request(world.course, world.teacher, "December 2026")["created_count"] == 0


def test_paid_and_waiting_families_are_not_messaged_and_amount_is_their_own(db, world, sent):
    _fee(db, world.course, world.aarav, "December 2026", "confirmed")
    _fee(db, world.course, world.anika, "December 2026", "claimed_paid")
    _fee(db, world.course, world.meera, "December 2026", amount=900)
    db.session.commit()
    result = class_fee_service.raise_classroom_fee_request(world.course, world.teacher, "December 2026")
    assert result["notified_count"] == 1
    assert [(m["student_name"], m["amount"], m["teacher_upi"]) for m in sent] == [("Meera", "900", "teach@okaxis")]


def test_nobody_is_messaged_when_saving_fails(world, sent, monkeypatch):
    monkeypatch.setattr(class_fee_service, "safe_commit", lambda: False)
    result = class_fee_service.raise_classroom_fee_request(world.course, world.teacher, "December 2026")
    assert result["error"] and result["created_count"] == 0
    assert sent == []


@pytest.mark.parametrize("month,amount", [
    ("December 2026", 0), ("December 2026", -5), ("December 2026", 1_000_001), ("rubbish", 1500), ("December 2026" * 9, 1500),
])
def test_bad_month_or_amount_creates_nothing(world, sent, month, amount):
    result = class_fee_service.raise_classroom_fee_request(world.course, world.teacher, month, amount_override=amount)
    assert result["error"]
    assert FeeLedger.query.count() == 0 and sent == []


def test_generate_dues_covers_students_without_a_child_record(client, db, world, sent):
    student = _user(db, "solo@example.com", "student")
    db.session.add(Enrollment(class_id=world.course.id, student_id=student.id, status="approved"))
    db.session.commit()
    _login(client, world.teacher)
    client.post("/teacher/generate_dues", data={"class_id": world.course.id})
    rows = FeeLedger.query.filter_by(month_year=current_fee_month()).all()
    assert len(rows) == 4
    assert [r.student_id for r in rows if r.student_profile_id is None] == [student.id]
    assert sent == []  # this button never sends messages


def test_not_configured_whatsapp_never_claims_it_sent(client, db, world, monkeypatch):
    for key in ("GUPSHUP_API_KEY", "GUPSHUP_APP_NAME", "GUPSHUP_SOURCE_NUMBER"):
        monkeypatch.delenv(key, raising=False)
    fee = _fee(db, world.course, world.meera)
    db.session.commit()
    result = class_fee_service.raise_classroom_fee_request(world.course, world.teacher, "December 2026")
    assert result["notified_count"] == 0
    ok, message = class_fee_service.nudge_student_fee(fee.id, world.teacher)
    assert not ok and "Open WhatsApp" in message


# --- The teacher's page ---------------------------------------------------

def test_teacher_pages_work_for_a_child_without_a_login(client, db, world, sent):
    fee = _fee(db, world.course, world.meera)
    db.session.commit()
    _login(client, world.teacher)
    page = client.get("/ledger")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "Meera" in html and "https://wa.me/919800000002" in html and "₹1,500" in html
    assert client.post(f"/api/ledger/remind/{fee.id}").status_code < 500
    assert client.get(f"/payment/{fee.id}").status_code < 500


def test_confirm_tells_the_right_family_the_right_amount(client, db, world, sent):
    fee = _fee(db, world.course, world.anika, status="claimed_paid", amount=1200)
    db.session.commit()
    _login(client, world.teacher)
    client.post(f"/teacher/confirm_payment/{fee.id}")
    client.post(f"/teacher/confirm_payment/{fee.id}")
    db.session.refresh(fee)
    assert fee.status == "confirmed" and fee.paid_at
    assert len(sent) == 1
    assert sent[0]["student_name"] == "Anika" and sent[0]["amount"] in ("1200", "1,200")


def test_confirm_survives_a_message_that_fails(client, db, world, monkeypatch):
    def boom(**_):
        raise RuntimeError("down")

    monkeypatch.setattr(type(whatsapp_service), "can_send", property(lambda self: True))
    monkeypatch.setattr(whatsapp_service, "send_fee_payment_confirmed", boom)
    fee = _fee(db, world.course, world.meera, status="claimed_paid")
    db.session.commit()
    _login(client, world.teacher)
    assert client.post(f"/teacher/confirm_payment/{fee.id}").status_code == 302
    db.session.refresh(fee)
    assert fee.status == "confirmed"


def test_another_teacher_cannot_touch_the_fees(client, db, world, sent):
    fee = _fee(db, world.course, world.meera, status="claimed_paid")
    other = _user(db, "other@example.com")
    db.session.commit()
    _login(client, other)
    client.post(f"/teacher/confirm_payment/{fee.id}")
    client.post(f"/teacher/reject_payment/{fee.id}")
    client.post("/teacher/mark_paid", data={"ledger_id": fee.id, "payment_method": "cash"})
    db.session.refresh(fee)
    assert fee.status == "claimed_paid"


def test_mark_paid_several_months_sends_one_note(client, db, world, sent):
    fees = [_fee(db, world.course, world.meera, m) for m in ("October 2026", "November 2026")]
    db.session.commit()
    _login(client, world.teacher)
    client.post("/teacher/mark_paid", data={"ledger_id": [f.id for f in fees], "payment_method": "cash"})
    assert {(f.status, f.payment_method) for f in FeeLedger.query.all()} == {("confirmed", "cash")}
    assert len(sent) == 1


# --- The family link ------------------------------------------------------

def test_family_link_to_receipt_journey(client, db, world, sent):
    fee = _fee(db, world.course, world.aarav)
    db.session.commit()
    link = f"/portal/p/{world.aarav.access_token}"

    html = client.get(link).get_data(as_text=True)
    assert "upi://pay?pa=teach@okaxis" in html and "am=1500" in html
    assert client.get(f"{link}/receipt/{fee.id}").status_code == 404

    client.post(f"{link}/fees/{fee.id}/paid", data={"reference": "UTR123"})
    db.session.refresh(fee)
    assert (fee.status, fee.transaction_ref) == ("claimed_paid", "UTR123")

    _login(client, world.teacher)
    assert "UTR123" in client.get("/ledger").get_data(as_text=True)
    client.post(f"/teacher/confirm_payment/{fee.id}")

    g.pop("_login_user", None)
    with client.session_transaction() as sess:
        sess.clear()
    receipt = client.get(f"{link}/receipt/{fee.id}")
    html = receipt.get_data(as_text=True)
    assert "Fee receipt" in html and f"REC-{fee.id}" in html and "₹1,500" in html
    assert "noindex" in receipt.headers["X-Robots-Tag"]


def test_family_link_only_reaches_its_own_child(client, db, world):
    sibling = _fee(db, world.course, world.anika)
    stranger = _fee(db, world.course, world.meera, "October 2026", "confirmed")
    db.session.commit()
    link = f"/portal/p/{world.aarav.access_token}"
    assert client.post(f"{link}/fees/{sibling.id}/paid").status_code == 404
    assert client.get(f"{link}/receipt/{stranger.id}").status_code == 404
    db.session.refresh(sibling)
    assert sibling.status == "unpaid"


def test_a_claim_never_changes_a_confirmed_fee(client, db, world):
    fee = _fee(db, world.course, world.aarav, status="confirmed", transaction_ref="GOOD")
    db.session.commit()
    client.post(f"/portal/p/{world.aarav.access_token}/fees/{fee.id}/paid", data={"reference": "EVIL"})
    db.session.refresh(fee)
    assert (fee.status, fee.transaction_ref) == ("confirmed", "GOOD")


def test_claim_needs_the_csrf_token(app, client, db, world):
    fee = _fee(db, world.course, world.aarav)
    db.session.commit()
    app.config["WTF_CSRF_ENABLED"] = True
    try:
        client.post(f"/portal/p/{world.aarav.access_token}/fees/{fee.id}/paid")
    finally:
        app.config["WTF_CSRF_ENABLED"] = False
    db.session.refresh(fee)
    assert fee.status == "unpaid"


@pytest.mark.parametrize("reference", ["x" * 31, "<script>"])
def test_odd_payment_numbers_are_refused(client, db, world, reference):
    fee = _fee(db, world.course, world.aarav)
    db.session.commit()
    client.post(f"/portal/p/{world.aarav.access_token}/fees/{fee.id}/paid", data={"reference": reference})
    db.session.refresh(fee)
    assert fee.status == "unpaid"


def test_no_upi_id_means_no_upi_line(client, db, world):
    world.teacher.upi_id = None
    _fee(db, world.course, world.aarav)
    db.session.commit()
    html = client.get(f"/portal/p/{world.aarav.access_token}").get_data(as_text=True)
    assert "upi://" not in html and "payments@tutortrack" not in html


def test_family_page_does_not_invent_good_news(client, world):
    html = client.get(f"/portal/p/{world.aarav.access_token}").get_data(as_text=True)
    assert "No fees yet" in html and "All fees are paid" not in html
    assert "Not recorded yet" in html and "100%" not in html
    assert "cdn.tailwindcss.com" not in html and "qrserver" not in html


def test_attendance_counts_only_recorded_classes(client, db, world):
    sessions = [
        ClassSession(batch_id=world.batch.id, date=datetime.date(2026, 11, d), label=f"L{d}") for d in (1, 2, 3)
    ]
    db.session.add_all(sessions)
    db.session.flush()
    db.session.add(Attendance(session_id=sessions[0].id, student_id=world.aarav.id, is_present=True))
    db.session.add(Attendance(session_id=sessions[1].id, student_id=world.aarav.id, is_present=False))
    db.session.commit()
    html = client.get(f"/portal/p/{world.aarav.access_token}").get_data(as_text=True)
    assert "50%" in html and "1 of 2" in html


def test_receipt_without_a_date_says_so(client, db, world):
    fee = _fee(db, world.course, world.aarav, status="confirmed", paid_at=None)
    db.session.commit()
    html = client.get(f"/portal/p/{world.aarav.access_token}/receipt/{fee.id}").get_data(as_text=True)
    assert "date not recorded" in html.lower()


# --- Parents who sign in --------------------------------------------------

def test_parent_checkout_is_for_their_own_children(client, db, world, monkeypatch):
    from blueprints import payment

    orders = []

    def create_order(amount, **_):
        orders.append(amount)
        return {"id": "order_1", "amount": amount}

    monkeypatch.setattr(payment.payment_service, "create_order", create_order)
    mine = _fee(db, world.course, world.aarav)
    theirs = _fee(db, world.course, world.meera)
    db.session.commit()
    _login(client, world.parent)
    assert client.get(f"/payment/checkout/student_fee/{mine.id}").status_code == 200
    assert orders == [150000]  # Razorpay counts in paise
    assert client.get(f"/payment/checkout/student_fee/{theirs.id}").status_code == 403


def test_parent_with_a_matching_id_number_sees_no_other_child(client, db, world):
    # A child whose record number equals the parent's account number.
    clash = StudentProfile(id=world.parent.id + 500, name="Zed", batch_id=world.batch.id, family_access_code="ZED00001")
    parent = _user(db, "clash@example.com", "parent", id=world.parent.id + 500)
    db.session.add(clash)
    db.session.flush()
    fee = _fee(db, world.course, clash)
    db.session.commit()
    _login(client, parent)
    assert client.get(f"/payment/checkout/student_fee/{fee.id}").status_code == 403
    assert "Zed" not in client.get("/parent/dashboard", follow_redirects=True).get_data(as_text=True)


@pytest.mark.parametrize("verified,phone,sees", [
    (False, "+919800000002", False),   # typed someone's number, never proved it
    (True, "+919800000002", True),
    (True, "00000002", False),         # only the end of the number
])
def test_phone_only_opens_a_child_when_verified_and_exact(client, db, world, verified, phone, sees):
    snoop = _user(db, "snoop@example.com", "parent", phone_number=phone, phone_verified=verified)
    fee = _fee(db, world.course, world.meera)
    db.session.commit()
    _login(client, snoop)
    html = client.get("/parent/dashboard", follow_redirects=True).get_data(as_text=True)
    assert ("Meera" in html) is sees
    from services.family_access import may_pay
    assert may_pay(snoop, fee) is sees


# --- Students -------------------------------------------------------------

def test_leaving_a_class_keeps_the_teachers_records(client, db, world):
    student = _user(db, "kid@example.com", "student")
    world.meera.student_user_id = student.id
    student.linked_batch_id = world.batch.id
    student.linked_teacher_id = world.teacher.id
    new = _fee(db, world.course, world.meera)
    old = FeeLedger(class_id=world.course.id, student_id=student.id, month_year="October 2026", amount_due=1500, status="unpaid")
    db.session.add(old)
    db.session.commit()
    _login(client, student)
    assert client.post("/student/exit-class").status_code == 302

    child = db.session.get(StudentProfile, world.meera.id)
    assert child is not None and child.student_user_id is None
    assert {f.id for f in FeeLedger.query.filter(FeeLedger.belongs_to_profile(child))} == {new.id, old.id}
    # The old login no longer opens the record, and pages do not loop.
    page = client.get("/student-home", follow_redirects=True)
    assert page.status_code == 200 and "Meera" not in page.get_data(as_text=True)
