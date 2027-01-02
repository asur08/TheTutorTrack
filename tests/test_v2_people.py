"""Rules for students, marks, attendance and accounts that protect data.

Each test covers something that could lose a family's records, show them to the
wrong person, or cross from one teacher to another.
"""
import datetime

import pytest
from flask import g
from sqlalchemy import text
from werkzeug.security import generate_password_hash

from app.models.assessment import Exam, Homework, HomeworkStatus, Score
from app.models.attendance import Attendance, ClassSession
from app.models.course import Batch, ClassSchedule, CourseClass
from app.models.finance import FeeLedger
from app.models.institute import Institute, InstituteInvitation, InstituteTeacher
from app.models.student import Student, StudentProfile
from app.models.user import User
from app.services import InstituteService
from app.utils import current_fee_month, ist_today


# ── Builders ────────────────────────────────────────────────────────────────

def _user(db, name, role="teacher", **kw):
    kw.setdefault("plan_type", "enterprise")
    user = User(username=f"{name}@v2.test", password_hash=generate_password_hash("Passw0rd!x"),
                role=role, is_verified=True, is_approved=True, display_name=name.title(), **kw)
    db.session.add(user)
    db.session.commit()
    return user


def _class(db, teacher, batch="Evening", subject="Maths", **kw):
    course = CourseClass(grade_level=8, subject=subject, user_id=teacher.id, **kw)
    db.session.add(course)
    db.session.flush()
    b = Batch(name=batch, course_class_id=course.id, institute_id=course.institute_id)
    db.session.add(b)
    db.session.commit()
    return course, b


def _child(db, batch, name, phone=None, **kw):
    kw.setdefault("family_access_code", f"TT-{name[:4].upper()}{StudentProfile.query.count()}")
    sp = StudentProfile(name=name, batch_id=batch.id, parent_phone=phone, **kw)
    db.session.add(sp)
    db.session.commit()
    return sp


def _exam(db, batch, name="Unit 1", total=20):
    exam = Exam(batch_id=batch.id, name=name, total_marks=total, date=ist_today())
    db.session.add(exam)
    db.session.commit()
    return exam


def _as(client, user):
    # The test app context outlives a request, and Flask-Login keeps the last
    # user in it, so a change of user needs this too.
    g.pop("_login_user", None)
    with client.session_transaction() as sess:
        sess.clear()
        sess["_user_id"] = str(user.id)


def _flashes(client):
    with client.session_transaction() as sess:
        return " ".join(m for _, m in sess.pop("_flashes", []))


@pytest.fixture()
def fk_on(db):
    """SQLite ignores foreign keys unless told; Postgres never does."""
    db.session.execute(text("PRAGMA foreign_keys=ON"))
    db.session.commit()
    assert db.session.execute(text("PRAGMA foreign_keys")).scalar() == 1
    yield
    db.session.rollback()
    db.session.execute(text("PRAGMA foreign_keys=OFF"))
    db.session.commit()


@pytest.fixture()
def sent(monkeypatch):
    """Collects WhatsApp messages instead of sending them."""
    from app.services.whatsapp_service import whatsapp_service
    box = {"absent": [], "result": []}
    monkeypatch.setattr(whatsapp_service, "send_attendance_absent_alert",
                        lambda **kw: box["absent"].append(kw["student_name"]) or True)
    monkeypatch.setattr(whatsapp_service, "send_exam_result_published",
                        lambda **kw: box["result"].append(kw["student_name"]) or True)
    return box


# ── 1. One student list ─────────────────────────────────────────────────────

def test_old_students_get_one_profile_and_only_one(client, db):
    teacher = _user(db, "ravi")
    course, batch = _class(db, teacher)
    db.session.add(Student(name="Old Asha", course_id=course.id, parent_phone="9876543210"))
    db.session.commit()
    _as(client, teacher)
    for _ in range(2):
        assert client.get(f"/course/{course.id}").status_code == 200
        assert client.get("/student-records").status_code == 200
    assert [p.name for p in StudentProfile.query.filter_by(batch_id=batch.id)] == ["Old Asha"]
    assert Student.query.count() == 1


# ── 2. Delete the right child ───────────────────────────────────────────────

def test_delete_uses_profile_id_when_ids_overlap(client, db):
    """Old row 1 and profile 1 are different children."""
    teacher = _user(db, "ravi")
    course, batch = _class(db, teacher)
    old = Student(name="Bala", course_id=course.id)
    db.session.add(old)
    db.session.commit()
    asha = _child(db, batch, "Asha")
    bala = _child(db, batch, "Bala")
    assert old.id == asha.id
    _as(client, teacher)
    client.post(f"/teacher/student/delete/{asha.id}")
    assert [p.id for p in StudentProfile.query] == [bala.id]
    assert [s.name for s in Student.query] == ["Bala"]


def test_deleted_child_does_not_come_back(client, db):
    teacher = _user(db, "ravi")
    course, batch = _class(db, teacher)
    db.session.add(Student(name="Asha", course_id=course.id))
    db.session.commit()
    asha = _child(db, batch, "Asha")
    _as(client, teacher)
    client.post(f"/teacher/student/delete/{asha.id}")
    client.get("/student-records")
    assert StudentProfile.query.count() == 0


def test_cannot_delete_another_teachers_student(client, db):
    _, batch = _class(db, _user(db, "ravi"))
    child = _child(db, batch, "Asha")
    _as(client, _user(db, "meena"))
    client.post(f"/teacher/student/delete/{child.id}", data={"confirm_fees": "1"})
    assert db.session.get(StudentProfile, child.id)


def _full_records(db, teacher):
    course, batch = _class(db, teacher)
    child = _child(db, batch, "Asha")
    exam = _exam(db, batch)
    cs = ClassSession(batch_id=batch.id, date=ist_today(), label="Class")
    hw = Homework(batch_id=batch.id, title="Sums", due_date=ist_today())
    start = datetime.datetime(2026, 1, 1, 10)
    db.session.add_all([cs, hw, ClassSchedule(
        batch_id=batch.id, teacher_id=teacher.id, title="Maths", start_time=start,
        end_time=start + datetime.timedelta(hours=1))])
    db.session.flush()
    db.session.add_all([
        Score(exam_id=exam.id, student_id=child.id, marks_obtained=9),
        Attendance(session_id=cs.id, student_id=child.id, is_present=True),
        HomeworkStatus(homework_id=hw.id, student_id=child.id),
        FeeLedger(student_profile_id=child.id, class_id=course.id, month_year=current_fee_month(),
                  amount_due=500, status="unpaid"),
    ])
    db.session.commit()
    return course, batch, child


def test_deleting_a_student_clears_every_child_row(client, db, fk_on):
    teacher = _user(db, "ravi")
    _, _, child = _full_records(db, teacher)
    _as(client, teacher)
    client.post(f"/teacher/student/delete/{child.id}")
    for model in (StudentProfile, Score, Attendance, HomeworkStatus, FeeLedger):
        assert model.query.count() == 0, model.__name__
    assert Exam.query.count() == ClassSession.query.count() == 1


@pytest.mark.parametrize("what", ["batch", "class"])
def test_batch_and_class_with_timetable_can_be_deleted(client, db, fk_on, what):
    teacher = _user(db, "ravi")
    course, batch, _ = _full_records(db, teacher)
    course_id, batch_id = course.id, batch.id
    _as(client, teacher)
    url = f"/batch/delete/{batch_id}" if what == "batch" else f"/teacher/class/delete/{course_id}"
    assert client.post(url).status_code == 302
    db.session.expire_all()
    assert db.session.get(Batch, batch_id) is None
    assert ClassSchedule.query.count() == StudentProfile.query.count() == 0
    assert (db.session.get(CourseClass, course_id) is None) == (what == "class")


def test_confirmed_fees_need_a_clear_yes(client, db):
    teacher = _user(db, "ravi")
    course, batch = _class(db, teacher)
    child = _child(db, batch, "Asha")
    db.session.add(FeeLedger(student_profile_id=child.id, class_id=course.id,
                             month_year="May 2026", amount_due=1500, status="confirmed"))
    db.session.commit()
    _as(client, teacher)
    url = f"/teacher/student/delete/{child.id}"
    client.post(url)
    message = _flashes(client)
    assert "1 fee payment" in message and "1,500" in message
    r = client.post(url, json={})
    assert r.status_code == 409 and r.get_json()["needs_confirm"] is True
    assert db.session.get(StudentProfile, child.id) and FeeLedger.query.count() == 1
    assert client.post(url, json={"confirm_fees": "1"}).get_json()["success"] is True
    assert FeeLedger.query.count() == 0


# ── 3. Marks ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("marks", ["-1", "21", "nan", "inf", "abc"])
def test_add_marks_refuses_impossible_marks(client, db, marks):
    teacher = _user(db, "ravi")
    _, batch = _class(db, teacher)
    child = _child(db, batch, "Asha")
    _as(client, teacher)
    client.post(f"/student/{child.id}/add_marks", data={
        "topic_name": "Unit 1", "marks_obtained": marks, "total_marks": "20",
        "test_date": ist_today().isoformat()})
    assert Score.query.count() == Exam.query.count() == 0


def test_add_marks_refuses_a_second_total_for_the_same_test(client, db):
    teacher = _user(db, "ravi")
    _, batch = _class(db, teacher)
    child = _child(db, batch, "Asha")
    exam = _exam(db, batch, total=20)
    _as(client, teacher)
    client.post(f"/student/{child.id}/add_marks", data={
        "topic_name": "unit 1", "marks_obtained": "80", "total_marks": "100",
        "test_date": ist_today().isoformat()})
    assert Score.query.count() == 0
    assert db.session.get(Exam, exam.id).total_marks == 20


def test_exam_from_another_batch_is_not_found(client, db):
    teacher = _user(db, "ravi")
    _, mine = _class(db, teacher)
    _, theirs = _class(db, _user(db, "meena"))
    child = _child(db, theirs, "Zoya")
    exam = _exam(db, theirs)
    _as(client, teacher)
    url = f"/batch/{mine.id}/grade/{exam.id}"
    assert client.get(url).status_code == 404
    assert client.post(url, data={f"marks_{child.id}": "5"}).status_code == 404
    assert client.post(url + "/draft").status_code == 404
    assert Score.query.count() == 0


def test_grading_keeps_good_marks_names_bad_ones_and_clears_blanks(client, db, sent):
    teacher = _user(db, "ravi")
    _, batch = _class(db, teacher)
    good, bad, blank = (_child(db, batch, n, "9876543210") for n in ("Asha", "Bala", "Chitra"))
    exam = _exam(db, batch)
    db.session.add_all([Score(exam_id=exam.id, student_id=bad.id, marks_obtained=7),
                        Score(exam_id=exam.id, student_id=blank.id, marks_obtained=8)])
    db.session.commit()
    _as(client, teacher)
    client.post(f"/batch/{batch.id}/grade/{exam.id}", data={
        f"marks_{good.id}": "18.5", f"marks_{bad.id}": "99", f"marks_{blank.id}": ""})
    message = _flashes(client)
    assert "Bala" in message and "Asha" not in message
    assert {s.student_id: s.marks_obtained for s in Score.query} == {good.id: 18.5, bad.id: 7}
    assert sent["result"] == []  # nobody ticked "tell parents"


# ── 4. What the class page is given ─────────────────────────────────────────

def test_class_page_gets_real_exam_ids(client, db, app):
    from flask import template_rendered
    teacher = _user(db, "ravi")
    course, batch = _class(db, teacher)
    child = _child(db, batch, "Asha")
    exam = _exam(db, batch)
    db.session.add(Score(exam_id=exam.id, student_id=child.id, marks_obtained=10))
    db.session.commit()
    seen = {}

    def grab(sender, template, context, **_):
        seen.update(context)

    _as(client, teacher)
    with template_rendered.connected_to(grab, app):
        client.get(f"/course/{course.id}?batch_id={batch.id}")
    row = seen["batch_exams"][0]
    assert (row["id"], row["batch_id"], row["graded"], row["student_count"]) == (exam.id, batch.id, 1, 1)
    assert row["average_pct"] == 50


# ── 5. Attendance ───────────────────────────────────────────────────────────

def test_attendance_today_opens_one_session(client, db):
    teacher = _user(db, "ravi")
    _, batch = _class(db, teacher)
    _child(db, batch, "Asha")
    _as(client, teacher)
    url = f"/batch/{batch.id}/attendance-today"
    assert client.get(url).status_code == 405
    first, second = client.post(url), client.post(url)
    assert first.status_code == 302 and first.headers["Location"] == second.headers["Location"]
    assert ClassSession.query.count() == 1


def test_attendance_today_is_for_the_batchs_teacher(client, db):
    _, batch = _class(db, _user(db, "ravi"))
    _as(client, _user(db, "meena"))
    assert client.post(f"/batch/{batch.id}/attendance-today").status_code == 403
    assert ClassSession.query.count() == 0


def _session(db, batch, day):
    cs = ClassSession(batch_id=batch.id, date=day, label="Class")
    db.session.add(cs)
    db.session.commit()
    return cs


def test_saving_again_messages_only_newly_absent(client, db, sent):
    teacher = _user(db, "ravi")
    _, batch = _class(db, teacher)
    a = _child(db, batch, "Asha", "9876543210")
    b = _child(db, batch, "Bala", "9876543211")
    cs = _session(db, batch, ist_today())
    _as(client, teacher)
    url = f"/session/{cs.id}/attendance"
    r = client.post(url, data={"present": [str(b.id)]})
    assert "saved=1" in r.headers["Location"]
    client.post(url, data={"present": [str(b.id)]})
    assert sent["absent"] == ["Asha"]
    client.post(url, data={"present": []})
    assert sent["absent"] == ["Asha", "Bala"]
    assert Attendance.query.count() == 2
    assert a.id != b.id


def test_old_session_sends_nothing(client, db, sent):
    teacher = _user(db, "ravi")
    _, batch = _class(db, teacher)
    _child(db, batch, "Asha", "9876543210")
    cs = _session(db, batch, ist_today() - datetime.timedelta(days=3))
    _as(client, teacher)
    client.post(f"/session/{cs.id}/attendance", data={"present": []})
    assert sent["absent"] == []


def test_child_who_joined_later_is_not_marked_absent(client, db, sent):
    teacher = _user(db, "ravi")
    _, batch = _class(db, teacher)
    long_ago = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=30)
    old = _child(db, batch, "Asha", created_at=long_ago)
    new = _child(db, batch, "Newcomer")
    cs = _session(db, batch, ist_today() - datetime.timedelta(days=5))
    _as(client, teacher)
    client.post(f"/session/{cs.id}/attendance", data={"present": []})
    assert [r.student_id for r in Attendance.query] == [old.id]
    assert new.id != old.id


# ── 6 & 7. Phones and profile ───────────────────────────────────────────────

def test_typed_phone_number_opens_no_childs_records(client, db):
    _, batch = _class(db, _user(db, "ravi"))
    _child(db, batch, "Asha", "+919876543210")
    stranger = _user(db, "meena", phone_number="+919876543210", phone_verified=False)
    assert not stranger.is_parent_account
    assert StudentProfile.query_for_verified_phone(stranger).count() == 0
    stranger.phone_verified = True
    db.session.commit()
    assert stranger.is_parent_account
    stranger.phone_number = "+919999943210"  # last digits alone are not enough
    db.session.commit()
    assert not stranger.is_parent_account


def test_changing_phone_needs_checking_again(client, db):
    me = _user(db, "ravi", phone_number="+919876543210", phone_verified=True)
    _user(db, "meena", phone_number="+919812345678")
    _as(client, me)
    url, headers = "/settings/update-profile", {"Accept": "application/json"}
    r = client.post(url, json={"phone_number": "098123 45678"}, headers=headers)
    assert r.status_code == 409
    assert client.post(url, json={"phone_number": "98111 22333"}, headers=headers).status_code == 200
    db.session.refresh(me)
    assert (me.phone_number, me.phone_verified) == ("+919811122333", False)


def _institute(db, *teachers, owner=None):
    owner = owner or _user(db, "owner")
    inst = InstituteService.create_institute(name="Angle", admin_user_id=owner.id)
    for t in teachers:
        t.primary_institute_id = inst.id
        db.session.add(InstituteTeacher(institute_id=inst.id, user_id=t.id, is_active=True))
    db.session.commit()
    return inst, owner


def test_saving_profile_never_moves_institute(client, db):
    teacher, solo = _user(db, "ravi"), _user(db, "solo")
    inst, _ = _institute(db, teacher)
    for user in (teacher, solo):
        _as(client, user)
        client.post("/settings/update-profile", json={"display_name": "New", "institute_name": "Other"})
    db.session.expire_all()
    assert teacher.primary_institute_id == inst.id
    assert solo.primary_institute_id is None
    assert Institute.query.count() == 1


# ── 8 & 9. Logging in and signing up ────────────────────────────────────────

def test_family_code_and_pin_log_the_student_in(client, db):
    _, batch = _class(db, _user(db, "ravi"))
    _child(db, batch, "Asha", family_access_code="TT-ASHA01", account_status="active",
           student_pin=generate_password_hash("4821"))
    page = client.get("/login").get_data(as_text=True)
    assert 'name="family_access_code"' in page and 'name="student_pin"' in page
    client.post("/login", data={"login_type": "student", "family_access_code": "tt-asha01",
                                "student_pin": "4821"})
    with client.session_transaction() as sess:
        assert sess.get("_user_id")


def _signup(client, **kw):
    data = {"role": "student", "name": "Asha", "email": "new@v2.test", "username": "new@v2.test",
            "password": "Passw0rd!x", "confirm_password": "Passw0rd!x", "age": "15", "terms": "on"}
    data.update(kw)
    client.post("/signup", data=data)
    return User.query.filter_by(username="new@v2.test").first()


def test_signup_needs_matching_passwords(client, db):
    assert _signup(client, age="19", confirm_password="Different1!") is None


def test_parent_email_is_only_for_under_18(client, db):
    assert _signup(client, age="15") is None
    assert _signup(client, age="19") is not None


# ── 10. Institutes and other teachers ───────────────────────────────────────

def test_owner_can_open_a_teachers_class_but_a_stranger_cannot(client, db):
    teacher = _user(db, "ravi")
    inst, owner = _institute(db, teacher)
    course, batch = _class(db, teacher, institute_id=inst.id)
    stranger = _user(db, "meena")
    for who, code in ((owner, 200), (stranger, 403)):
        _as(client, who)
        assert client.get(f"/course/{course.id}").status_code == code
        assert client.get(f"/class/{course.id}/study-lab").status_code == code
        assert client.get(f"/api/analytics/radar/{course.id}").status_code == code
        r = client.post("/api/students", json={"name": f"Kid {code}", "classId": batch.id})
        assert (r.status_code == 201) == (code == 200)
    assert [p.name for p in StudentProfile.query] == ["Kid 200"]


def test_one_pending_invite_per_email(db, app):
    inst, owner = _institute(db)
    for address in ("New@Teacher.com", "new@teacher.com "):
        InstituteService.invite_teacher(inst.id, address.strip(), inviter_id=owner.id)
    assert InstituteInvitation.query.filter_by(institute_id=inst.id).count() == 1


# ── 11 to 16 ────────────────────────────────────────────────────────────────

def test_homework_cannot_be_moved_to_the_past(client, db):
    teacher = _user(db, "ravi")
    _, batch = _class(db, teacher)
    due = ist_today() + datetime.timedelta(days=2)
    hw = Homework(batch_id=batch.id, title="Sums", due_date=due)
    db.session.add(hw)
    db.session.commit()
    _as(client, teacher)
    client.post(f"/homework/{hw.id}/extend",
                data={"due_date": (ist_today() - datetime.timedelta(days=1)).isoformat()})
    db.session.refresh(hw)
    assert str(hw.due_date)[:10] == due.isoformat()


def test_new_student_gets_open_homework_only(client, db):
    teacher = _user(db, "ravi")
    _, batch = _class(db, teacher)
    db.session.add_all([
        Homework(batch_id=batch.id, title="Open", due_date=ist_today() + datetime.timedelta(days=2)),
        Homework(batch_id=batch.id, title="Over", due_date=ist_today() - datetime.timedelta(days=2))])
    db.session.commit()
    _as(client, teacher)
    client.post(f"/batch/{batch.id}/add_student", data={"student_name": "Newcomer"})
    assert [s.homework.title for s in HomeworkStatus.query] == ["Open"]


def test_ai_off_costs_nothing(client, db, monkeypatch):
    import app
    monkeypatch.setattr(app, "gemini_client", None)
    teacher = _user(db, "ravi", ai_credits=5)
    _, batch = _class(db, teacher)
    child = _child(db, batch, "Asha")
    exam = _exam(db, batch)
    db.session.add(Score(exam_id=exam.id, student_id=child.id, marks_obtained=9))
    db.session.commit()
    _as(client, teacher)
    r = client.post(f"/ai_insight/{child.id}")
    assert r.status_code == 503 and "error" in r.get_json()
    db.session.refresh(teacher)
    assert teacher.ai_credits == 5


def test_csv_cannot_carry_a_formula(client, db):
    teacher = _user(db, "ravi")
    _, batch = _class(db, teacher)
    _child(db, batch, "=HYPERLINK(1)")
    _as(client, teacher)
    body = client.get("/export/students.csv").get_data(as_text=True)
    assert "'=HYPERLINK(1)" in body


def test_errors_are_friendly_pages_or_json(client, db):
    page = client.get("/no-such-page")
    assert page.status_code == 404 and b"<html" in page.data
    api = client.get("/api/no-such-thing")
    assert api.status_code == 404 and api.get_json()["success"] is False
