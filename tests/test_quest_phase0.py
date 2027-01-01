"""Quest Map phase 0: per-student stars, chapter order, working badges."""
import datetime
import uuid

from werkzeug.security import generate_password_hash

from app.models.assessment import Exam, Homework, HomeworkStatus, Quiz, QuizAttempt, Score
from app.models.course import Batch, CourseClass
from app.models.curriculum import Topic
from app.models.student import StudentBadge, StudentProfile
from app.models.user import User
from services.quest_service import mastery_score, quest_summary_line, stars_for, student_chapters


def _setup(db):
    teacher = User(username=f"t{uuid.uuid4().hex[:6]}@test.com", password_hash=generate_password_hash("pass1234"),
                   role="teacher", plan_type="enterprise", is_verified=True, is_approved=True)
    db.session.add(teacher)
    db.session.flush()
    course = CourseClass(grade_level=9, subject="Maths", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()
    batch = Batch(name="Morning", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()
    a = StudentProfile(name="Anu", batch_id=batch.id, access_token=str(uuid.uuid4()), family_access_code="QA-1")
    b = StudentProfile(name="Biju", batch_id=batch.id, access_token=str(uuid.uuid4()), family_access_code="QB-1")
    db.session.add_all([a, b])
    db.session.flush()
    return teacher, course, batch, a, b


# ── Star rules ───────────────────────────────────────────────────────────
def test_star_rules():
    assert stars_for(None, taught=False, has_quiz=False) == 0
    assert stars_for(None, taught=True, has_quiz=False) == 1
    assert stars_for(95, taught=True, has_quiz=True) == 3
    assert stars_for(95, taught=True, has_quiz=False) == 2   # 3 stars needs a quiz
    assert stars_for(95, taught=False, has_quiz=True) == 1   # not taught yet: 1 at most
    assert stars_for(75, taught=True, has_quiz=True) == 2
    assert stars_for(10, taught=True, has_quiz=True) == 1    # taught shows at least one
    assert mastery_score(None, 0, 0) is None
    assert mastery_score(100, 0, 0) == 100
    assert mastery_score(None, 1, 2) == 50
    assert mastery_score(80, 2, 2) == 86.0


def test_stars_differ_between_students(db):
    _, course, batch, a, b = _setup(db)
    t = Topic(name="Linear Equations", course_id=course.id, is_completed=True)
    db.session.add(t)
    db.session.flush()
    quiz = Quiz(topic_id=t.id, title="Quiz", content={"questions": []})
    db.session.add(quiz)
    db.session.flush()
    db.session.add(QuizAttempt(quiz_id=quiz.id, student_id=a.id, score=10, total_marks=10))
    hw = Homework(batch_id=batch.id, title="Ex 2.1", due_date=datetime.date.today(), topic_name="linear equations ")
    db.session.add(hw)
    db.session.flush()
    db.session.add(HomeworkStatus(homework_id=hw.id, student_id=a.id, is_completed=True))
    db.session.commit()

    anu = student_chapters(a)[0]
    biju = student_chapters(b)[0]
    assert anu["stars"] == 3 and anu["homework_done"] == 1
    assert biju["stars"] == 1 and biju["homework_total"] == 1 and biju["homework_done"] == 0


def test_chapters_follow_teacher_order(db):
    _, course, _, a, _ = _setup(db)
    first = Topic(name="B chapter", course_id=course.id, order_index=1, unit_name="Unit 1")
    second = Topic(name="A chapter", course_id=course.id, order_index=0)
    db.session.add_all([first, second])
    db.session.commit()
    names = [c["name"] for c in student_chapters(a)]
    assert names == ["A chapter", "B chapter"]
    assert student_chapters(a)[1]["unit"] == "Unit 1"


def test_summary_line():
    assert quest_summary_line([]) == "No chapters on the Quest Map yet"
    line = quest_summary_line([
        {"taught": True, "stars": 3}, {"taught": True, "stars": 1}, {"taught": False, "stars": 0},
    ])
    assert line == "2 of 3 chapters taught · 4 stars of 9 · 1 chapter at 3 stars"


# ── Badges ───────────────────────────────────────────────────────────────
def test_exam_badges_are_given_once(db):
    from utils.badge_logic import check_exam_badges
    teacher, course, batch, a, _ = _setup(db)
    exam = Exam(name="Unit test", batch_id=batch.id, total_marks=20, date=datetime.date.today())
    db.session.add(exam)
    db.session.flush()
    score = Score(exam_id=exam.id, student_id=a.id, marks_obtained=20)
    db.session.add(score)
    db.session.commit()

    check_exam_badges(score)
    check_exam_badges(score)
    codes = sorted(sb.badge.code for sb in StudentBadge.query.filter_by(student_profile_id=a.id))
    assert codes == ["exam_ace", "participation"]


def test_fee_badge_only_for_confirmed(db):
    from types import SimpleNamespace
    from utils.badge_logic import check_fee_badges
    _, _, _, a, _ = _setup(db)
    db.session.commit()
    check_fee_badges(SimpleNamespace(status="pending", student_id=a.id))
    assert StudentBadge.query.filter_by(student_profile_id=a.id).count() == 0


# ── Teacher ordering ─────────────────────────────────────────────────────
def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)
        sess["_fresh"] = True
        if getattr(user, "session_token", None):
            sess["session_token"] = user.session_token


def test_teacher_moves_chapter_and_sets_unit(client, db):
    teacher, course, _, _, _ = _setup(db)
    t1 = Topic(name="One", course_id=course.id)
    t2 = Topic(name="Two", course_id=course.id)
    db.session.add_all([t1, t2])
    db.session.commit()
    _login(client, teacher)

    resp = client.post(f"/topic/{t2.id}/move", data={"direction": "up"})
    assert resp.status_code in (302, 303)
    db.session.expire_all()
    assert [t.name for t in db.session.get(CourseClass, course.id).topics] == ["Two", "One"]

    resp = client.post(f"/topic/{t1.id}/unit", data={"unit_name": "Unit 1: Numbers"})
    assert resp.status_code in (302, 303)
    db.session.expire_all()
    assert db.session.get(Topic, t1.id).unit_name == "Unit 1: Numbers"


def test_other_teacher_cannot_move_chapter(client, db):
    _, course, _, _, _ = _setup(db)
    t1 = Topic(name="One", course_id=course.id)
    db.session.add(t1)
    stranger = User(username="stranger@test.com", password_hash=generate_password_hash("pass1234"),
                    role="teacher", plan_type="enterprise", is_verified=True, is_approved=True)
    db.session.add(stranger)
    db.session.commit()
    _login(client, stranger)
    assert client.post(f"/topic/{t1.id}/move", data={"direction": "up"}).status_code == 403
    assert client.post(f"/topic/{t1.id}/unit", data={"unit_name": "X"}).status_code == 403


def test_parent_api_sends_stars(client, db):
    _, course, _, a, _ = _setup(db)
    db.session.add(Topic(name="Taught one", course_id=course.id, is_completed=True))
    db.session.commit()
    data = client.get(f"/api/portal/parent/{a.access_token}").get_json()
    assert data["quest_map"][0]["stars"] == 1


def test_student_quest_api_shows_own_stars(client, db):
    _, course, _, a, _ = _setup(db)
    db.session.add_all([
        Topic(name="Second", course_id=course.id, order_index=1, is_completed=True, unit_name="Unit 1"),
        Topic(name="First", course_id=course.id, order_index=0, is_completed=True, unit_name="Unit 1"),
    ])
    student = User(username="anu@test.com", password_hash=generate_password_hash("pass1234"),
                   role="student", is_verified=True, is_approved=True)
    db.session.add(student)
    db.session.flush()
    a.student_user_id = student.id
    db.session.commit()
    _login(client, student)
    data = client.get("/api/student/quest_data").get_json()
    topics = data["courses"][0]["topics"]
    assert [t["name"] for t in topics] == ["First", "Second"]
    assert all(t["stars"] == 1 and t["unit"] == "Unit 1" for t in topics)
    assert data["quest"]["stars_earned"] == 2 and data["quest"]["stars_possible"] == 6
