"""Tests for the first round of the improvement plan (Dec 2026).

Covers: fees found by the child (A1/A7), whole-rupee amounts (A2), real UPI
IDs (A3/A8), month order (A8), the monthly report numbers (A6), Study Lab
access (A9) and the signed-out fee link (A8).
"""

import datetime
import uuid

from werkzeug.security import generate_password_hash

from app import Attendance, Batch, ClassSession, CourseClass, Exam, FeeLedger, Score, StudentProfile, _generate_family_code
from app.models.institute import Institute
from app.models.user import User
from app.services import fee_lookup


def _user(db, username, role, **extra):
    user = User(
        username=username,
        password_hash=generate_password_hash("pass1234word"),
        role=role,
        is_verified=True,
        is_approved=True,
        **extra,
    )
    db.session.add(user)
    db.session.flush()
    return user


def _class_with_batch(db, teacher, subject="Maths"):
    course = CourseClass(grade_level=8, subject=subject, user_id=teacher.id, monthly_fee=1500)
    db.session.add(course)
    db.session.flush()
    batch = Batch(name=f"{subject} batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()
    return course, batch


def _child(db, batch, name, parent=None, student_user=None):
    sp = StudentProfile(
        name=name,
        batch_id=batch.id,
        parent_id=parent.id if parent else None,
        student_user_id=student_user.id if student_user else None,
        parent_phone="+919800000000",
        access_token=uuid.uuid4().hex,
        family_access_code=_generate_family_code(),
        account_status="active",
    )
    db.session.add(sp)
    db.session.flush()
    return sp


def _login_as(client, user):
    from flask import g

    g.pop("_login_user", None)
    with client.session_transaction() as sess:
        sess.clear()
        sess["_user_id"] = str(user.id)
        sess["_fresh"] = True


def test_fees_are_found_by_child_not_by_matching_numbers(db):
    teacher = _user(db, "t1@test.com", "teacher", upi_id="tutor@okaxis")
    course, batch = _class_with_batch(db, teacher)
    parent_a = _user(db, "pa@test.com", "parent")
    parent_b = _user(db, "pb@test.com", "parent")
    child_a = _child(db, batch, "Asha", parent=parent_a)
    child_b = _child(db, batch, "Bilal", parent=parent_b)

    # Child B's fee, saved with a user id that happens to equal child A's
    # profile id: the old lookup (student_id == profile.id) showed it to A.
    fee_b = FeeLedger(
        student_profile_id=child_b.id,
        student_id=child_a.id,
        class_id=course.id,
        month_year="December 2026",
        amount_due=1500,
        status="unpaid",
    )
    fee_a = FeeLedger(
        student_profile_id=child_a.id,
        student_id=parent_a.id,
        class_id=course.id,
        month_year="December 2026",
        amount_due=1500,
        status="unpaid",
    )
    db.session.add_all([fee_a, fee_b])
    db.session.commit()

    assert [f.id for f in fee_lookup.fees_for_profile(child_a).all()] == [fee_a.id]
    assert [f.id for f in fee_lookup.fees_for_profile(child_b).all()] == [fee_b.id]
    assert fee_lookup.profile_for_fee(fee_b).id == child_b.id


def test_old_ledger_rows_are_kept_for_their_own_class_only(db):
    teacher = _user(db, "t2@test.com", "teacher")
    maths, maths_batch = _class_with_batch(db, teacher, "Maths")
    science, _ = _class_with_batch(db, teacher, "Science")
    student_user = _user(db, "kid@test.com", "student")
    child = _child(db, maths_batch, "Chitra", student_user=student_user)
    old_maths = FeeLedger(student_id=student_user.id, class_id=maths.id, month_year="May 2026", amount_due=900)
    other_class = FeeLedger(student_id=student_user.id, class_id=science.id, month_year="May 2026", amount_due=700)
    db.session.add_all([old_maths, other_class])
    db.session.commit()

    assert [f.id for f in fee_lookup.fees_for_profile(child).all()] == [old_maths.id]


def test_pay_page_checks_the_right_family(client, db):
    teacher = _user(db, "t3@test.com", "teacher", upi_id="tutor3@okaxis")
    course, batch = _class_with_batch(db, teacher)
    parent_a = _user(db, "pa3@test.com", "parent")
    parent_b = _user(db, "pb3@test.com", "parent")
    child_a = _child(db, batch, "Dev", parent=parent_a)
    fee = FeeLedger(student_profile_id=child_a.id, student_id=parent_a.id, class_id=course.id,
                    month_year="December 2026", amount_due=1500)
    db.session.add(fee)
    db.session.commit()

    # Signed out, from an email link: sent to sign in, then back.
    resp = client.get(f"/payment/{fee.id}", headers={"Accept": "text/html"})
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    _login_as(client, parent_b)
    assert client.get(f"/payment/{fee.id}").status_code == 403

    _login_as(client, parent_a)
    resp = client.get(f"/payment/{fee.id}")
    assert resp.status_code == 200
    assert b"tutor3@okaxis" in resp.data


def test_institute_upi_wins_and_nothing_is_made_up(db):
    teacher = _user(db, "t4@test.com", "teacher", upi_id="tutor4@okaxis")
    course, _ = _class_with_batch(db, teacher)
    assert fee_lookup.upi_for_course(course)[0] == "tutor4@okaxis"

    institute = Institute(name="Bright Minds", upi_id="brightminds@okhdfc", admin_user_id=teacher.id)
    db.session.add(institute)
    db.session.flush()
    course.institute_id = institute.id
    db.session.commit()
    db.session.refresh(course)
    assert fee_lookup.upi_for_course(course) == ("brightminds@okhdfc", "Bright Minds")

    teacher2 = _user(db, "t5@test.com", "teacher")
    course2, _ = _class_with_batch(db, teacher2)
    assert fee_lookup.upi_for_course(course2) == (None, None)


def test_months_sort_by_date():
    months = ["September 2026", "December 2026", "January 2027", "August 2026"]
    assert sorted(months, key=fee_lookup.month_sort_key, reverse=True) == [
        "January 2027", "December 2026", "September 2026", "August 2026",
    ]
    assert fee_lookup.format_rupees(1500) == "1,500"
    assert fee_lookup.format_rupees(1500.5) == "1,500.50"


def test_whatsapp_payment_confirmation_shows_whole_rupees(client, db, monkeypatch):
    teacher = _user(db, "t6@test.com", "teacher")
    course, batch = _class_with_batch(db, teacher)
    parent = _user(db, "p6@test.com", "parent")
    child = _child(db, batch, "Esha", parent=parent)
    fee = FeeLedger(student_profile_id=child.id, student_id=parent.id, class_id=course.id,
                    month_year="December 2026", amount_due=1500, status="claimed_paid")
    db.session.add(fee)
    db.session.commit()

    sent = {}
    from app.services.whatsapp_service import whatsapp_service

    monkeypatch.setattr(whatsapp_service, "send_fee_payment_confirmed", lambda **kw: sent.update(kw) or True)
    _login_as(client, teacher)
    client.post(f"/teacher/confirm_payment/{fee.id}")
    assert sent.get("amount") == "1,500"
    assert sent.get("student_name") == "Esha"


def test_monthly_report_uses_exam_marks_and_real_attendance(db):
    from services.report_pdf import report_numbers

    teacher = _user(db, "t7@test.com", "teacher")
    _, batch = _class_with_batch(db, teacher)
    child = _child(db, batch, "Farah")
    db.session.commit()

    attendance_pct, avg, tests = report_numbers(child, [], Attendance)
    assert attendance_pct is None  # was shown as 100% with no records
    assert avg is None             # was always 0%
    assert tests == []

    exam = Exam(batch_id=batch.id, name="Unit test 1", date=datetime.date(2026, 12, 1), total_marks=50)
    db.session.add(exam)
    db.session.flush()
    db.session.add(Score(exam_id=exam.id, student_id=child.id, marks_obtained=40))
    session = ClassSession(batch_id=batch.id, date=datetime.date(2026, 12, 2))
    db.session.add(session)
    db.session.flush()
    db.session.add(Attendance(session_id=session.id, student_id=child.id, is_present=True))
    db.session.commit()

    attendance_pct, avg, tests = report_numbers(child, [], Attendance)
    assert attendance_pct == 100
    assert avg == 80
    assert tests[0]["name"] == "Unit test 1"


def test_study_lab_is_only_for_students_of_that_class(client, db):
    teacher = _user(db, "t8@test.com", "teacher")
    course, batch = _class_with_batch(db, teacher)
    other_course, _ = _class_with_batch(db, teacher, "Science")
    student = _user(db, "s8@test.com", "student")
    _child(db, batch, "Gopal", student_user=student)
    db.session.commit()

    _login_as(client, student)
    assert client.get(f"/class/{other_course.id}/study-lab").status_code == 403
    assert client.get(f"/class/{course.id}/study-lab").status_code == 200


def test_no_inline_handlers_left_in_templates():
    """The security policy blocks onclick=/onsubmit= (plan A5)."""
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parent.parent / "templates"
    pattern = re.compile(r"\son(click|submit|input|change)=")
    offenders = [
        str(path.relative_to(root))
        for path in root.rglob("*.html")
        if not path.name.startswith(".") and pattern.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_every_icon_on_a_page_is_in_the_downloaded_list():
    """Pages download only the icons in app/material_icons.py (plan F1).

    An icon missing from the list would show as its name in plain text. Run
    scripts/update_icon_list.py after adding icons.
    """
    import pathlib
    import re

    from app.material_icons import ICON_NAMES

    root = pathlib.Path(__file__).resolve().parent.parent / "templates"
    span = re.compile(r'class="[^"]*material-symbols[^"]*"[^>]*>\s*([a-z0-9_]+)\s*<')
    used = set()
    for path in root.rglob("*.html"):
        used |= set(span.findall(path.read_text(encoding="utf-8")))
    assert used - set(ICON_NAMES) == set()


def test_pages_use_the_trimmed_icon_file(client):
    resp = client.get("/login")
    assert b"icon_names=" in resp.data
    assert b"opsz,wght,FILL,GRAD" not in resp.data
