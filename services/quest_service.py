"""The Quest Map for one student: chapters in the teacher's order, with that
student's own mastery score and stars.

Until January 2027 a chapter counted as "mastered" for the whole class as soon
as the teacher ticked it as taught. Stars now come from what this student did:

* the teacher has taught the chapter (needed for any star above one),
* homework set on this chapter that the student marked done,
* the student's best quiz or practice-quest score on this chapter.

Rules a child can read:
* 1 star: the chapter is taught, or a score of 40 or more.
* 2 stars: a score of 70 or more, and the chapter is taught.
* 3 stars: a score of 90 or more, taught, and the score includes a quiz.
"""
from app import Homework, HomeworkStatus, db
from app.models.assessment import Quiz, QuizAttempt

STAR_THRESHOLDS = (40, 70, 90)
QUIZ_WEIGHT = 0.7
HOMEWORK_WEIGHT = 0.3


def _norm(name):
    return " ".join((name or "").lower().split())


def stars_for(score, taught, has_quiz):
    """Stars 0-3 from a 0-100 score. ``score`` may be None (no evidence yet)."""
    if score is None:
        return 1 if taught else 0
    stars = sum(1 for t in STAR_THRESHOLDS if score >= t)
    if not has_quiz:
        stars = min(stars, 2)
    if not taught:
        stars = min(stars, 1)
    elif stars == 0:
        stars = 1  # taught always shows at least one star
    return stars


def mastery_score(quiz_best, hw_done, hw_total):
    """0-100 from the best quiz % and the share of chapter homework done."""
    parts = []
    if quiz_best is not None:
        parts.append((quiz_best, QUIZ_WEIGHT))
    if hw_total:
        parts.append((hw_done / hw_total * 100, HOMEWORK_WEIGHT))
    if not parts:
        return None
    weight = sum(w for _, w in parts)
    return round(sum(v * w for v, w in parts) / weight, 1)


def _quiz_best(profile_id, topic_ids):
    if not topic_ids:
        return {}
    rows = (
        db.session.query(Quiz.topic_id, QuizAttempt.score, QuizAttempt.total_marks)
        .join(QuizAttempt, QuizAttempt.quiz_id == Quiz.id)
        .filter(QuizAttempt.student_id == profile_id, Quiz.topic_id.in_(topic_ids))
        .all()
    )
    best = {}
    for topic_id, score, total in rows:
        if not total:
            continue
        pct = round(score / total * 100, 1)
        if pct > best.get(topic_id, -1):
            best[topic_id] = pct
    # Practice quests (Quest Pass) count like quizzes.
    from services.quest_pass import practice_best
    for topic_id, pct in practice_best(profile_id, topic_ids).items():
        if pct > best.get(topic_id, -1):
            best[topic_id] = pct
    return best


def _homework_by_topic(profile):
    """normalised chapter name -> (done, total) for this student's batch."""
    if not profile.batch_id:
        return {}
    rows = (
        db.session.query(Homework.topic_name, HomeworkStatus.is_completed)
        .outerjoin(
            HomeworkStatus,
            (HomeworkStatus.homework_id == Homework.id) & (HomeworkStatus.student_id == profile.id),
        )
        .filter(Homework.batch_id == profile.batch_id, Homework.topic_name.isnot(None))
        .all()
    )
    out = {}
    for name, done in rows:
        key = _norm(name)
        if not key:
            continue
        d, t = out.get(key, (0, 0))
        out[key] = (d + (1 if done else 0), t + 1)
    return out


def student_chapters(profile):
    """The chapters of this student's class, in order, with their own stars.

    Returns a list of dicts: id, name, unit, taught, quiz_best, homework_done,
    homework_total, score, stars.
    """
    cc = profile.batch.course_class if profile and profile.batch else None
    if not cc:
        return []
    topics = list(cc.topics)  # ordered by (order_index, id) on the relationship
    quiz_best = _quiz_best(profile.id, [t.id for t in topics])
    homework = _homework_by_topic(profile)
    chapters = []
    for t in topics:
        q = quiz_best.get(t.id)
        hw_done, hw_total = homework.get(_norm(t.name), (0, 0))
        score = mastery_score(q, hw_done, hw_total)
        taught = bool(t.is_completed)
        chapters.append({
            "id": t.id,
            "name": t.name,
            "unit": t.unit_name or None,
            "taught": taught,
            "quiz_best": q,
            "homework_done": hw_done,
            "homework_total": hw_total,
            "score": score,
            "stars": stars_for(score, taught, q is not None),
        })
    return chapters


def quest_summary_line(chapters):
    """One plain line for the report card, e.g.
    "5 of 12 chapters taught · 9 stars of 36 · 2 chapters at 3 stars"."""
    if not chapters:
        return "No chapters on the Quest Map yet"
    total = len(chapters)
    taught = sum(1 for c in chapters if c["taught"])
    stars = sum(c["stars"] for c in chapters)
    three = sum(1 for c in chapters if c["stars"] == 3)
    line = f"{taught} of {total} chapters taught · {stars} stars of {total * 3}"
    if three:
        line += f" · {three} chapter{'s' if three != 1 else ''} at 3 stars"
    return line
