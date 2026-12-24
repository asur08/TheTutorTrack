"""V2 screens: the Today page, "Children to check on" and the class pages."""
import datetime

import pytest

from app.models import Attendance, ClassSession
from app.models.assessment import Exam, Homework, HomeworkStatus, Score
from app.models.course import Batch, ClassSchedule, CourseClass
from app.models.student import StudentProfile
from app.models.user import User
from app.utils import ist_today
from services.attention_service import (
    attendance_reason, children_to_check, homework_reason, marks_drop, marks_reason,
)
from tests.test_audit_query_counts import count_queries

T, F, U = True, False, None  # came, absent, not recorded


# ── The rules on their own ─────────────────────────────────────────────────

@pytest.mark.parametrize("marks, expected", [
    ([F, F, T, T, T, T], "Missed the last 2 classes"),
    ([F, F, F, F], "Missed the last 4 classes"),
    ([F, T, F, T, F, T], "Missed 3 of the last 6 classes"),
    ([F, T, F, T, T, T], None),
    ([F], None),
    ([], None),
    ([F, U, T, T], None),           # a missing record is not an absence
    ([U, U, U, U], None),
    ([T, T, T, F, F, T, F], None),  # the 7th class back is too old to count
])
def test_attendance_rule(marks, expected):
    assert attendance_reason(marks) == expected


def test_marks_rule_needs_three_scores_and_a_15_point_drop():
    assert marks_drop([80, 40]) is None
    assert marks_reason([80, 40], []) is None
    assert marks_reason([80, 80, 65], [0]) == "Last test 65%, earlier tests about 80%"
    assert marks_reason([80, 80, 66], [0]) is None


def test_marks_rule_ignores_a_paper_that_was_hard_for_everybody():
    assert marks_reason([80, 80, 60], [15, 15]) is None    # 5 worse than the rest
    assert marks_reason([80, 80, 60], [10, 10]) is not None  # exactly 10 worse


def test_homework_rule():
    assert homework_reason(2) is None
    assert homework_reason(3) == "3 homeworks not done this month"


# ── With a database ────────────────────────────────────────────────────────

def _teacher(db, name="screens@t.in"):
    t = User(username=name, password_hash="x", role="teacher", display_name="Priya Nair",
             plan_type="enterprise", is_verified=True, is_approved=True,
             has_completed_profile_onboarding=True)
    db.session.add(t)
    db.session.commit()
    return t


def _batch(db, teacher, names, grade=10):
    course = CourseClass(grade_level=grade, subject="Maths", user_id=teacher.id,
                         class_code=f"V2{teacher.id}{grade}")
    db.session.add(course)
    db.session.flush()
    batch = Batch(name=f"Batch {grade}", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()
    students = []
    for i, name in enumerate(names):
        s = StudentProfile(name=name, batch_id=batch.id, family_access_code=f"FAM{grade}{i:03d}",
                           parent_phone="9876543210")
        db.session.add(s)
        students.append(s)
    db.session.commit()
    return course, batch, students


def _session(db, batch, day, came):
    cs = ClassSession(batch_id=batch.id, date=day)
    db.session.add(cs)
    db.session.flush()
    for student, present in came.items():
        db.session.add(Attendance(session_id=cs.id, student_id=student.id, is_present=present))
    db.session.commit()
    return cs


def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)


def test_homework_counts_only_when_half_the_batch_did_it(db):
    today = ist_today()
    _, batch, (a, b) = _batch(db, _teacher(db), ["Asha", "Binu"])
    for i in range(3):
        hw = Homework(batch_id=batch.id, title=f"H{i}", due_date=today - datetime.timedelta(days=i + 1))
        db.session.add(hw)
        db.session.flush()
        db.session.add(HomeworkStatus(homework_id=hw.id, student_id=a.id, is_completed=True))
        db.session.add(HomeworkStatus(homework_id=hw.id, student_id=b.id, is_completed=False))
    db.session.commit()
    assert [c["name"] for c in children_to_check([batch.id])] == ["Binu"]

    # Now nobody did two of them: the teacher probably did not tick them off.
    HomeworkStatus.query.filter_by(student_id=a.id).update({"is_completed": False})
    db.session.commit()
    assert children_to_check([batch.id]) == []


def test_most_reasons_first_and_five_at_most(db):
    today = ist_today()
    _, batch, kids = _batch(db, _teacher(db), ["A", "B", "C", "D", "E", "F", "Zoya", "Fine"])
    for back in (1, 2):
        _session(db, batch, today - datetime.timedelta(days=back),
                 {k: k.name == "Fine" for k in kids})
    for i, zoya in enumerate((80, 80, 40)):
        exam = Exam(batch_id=batch.id, name=f"T{i}", total_marks=100,
                    date=today - datetime.timedelta(days=10 - i))
        db.session.add(exam)
        db.session.flush()
        for k in kids:
            db.session.add(Score(exam_id=exam.id, student_id=k.id,
                                 marks_obtained=zoya if k.name == "Zoya" else 70))
    db.session.commit()

    found = children_to_check([batch.id], "Priya")
    assert len(found) == 5
    assert found[0]["name"] == "Zoya" and len(found[0]["reasons"]) == 2
    assert found[1]["reasons"] == ["Missed the last 2 classes"]
    assert found[0]["wa_url"].startswith("https://wa.me/919876543210")
    assert "Fine" not in [c["name"] for c in found]


# ── Today page ─────────────────────────────────────────────────────────────

def _schedule(db, teacher, batch, day):
    # 5 pm in India is 11:30 in UTC, which is how times are stored
    start = datetime.datetime.combine(day, datetime.time(11, 30))
    db.session.add(ClassSchedule(batch_id=batch.id, teacher_id=teacher.id, title="Maths",
                                 start_time=start, end_time=start + datetime.timedelta(hours=1)))
    db.session.commit()


def test_today_marks_attendance_by_batch_not_by_schedule_id(client, db):
    teacher = _teacher(db)
    _, batch, kids = _batch(db, teacher, ["Asha", "Binu"])
    _schedule(db, teacher, batch, ist_today())
    _login(client, teacher)
    html = client.get("/teacher/dashboard").get_data(as_text=True)
    assert "Hello, Priya" in html
    assert f'action="/batch/{batch.id}/attendance-today"' in html
    assert "5:00 PM" in html
    assert "2 students" in html  # real children, not the old table

    cs = _session(db, batch, ist_today(), {kids[0]: True, kids[1]: False})
    html = client.get("/teacher/dashboard").get_data(as_text=True)
    assert "Done: 1 of 2 came" in html
    assert f"/session/{cs.id}/attendance" in html


def test_new_teacher_sees_only_the_start_list(client, db):
    teacher = _teacher(db)
    _login(client, teacher)
    html = client.get("/teacher/dashboard").get_data(as_text=True)
    assert "Create your first class" in html
    assert "Fees to collect" not in html and "Children to check on" not in html


def test_today_page_has_no_query_per_child_or_class(client, db):
    teacher = _teacher(db)
    today = ist_today()

    def fill(grade, n):
        _, batch, kids = _batch(db, teacher, [f"S{i}" for i in range(n)], grade)
        _schedule(db, teacher, batch, today)
        _session(db, batch, today, {k: False for k in kids})

    _login(client, teacher)
    fill(9, 2)
    client.get("/teacher/dashboard")
    db.session.remove()  # both measured requests start with nothing loaded
    with count_queries(db) as small:
        assert client.get("/teacher/dashboard").status_code == 200
    fill(10, 9)
    fill(11, 9)
    db.session.remove()
    with count_queries(db) as large:
        assert client.get("/teacher/dashboard").status_code == 200
    assert len(large) == len(small)


# ── Class pages ────────────────────────────────────────────────────────────

def test_roll_call_never_shows_the_family_code(client, db):
    teacher = _teacher(db)
    _, batch, kids = _batch(db, teacher, ["Asha"])
    cs = _session(db, batch, ist_today(), {kids[0]: True})
    _login(client, teacher)
    html = client.get(f"/session/{cs.id}/attendance").get_data(as_text=True)
    assert "Asha" in html
    assert kids[0].family_access_code not in html


def test_absent_children_are_offered_after_saving(app, db):
    from flask import render_template
    from flask_login import login_user

    teacher = _teacher(db)
    _, batch, kids = _batch(db, teacher, ["Asha", "Binu"])
    cs = _session(db, batch, ist_today(), {kids[0]: False, kids[1]: False})
    with app.test_request_context("/"):
        login_user(teacher)
        html = render_template(
            "take_attendance.html", cs=cs, batch=batch, students=kids,
            existing_records={k.id: False for k in kids}, just_saved=True,
            absent_contacts=[{"name": "Asha", "wa_url": "https://wa.me/919876543210?text=x"},
                             {"name": "Binu", "wa_url": None}])
    assert "Attendance saved" in html and "2 absent" in html
    assert 'href="https://wa.me/919876543210?text=x"' in html
    assert "No phone number" in html


def test_marks_are_not_sent_to_parents_by_default(client, db):
    teacher = _teacher(db)
    _, batch, _kids = _batch(db, teacher, ["Asha"])
    exam = Exam(batch_id=batch.id, name="Unit 1", total_marks=25, date=ist_today())
    db.session.add(exam)
    db.session.commit()
    _login(client, teacher)
    html = client.get(f"/batch/{batch.id}/grade/{exam.id}").get_data(as_text=True)
    assert '<input type="checkbox" name="notify_parents" value="1"' in html
    box = html[html.index('name="notify_parents"'):][:120]
    assert "checked" not in box
    assert 'aria-label="Marks for Asha"' in html and 'inputmode="decimal"' in html


def test_menu_reaches_every_teacher_page(client, db):
    teacher = _teacher(db)
    _login(client, teacher)
    html = client.get("/classes").get_data(as_text=True)
    for href in ("/student-records", "/homework", "/syllabus", "/ledger", "/teacher/inbox"):
        assert f'href="{href}"' in html
        assert client.get(href).status_code == 200


def test_student_does_not_see_classmates_on_the_class_page(client, db):
    teacher = _teacher(db)
    course, _batch_, kids = _batch(db, teacher, ["Asha", "Binu"])
    pupil = User(username="pupil@t.in", password_hash="x", role="student",
                 is_verified=True, is_approved=True)
    db.session.add(pupil)
    db.session.commit()
    _login(client, pupil)
    html = client.get(f"/course/{course.id}").get_data(as_text=True)
    for k in kids:
        assert k.family_access_code not in html
