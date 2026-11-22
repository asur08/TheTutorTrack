"""
Tests for In-Classroom Fee Verification and Reconciliation.

Covers:
  - services.class_fee_service:
      - get_classroom_fee_reconciliation (KPI calculation, student status mapping)
      - raise_classroom_fee_request (auto dues creation, idempotency, WhatsApp dispatch)
      - verify_or_record_payment (confirm claims, record cash, reject, access control)
      - nudge_student_fee (single student WhatsApp nudge)
  - routes:
      - GET /course/<course_id>?tab=fees
      - POST /course/<course_id>/fees/raise-request
      - POST /course/<course_id>/fees/verify/<ledger_id>
      - POST /course/<course_id>/fees/nudge/<ledger_id>
"""
from unittest.mock import patch
from werkzeug.security import generate_password_hash
from app.models.user import User
from app.models.course import CourseClass, Batch
from app.models.student import StudentProfile
from app.models.finance import FeeLedger
from services.class_fee_service import (
    get_classroom_fee_reconciliation,
    raise_classroom_fee_request,
    verify_or_record_payment,
    nudge_student_fee,
)


# ---------------------------------------------------------------------------
# Test Fixtures & Helpers
# ---------------------------------------------------------------------------

def _create_teacher(db, username="prof_x"):
    teacher = User(
        username=username,
        display_name="Professor X",
        password_hash=generate_password_hash("pass1234"),
        role="teacher",
        is_verified=True,
        is_approved=True,
        upi_id="profx@upi",
    )
    db.session.add(teacher)
    db.session.flush()
    return teacher


def _create_course_with_students(db, teacher, monthly_fee=1500, student_count=3):
    course = CourseClass(
        grade_level=10,
        subject="Physics",
        user_id=teacher.id,
        monthly_fee=monthly_fee,
    )
    db.session.add(course)
    db.session.flush()

    batch = Batch(
        name="Morning Batch",
        course_class_id=course.id,
    )
    db.session.add(batch)
    db.session.flush()

    students = []
    for i in range(student_count):
        sp = StudentProfile(
            name=f"Student {i+1}",
            batch_id=batch.id,
            parent_phone=f"+91987654321{i}",
            access_token=f"token_{i+1}",
            family_access_code=f"FAM{100+i}",
            account_status="active",
        )
        db.session.add(sp)
        students.append(sp)

    db.session.commit()
    return course, batch, students


def _login_as(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)


# ---------------------------------------------------------------------------
# 1. Service Tests: get_classroom_fee_reconciliation
# ---------------------------------------------------------------------------

def test_reconciliation_empty_class(db):
    teacher = _create_teacher(db, "t_empty")
    course = CourseClass(grade_level=9, subject="Art", user_id=teacher.id, monthly_fee=1000)
    db.session.add(course)
    db.session.commit()

    recon = get_classroom_fee_reconciliation(course, month_year="November 2026")
    summary = recon["summary"]
    assert summary["total_students"] == 0
    assert summary["total_expected"] == 0
    assert summary["total_collected"] == 0
    assert summary["collection_pct"] == 0
    assert len(recon["students"]) == 0


def test_reconciliation_calculations_and_mapping(db):
    teacher = _create_teacher(db, "t_recon")
    course, batch, students = _create_course_with_students(db, teacher, monthly_fee=2000, student_count=3)
    month = "November 2026"

    # Student 1: Confirmed paid
    fee1 = FeeLedger(
        class_id=course.id,
        student_profile_id=students[0].id,
        month_year=month,
        amount_due=2000,
        status="confirmed",
        payment_method="online",
    )
    # Student 2: Claimed paid
    fee2 = FeeLedger(
        class_id=course.id,
        student_profile_id=students[1].id,
        month_year=month,
        amount_due=2000,
        status="claimed_paid",
        transaction_ref="UPI-REF-123",
    )
    # Student 3: Unpaid ledger exists
    fee3 = FeeLedger(
        class_id=course.id,
        student_profile_id=students[2].id,
        month_year=month,
        amount_due=2000,
        status="unpaid",
    )
    db.session.add_all([fee1, fee2, fee3])
    db.session.commit()

    recon = get_classroom_fee_reconciliation(course, month_year=month)
    summary = recon["summary"]

    assert summary["total_students"] == 3
    assert summary["total_expected"] == 6000
    assert summary["total_collected"] == 2000
    assert summary["total_pending"] == 4000
    assert summary["collection_pct"] == 33
    assert summary["paid_count"] == 1
    assert summary["claimed_count"] == 1
    assert summary["unpaid_count"] == 1

    # Check student roster items
    roster = {item["student_id"]: item for item in recon["students"]}
    assert roster[students[0].id]["status"] == "confirmed"
    assert roster[students[0].id]["status_label"] == "Paid"
    assert roster[students[1].id]["status"] == "claimed_paid"
    assert roster[students[1].id]["status_label"] == "Awaiting Verification"
    assert roster[students[2].id]["status"] == "unpaid"
    assert roster[students[2].id]["status_label"] == "Unpaid"


# ---------------------------------------------------------------------------
# 2. Service Tests: raise_classroom_fee_request
# ---------------------------------------------------------------------------

@patch("services.class_fee_service.whatsapp_service.send_fee_payment_reminder", return_value=True)
def test_raise_classroom_fee_request_creates_dues_and_dispatches_whatsapp(mock_whatsapp, db):
    teacher = _create_teacher(db, "t_raise")
    course, batch, students = _create_course_with_students(db, teacher, monthly_fee=1200, student_count=2)
    month = "December 2026"

    result = raise_classroom_fee_request(
        course=course,
        teacher=teacher,
        month_year=month,
        amount_override=1200,
        send_whatsapp=True,
    )

    assert result["created_count"] == 2
    assert result["notified_count"] == 2
    assert result["month_year"] == month

    # Verify FeeLedger records in DB
    ledgers = FeeLedger.query.filter_by(class_id=course.id, month_year=month).all()
    assert len(ledgers) == 2
    for item in ledgers:
        assert item.amount_due == 1200
        assert item.status == "unpaid"

    # Verify WhatsApp was called for each parent
    assert mock_whatsapp.call_count == 2


@patch("services.class_fee_service.whatsapp_service.send_fee_payment_reminder", return_value=True)
def test_raise_classroom_fee_request_idempotency(mock_whatsapp, db):
    teacher = _create_teacher(db, "t_idempotent")
    course, batch, students = _create_course_with_students(db, teacher, monthly_fee=1500, student_count=2)
    month = "January 2027"

    # First run: creates 2
    res1 = raise_classroom_fee_request(course, teacher, month, send_whatsapp=False)
    assert res1["created_count"] == 2

    # Second run for same month: creates 0 new dues
    res2 = raise_classroom_fee_request(course, teacher, month, send_whatsapp=False)
    assert res2["created_count"] == 0

    total_in_db = FeeLedger.query.filter_by(class_id=course.id, month_year=month).count()
    assert total_in_db == 2


# ---------------------------------------------------------------------------
# 3. Service Tests: verify_or_record_payment & nudge
# ---------------------------------------------------------------------------

def test_verify_or_record_payment_confirm_and_cash(db):
    teacher = _create_teacher(db, "t_verify")
    course, batch, students = _create_course_with_students(db, teacher, monthly_fee=1000, student_count=1)

    ledger = FeeLedger(
        class_id=course.id,
        student_profile_id=students[0].id,
        month_year="November 2026",
        amount_due=1000,
        status="claimed_paid",
        transaction_ref="GPay-1234",
    )
    db.session.add(ledger)
    db.session.commit()

    ok, msg = verify_or_record_payment(
        ledger_id=ledger.id,
        teacher=teacher,
        action="confirm",
        payment_method="upi",
        transaction_ref="Verified GPay-1234",
    )

    assert ok is True
    assert "confirmed" in msg.lower()
    assert ledger.status == "confirmed"
    assert ledger.payment_method == "upi"
    assert ledger.transaction_ref == "Verified GPay-1234"
    assert ledger.paid_at is not None


def test_verify_or_record_payment_reject_claim(db):
    teacher = _create_teacher(db, "t_reject")
    course, batch, students = _create_course_with_students(db, teacher, monthly_fee=1000, student_count=1)

    ledger = FeeLedger(
        class_id=course.id,
        student_profile_id=students[0].id,
        month_year="November 2026",
        amount_due=1000,
        status="claimed_paid",
    )
    db.session.add(ledger)
    db.session.commit()

    ok, msg = verify_or_record_payment(ledger_id=ledger.id, teacher=teacher, action="reject")
    assert ok is True
    assert ledger.status == "unpaid"


def test_verify_or_record_payment_unauthorized_teacher(db):
    owner = _create_teacher(db, "t_owner")
    other_teacher = _create_teacher(db, "t_other")
    course, batch, students = _create_course_with_students(db, owner, monthly_fee=1000, student_count=1)

    ledger = FeeLedger(
        class_id=course.id,
        student_profile_id=students[0].id,
        month_year="November 2026",
        amount_due=1000,
        status="unpaid",
    )
    db.session.add(ledger)
    db.session.commit()

    ok, msg = verify_or_record_payment(ledger_id=ledger.id, teacher=other_teacher, action="confirm")
    assert ok is False
    assert "Unauthorized" in msg


@patch("services.class_fee_service.whatsapp_service.send_fee_payment_reminder", return_value=True)
def test_nudge_student_fee_success(mock_whatsapp, db):
    teacher = _create_teacher(db, "t_nudge")
    course, batch, students = _create_course_with_students(db, teacher, monthly_fee=1000, student_count=1)

    ledger = FeeLedger(
        class_id=course.id,
        student_profile_id=students[0].id,
        month_year="November 2026",
        amount_due=1000,
        status="unpaid",
    )
    db.session.add(ledger)
    db.session.commit()

    ok, msg = nudge_student_fee(ledger_id=ledger.id, teacher=teacher)
    assert ok is True
    assert "WhatsApp reminder sent" in msg
    mock_whatsapp.assert_called_once()


# ---------------------------------------------------------------------------
# 4. Route Integration Tests
# ---------------------------------------------------------------------------

def test_view_course_fee_reconciliation_tab(client, db):
    teacher = _create_teacher(db, "t_route_view")
    course, batch, students = _create_course_with_students(db, teacher, monthly_fee=2500, student_count=2)
    _login_as(client, teacher)

    resp = client.get(f"/course/{course.id}?tab=fees")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert "Fee Reconciliation" in html
    assert "Raise Monthly Fee Request" in html
    assert "Total Expected" in html
    assert "Collected" in html
    assert "Student 1" in html
    assert "Student 2" in html


@patch("services.class_fee_service.whatsapp_service.send_fee_payment_reminder", return_value=True)
def test_route_raise_classroom_fees(mock_whatsapp, client, db):
    teacher = _create_teacher(db, "t_route_raise")
    course, batch, students = _create_course_with_students(db, teacher, monthly_fee=1800, student_count=2)
    _login_as(client, teacher)

    resp = client.post(
        f"/course/{course.id}/fees/raise-request",
        data={"month_year": "February 2027", "monthly_fee": "1800"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert "Generated fee request" in html
    assert "Dispatched 2 WhatsApp payment link" in html
    assert FeeLedger.query.filter_by(class_id=course.id, month_year="February 2027").count() == 2


def test_route_verify_classroom_fee(client, db):
    teacher = _create_teacher(db, "t_route_verify")
    course, batch, students = _create_course_with_students(db, teacher, monthly_fee=1500, student_count=1)
    _login_as(client, teacher)

    ledger = FeeLedger(
        class_id=course.id,
        student_profile_id=students[0].id,
        month_year="March 2027",
        amount_due=1500,
        status="claimed_paid",
    )
    db.session.add(ledger)
    db.session.commit()

    # Test JSON action
    resp = client.post(
        f"/course/{course.id}/fees/verify/{ledger.id}",
        json={"action": "confirm", "payment_method": "cash"},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True

    db.session.refresh(ledger)
    assert ledger.status == "confirmed"
    assert ledger.payment_method == "cash"


@patch("services.class_fee_service.whatsapp_service.send_fee_payment_reminder", return_value=True)
def test_route_nudge_classroom_fee(mock_whatsapp, client, db):
    teacher = _create_teacher(db, "t_route_nudge")
    course, batch, students = _create_course_with_students(db, teacher, monthly_fee=1500, student_count=1)
    _login_as(client, teacher)

    ledger = FeeLedger(
        class_id=course.id,
        student_profile_id=students[0].id,
        month_year="April 2027",
        amount_due=1500,
        status="unpaid",
    )
    db.session.add(ledger)
    db.session.commit()

    resp = client.post(
        f"/course/{course.id}/fees/nudge/{ledger.id}",
        headers={"Accept": "application/json"},
    )
    # Form post without JSON returns 302 redirect
    assert resp.status_code == 302
    mock_whatsapp.assert_called_once()
