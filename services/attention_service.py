"""Which children should the teacher check on, and why.

Plain rules, no scores and no AI. A child is listed when any of these is true:

* absent from the last 2 classes, or from 3 or more of the last 6;
* the latest test is at least 15 points (out of 100) below their two earlier
  tests, and they fell at least 10 points more than the rest of the batch
  (so one hard paper does not flag everybody);
* 3 or more homeworks from the last 30 days are past due and not done, counting
  only homework that at least half the batch finished.

A record that does not exist means "we don't know". It never counts as absent,
as zero marks or as homework not done.
"""
import datetime
from collections import defaultdict

from app.extensions import db
from app.utils import ist_today, whatsapp_chat_link

ABSENT_IN_A_ROW = 2
RECENT_CLASSES = 6
ABSENT_OF_RECENT = 3
MARKS_DROP = 15
MARKS_DROP_VS_BATCH = 10
HOMEWORK_MISSED = 3
HOMEWORK_DAYS = 30
CLASS_DAYS = 45
TEST_DAYS = 60


def attendance_reason(marks):
    """``marks``: this child's records in the batch's latest classes, newest
    first; True came, False absent, None not recorded."""
    marks = list(marks)[:RECENT_CLASSES]
    if len(marks) >= ABSENT_IN_A_ROW and all(m is False for m in marks[:ABSENT_IN_A_ROW]):
        run = 0
        for m in marks:
            if m is not False:
                break
            run += 1
        return f"Missed the last {run} classes"
    known = [m for m in marks if m is not None]
    absent = sum(1 for m in known if m is False)
    if absent >= ABSENT_OF_RECENT:
        return f"Missed {absent} of the last {len(known)} classes"
    return None


def marks_drop(percentages):
    """How far the latest test is below the mean of the two before it.
    ``percentages`` oldest first. None with fewer than 3 marks."""
    if len(percentages) < 3:
        return None
    return (percentages[-3] + percentages[-2]) / 2 - percentages[-1]


def marks_reason(percentages, others_drops):
    drop = marks_drop(percentages)
    if drop is None or drop < MARKS_DROP:
        return None
    others = sum(others_drops) / len(others_drops) if others_drops else 0
    if drop - others < MARKS_DROP_VS_BATCH:
        return None
    earlier = (percentages[-3] + percentages[-2]) / 2
    return f"Last test {percentages[-1]:.0f}%, earlier tests about {earlier:.0f}%"


def homework_reason(missed):
    if missed < HOMEWORK_MISSED:
        return None
    return f"{missed} homeworks not done this month"


def children_to_check(batch_ids, teacher_name="", today=None, limit=5):
    """Children who need a look, most reasons first. A fixed number of queries,
    whatever the number of children."""
    from app.models import (
        Attendance, ClassSession, Exam, Homework, HomeworkStatus, Score, StudentProfile,
    )

    batch_ids = list(batch_ids)
    if not batch_ids:
        return []
    today = today or ist_today()

    students = (
        db.session.query(StudentProfile.id, StudentProfile.name,
                         StudentProfile.batch_id, StudentProfile.parent_phone)
        .filter(StudentProfile.batch_id.in_(batch_ids))
        .all()
    )
    if not students:
        return []
    by_batch = defaultdict(list)
    for s in students:
        by_batch[s.batch_id].append(s)
    reasons = defaultdict(list)

    # Classes
    rows = (
        db.session.query(ClassSession.batch_id, ClassSession.date, ClassSession.id,
                         Attendance.student_id, Attendance.is_present)
        .join(Attendance, Attendance.session_id == ClassSession.id)
        .filter(ClassSession.batch_id.in_(batch_ids),
                ClassSession.date <= today,
                ClassSession.date >= today - datetime.timedelta(days=CLASS_DAYS))
        .all()
    )
    classes = defaultdict(lambda: defaultdict(dict))
    for batch_id, date, session_id, student_id, present in rows:
        classes[batch_id][(date, session_id)][student_id] = present
    for batch_id, sessions in classes.items():
        latest = sorted(sessions, reverse=True)[:RECENT_CLASSES]
        for s in by_batch[batch_id]:
            reason = attendance_reason([sessions[key].get(s.id) for key in latest])
            if reason:
                reasons[s.id].append(reason)

    # Tests
    rows = (
        db.session.query(Exam.batch_id, Exam.date, Exam.id, Exam.total_marks,
                         Score.student_id, Score.marks_obtained)
        .join(Score, Score.exam_id == Exam.id)
        .filter(Exam.batch_id.in_(batch_ids), Exam.date <= today)
        .order_by(Exam.date, Exam.id)
        .all()
    )
    latest_test = {}
    marks = defaultdict(list)
    for batch_id, date, exam_id, total, student_id, got in rows:
        if got is None or not total:
            continue
        latest_test[batch_id] = (date, exam_id)
        marks[(batch_id, student_id)].append((exam_id, got / total * 100))
    for batch_id, (date, exam_id) in latest_test.items():
        if date < today - datetime.timedelta(days=TEST_DAYS):
            continue
        # Only children who sat the latest test can be compared on it.
        lists = {
            s.id: [pct for _, pct in marks[(batch_id, s.id)]]
            for s in by_batch[batch_id]
            if marks[(batch_id, s.id)] and marks[(batch_id, s.id)][-1][0] == exam_id
        }
        drops = {sid: marks_drop(p) for sid, p in lists.items()}
        for sid, percentages in lists.items():
            others = [d for other, d in drops.items() if other != sid and d is not None]
            reason = marks_reason(percentages, others)
            if reason:
                reasons[sid].append(reason)

    # Homework
    rows = (
        db.session.query(Homework.id, HomeworkStatus.student_id, HomeworkStatus.is_completed)
        .join(HomeworkStatus, HomeworkStatus.homework_id == Homework.id)
        .filter(Homework.batch_id.in_(batch_ids),
                Homework.due_date < today,
                Homework.due_date >= today - datetime.timedelta(days=HOMEWORK_DAYS))
        .all()
    )
    homework = defaultdict(dict)
    for homework_id, student_id, done in rows:
        homework[homework_id][student_id] = done
    missed = defaultdict(int)
    for statuses in homework.values():
        if sum(1 for d in statuses.values() if d) * 2 < len(statuses):
            continue
        for student_id, done in statuses.items():
            if not done:
                missed[student_id] += 1
    for student_id, count in missed.items():
        reason = homework_reason(count)
        if reason:
            reasons[student_id].append(reason)

    flagged = [s for s in students if reasons.get(s.id)]
    flagged.sort(key=lambda s: (-len(reasons[s.id]), s.name))
    hello = f"Hello, this is {teacher_name}. " if teacher_name else "Hello. "
    return [
        {
            "id": s.id,
            "name": s.name,
            "batch_id": s.batch_id,
            "reasons": reasons[s.id],
            "wa_url": whatsapp_chat_link(
                s.parent_phone,
                f"{hello}I wanted to talk with you about {s.name}'s classes. "
                "When is a good time to call?",
            ),
        }
        for s in flagged[:limit]
    ]
