"""Pages that list many students must not run one query per student.

Each test builds a class twice, once small and once larger, and checks the
page runs the same number of database queries both times (audit points 2,
3 and 14).
"""
import contextlib
import datetime

from sqlalchemy import event

from app.models.assessment import Exam, Score
from app.models.course import Batch, CourseClass
from app.models.student import StudentProfile
from app.models.user import User


@contextlib.contextmanager
def count_queries(db):
    statements = []

    def _before(conn, cursor, statement, params, context, executemany):
        statements.append(statement)

    engine = db.engine
    event.listen(engine, "before_cursor_execute", _before)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", _before)


def _login(client, user):
    uid = user if isinstance(user, int) else user.id
    with client.session_transaction() as sess:
        sess["_user_id"] = str(uid)


def _teacher(db, username):
    t = User(username=username, password_hash="x", role="teacher",
             plan_type="enterprise", is_verified=True, is_approved=True)
    db.session.add(t)
    db.session.commit()
    return t


def _class_with_students(db, teacher, n_students, n_exams=3):
    course = CourseClass(grade_level=10, subject="Maths", user_id=teacher.id,
                         class_code=f"C{teacher.id}{n_students}")
    db.session.add(course)
    db.session.commit()
    batch = Batch(name="Main Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()
    exams = []
    for i in range(n_exams):
        e = Exam(batch_id=batch.id, name=f"Test {i}", date=datetime.date(2026, 11, i + 1),
                 total_marks=50)
        db.session.add(e)
        exams.append(e)
    db.session.commit()
    for i in range(n_students):
        sp = StudentProfile(name=f"Student {i}", batch_id=batch.id,
                            family_access_code=f"F{course.id}-{i}")
        db.session.add(sp)
        db.session.flush()
        for e in exams:
            db.session.add(Score(exam_id=e.id, student_id=sp.id, marks_obtained=20 + i))
    db.session.commit()
    return course, batch


def _queries_for(client, db, url):
    from flask import g
    # Tests share one app context, so Flask-Login's cached user would leak
    # from the previous request.
    g.pop("_login_user", None)
    db.session.expunge_all()
    client.get(url)  # warm-up: first visit does one-off work (session token etc.)
    g.pop("_login_user", None)
    db.session.expunge_all()
    with count_queries(db) as stmts:
        resp = client.get(url)
    assert resp.status_code == 200, (resp.status_code, resp.get_data(as_text=True)[:300])
    return len(stmts)


def test_class_page_queries_do_not_grow_with_students(client, db):
    t1 = _teacher(db, "qc_small@test.com")
    small, small_batch = _class_with_students(db, t1, 3)
    t2 = _teacher(db, "qc_large@test.com")
    large, large_batch = _class_with_students(db, t2, 12)

    url_small = f"/course/{small.id}?batch_id={small_batch.id}"
    url_large = f"/course/{large.id}?batch_id={large_batch.id}"
    t1_id, t2_id = t1.id, t2.id

    _login(client, t1_id)
    q_small = _queries_for(client, db, url_small)
    _login(client, t2_id)
    q_large = _queries_for(client, db, url_large)

    assert q_large == q_small, (q_small, q_large)


def test_class_page_averages_still_correct(client, db, app):
    t = _teacher(db, "qc_avg@test.com")
    _, batch = _class_with_students(db, t, 2)
    students = StudentProfile.query.filter_by(batch_id=batch.id).order_by(StudentProfile.id).all()
    before = [s.average_percentage for s in students]
    StudentProfile.preload_scores(students)
    after = [s.average_percentage for s in students]
    assert before == after == [40.0, 42.0]
    assert len(students[0].test_records) == 3


def test_my_classes_page_queries_do_not_grow_with_classes(client, db):
    from app.models.attendance import Attendance, ClassSession

    def build(username, n_classes):
        t = _teacher(db, username)
        for k in range(n_classes):
            course, batch = _class_with_students(db, t, 3 + k)
            course.grade_level = 6 + k
            for d in (10, 11):
                sess = ClassSession(batch_id=batch.id, date=datetime.date(2026, 11, d))
                db.session.add(sess)
                db.session.flush()
                for sp in StudentProfile.query.filter_by(batch_id=batch.id).all():
                    db.session.add(Attendance(session_id=sess.id, student_id=sp.id, is_present=True))
            db.session.commit()
        return t.id

    small_id = build("mc_small@test.com", 1)
    large_id = build("mc_large@test.com", 4)

    _login(client, small_id)
    q_small = _queries_for(client, db, "/classes")
    _login(client, large_id)
    q_large = _queries_for(client, db, "/classes")
    assert q_large == q_small, (q_small, q_large)
