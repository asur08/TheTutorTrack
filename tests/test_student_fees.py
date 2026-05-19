"""
Tests for the student fee claim_paid state machine.

Covers the POST /student/claim_paid/<ledger_id> endpoint:
  - Authentication guard (login required)
  - Authorization guard (student role only, own records only)
  - State transitions (unpaid -> claimed_paid)
  - Rejected transitions from non-unpaid statuses
  - 404 for nonexistent ledger entries
"""
import pytest
from werkzeug.security import generate_password_hash


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_teacher(db):
    """Create and persist a teacher user, returning the ORM instance."""
    from app.models.user import User

    teacher = User(
        username="teacher_fees",
        password_hash=generate_password_hash("pass1234"),
        role="teacher",
        is_verified=True,
        is_approved=True,
    )
    db.session.add(teacher)
    db.session.flush()
    return teacher


def _make_student(db, *, username="student_fees", linked_teacher=None):
    """Create and persist a student user, returning the ORM instance."""
    from app.models.user import User

    student = User(
        username=username,
        password_hash=generate_password_hash("pass1234"),
        role="student",
        is_verified=True,
        is_approved=True,
    )
    if linked_teacher is not None:
        student.linked_teacher_id = linked_teacher.id
    db.session.add(student)
    db.session.flush()
    return student


def _make_course(db, teacher):
    """Create a CourseClass owned by *teacher*."""
    from app.models.course import CourseClass

    course = CourseClass(
        grade_level=10,
        subject="Mathematics",
        user_id=teacher.id,
        monthly_fee=500,
    )
    db.session.add(course)
    db.session.flush()
    return course


def _make_fee(db, student, course, *, status="unpaid"):
    """Create a FeeLedger entry for the given student and course."""
    from app.models.finance import FeeLedger

    fee = FeeLedger(
        student_id=student.id,
        class_id=course.id,
        month_year="2026-05",
        amount_due=500,
        status=status,
    )
    db.session.add(fee)
    db.session.commit()
    return fee


def _login_as(client, user):
    """Set the Flask-Login session cookie so *user* is authenticated."""
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)


# ---------------------------------------------------------------------------
# 1. Authentication
# ---------------------------------------------------------------------------

def test_claim_paid_requires_login(client):
    """Unauthenticated POST should redirect to the login page."""
    resp = client.post("/student/claim_paid/1", follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


# ---------------------------------------------------------------------------
# 2. Role guard
# ---------------------------------------------------------------------------

def test_claim_paid_non_student_returns_403(client, db):
    """A teacher hitting claim_paid should get 403."""
    teacher = _make_teacher(db)
    course = _make_course(db, teacher)
    # The ledger row exists, but the caller is a teacher.
    student = _make_student(db)
    fee = _make_fee(db, student, course)

    _login_as(client, teacher)
    resp = client.post(f"/student/claim_paid/{fee.id}", follow_redirects=False)
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 3. Ownership guard
# ---------------------------------------------------------------------------

def test_claim_paid_wrong_owner_returns_403(client, db):
    """A student who does not own the ledger entry should get 403."""
    teacher = _make_teacher(db)
    course = _make_course(db, teacher)
    owner = _make_student(db, username="owner_student")
    intruder = _make_student(db, username="intruder_student")
    fee = _make_fee(db, owner, course)

    _login_as(client, intruder)
    resp = client.post(f"/student/claim_paid/{fee.id}", follow_redirects=False)
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 4. Happy path — unpaid -> claimed_paid
# ---------------------------------------------------------------------------

def test_claim_paid_transitions_unpaid_to_claimed(client, db):
    """An unpaid fee should transition to claimed_paid and persist."""
    from app.models.finance import FeeLedger

    teacher = _make_teacher(db)
    course = _make_course(db, teacher)
    student = _make_student(db)
    fee = _make_fee(db, student, course, status="unpaid")

    _login_as(client, student)
    resp = client.post(
        f"/student/claim_paid/{fee.id}", follow_redirects=False
    )

    # Should redirect (302) back to the fees page.
    assert resp.status_code == 302

    # Verify the DB state actually changed.
    updated = db.session.get(FeeLedger, fee.id)
    assert updated.status == "claimed_paid"


# ---------------------------------------------------------------------------
# 5-7. Rejected transitions from non-unpaid statuses
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "initial_status",
    ["claimed_paid", "confirmed", "waived"],
    ids=["already_claimed", "confirmed", "waived"],
)
def test_claim_paid_rejects_non_unpaid_status(client, db, initial_status):
    """Only unpaid fees can be claimed. Other statuses are rejected."""
    from app.models.finance import FeeLedger

    teacher = _make_teacher(db)
    course = _make_course(db, teacher)
    student = _make_student(db)
    fee = _make_fee(db, student, course, status=initial_status)

    _login_as(client, student)
    resp = client.post(
        f"/student/claim_paid/{fee.id}", follow_redirects=True
    )

    # The response should contain the error flash message.
    assert b"Only unpaid fees can be claimed as paid" in resp.data

    # The status in the DB must remain unchanged.
    unchanged = db.session.get(FeeLedger, fee.id)
    assert unchanged.status == initial_status


# ---------------------------------------------------------------------------
# 8. Nonexistent ledger entry
# ---------------------------------------------------------------------------

def test_claim_paid_nonexistent_ledger_404(client, db):
    """Requesting a ledger ID that does not exist should yield 404."""
    student = _make_student(db)

    _login_as(client, student)
    resp = client.post("/student/claim_paid/999999", follow_redirects=False)
    assert resp.status_code == 404
