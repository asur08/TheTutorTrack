"""TestRecord, TestScore, Exam, ExamSection, Score, Quiz, QuizAttempt,
Homework, HomeworkStatus models.
"""

import datetime

from app.extensions import db


class TestRecord(db.Model):
    __tablename__ = "test_records"
    __test__ = False

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("students.id"), nullable=False
    )
    topic_name = db.Column(db.String(200), nullable=True)
    marks_obtained = db.Column(db.Integer, nullable=False)
    total_marks = db.Column(db.Integer, default=100)
    test_date = db.Column(db.Date, nullable=False)


class TestScore(db.Model):
    __tablename__ = "test_scores"
    __test__ = False

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(
        db.Integer,
        db.ForeignKey("dashboard_batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    student_name = db.Column(db.String(255), nullable=False)
    score = db.Column(db.Float, nullable=False)
    test_date = db.Column(db.Date, nullable=False)


class Exam(db.Model):
    __tablename__ = "exams"

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("batches.id"), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    date = db.Column(db.Date, nullable=False)
    total_marks = db.Column(db.Integer, nullable=False)
    institute_id = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="SET NULL"), nullable=True
    )

    institute = db.relationship("Institute", backref="exams", lazy=True)
    scores = db.relationship(
        "Score", backref="exam", lazy=True, cascade="all, delete-orphan"
    )
    sections = db.relationship(
        "ExamSection", backref="exam", lazy=True, cascade="all, delete-orphan"
    )


class ExamSection(db.Model):
    __tablename__ = "exam_sections"

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id"), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    total_marks = db.Column(db.Integer, nullable=False)


class Score(db.Model):
    __tablename__ = "scores"

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id"), nullable=False)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id"), nullable=False
    )
    exam_section_id = db.Column(
        db.Integer, db.ForeignKey("exam_sections.id"), nullable=True
    )
    marks_obtained = db.Column(db.Float, nullable=False)
    drafted_message = db.Column(db.Text, nullable=True)
    institute_id = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="SET NULL"), nullable=True
    )

    institute = db.relationship("Institute", backref="scores", lazy=True)

    __table_args__ = (
        db.UniqueConstraint("exam_id", "student_id", name="uq_exam_student"),
    )


class Quiz(db.Model):
    __tablename__ = "quizzes"

    id = db.Column(db.Integer, primary_key=True)
    topic_id = db.Column(db.Integer, db.ForeignKey("topics.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.JSON, nullable=False)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )

    topic = db.relationship("Topic", backref="quizzes", lazy=True)


class QuizAttempt(db.Model):
    __tablename__ = "quiz_attempts"

    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quizzes.id"), nullable=False)
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id"), nullable=False
    )
    score = db.Column(db.Integer, nullable=False)
    total_marks = db.Column(db.Integer, nullable=False)
    completed_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    quiz = db.relationship("Quiz", backref="attempts", lazy=True)
    student = db.relationship("StudentProfile", backref="quiz_attempts", lazy=True)


class Homework(db.Model):
    __tablename__ = "homeworks"

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("batches.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    due_date = db.Column(db.Date, nullable=False)
    resource_url = db.Column(db.String(500), nullable=True)
    topic_name = db.Column(db.String(200), nullable=True)
    file_hash = db.Column(db.String(255), nullable=True)
    original_due_date = db.Column(db.Date, nullable=True)
    is_extended = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )
    institute_id = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="SET NULL"), nullable=True
    )

    institute = db.relationship("Institute", backref="homeworks", lazy=True)

    statuses = db.relationship(
        "HomeworkStatus",
        backref="homework",
        lazy=True,
        cascade="all, delete-orphan",
    )


class HomeworkStatus(db.Model):
    __tablename__ = "homework_statuses"

    id = db.Column(db.Integer, primary_key=True)
    homework_id = db.Column(
        db.Integer, db.ForeignKey("homeworks.id"), nullable=False
    )
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id"), nullable=False
    )
    is_completed = db.Column(db.Boolean, default=False, nullable=False)

    __table_args__ = (
        db.UniqueConstraint(
            "homework_id", "student_id", name="uq_homework_student"
        ),
    )


class AIGeneratedSet(db.Model):
    __tablename__ = "ai_generated_sets"

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    batch_id = db.Column(db.Integer, db.ForeignKey("batches.id"), nullable=True)
    topic_name = db.Column(db.String(255), nullable=False)
    cognitive_level = db.Column(db.String(50), default="applying")
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )

    questions = db.relationship("GeneratedQuestion", backref="generated_set", cascade="all, delete-orphan")


class GeneratedQuestion(db.Model):
    __tablename__ = "generated_questions"

    id = db.Column(db.Integer, primary_key=True)
    set_id = db.Column(db.Integer, db.ForeignKey("ai_generated_sets.id", ondelete="CASCADE"), nullable=False)
    question_type = db.Column(db.String(50), nullable=False)
    prompt = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=True)
    correct_answer = db.Column(db.Text, nullable=False)
    step_by_step_solution = db.Column(db.Text, nullable=True)
    sub_questions = db.Column(db.JSON, nullable=True)
    marks_weight = db.Column(db.Integer, default=5)
