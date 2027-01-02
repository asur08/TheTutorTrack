"""Student, StudentProfile, StudentRoster, StudentPost, Badge, StudentBadge."""

import datetime
import secrets
import re
import uuid

from werkzeug.security import check_password_hash

from app.extensions import db


class Student(db.Model):
    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    roll_number = db.Column(db.String(50))
    parent_phone = db.Column(db.String(20), nullable=True)
    parent_phone_last10 = db.Column(db.String(10), nullable=True, index=True)  # F7
    fee_status = db.Column(db.Boolean, default=False)
    course_id = db.Column(
        db.Integer, db.ForeignKey("course_classes.id"), nullable=False
    )

    test_records = db.relationship(
        "TestRecord", backref="student", lazy=True, cascade="all, delete-orphan"
    )

    @property
    def average_percentage(self):
        if not self.test_records:
            return 0.0
        total_perc = sum(
            (r.marks_obtained / r.total_marks) * 100
            for r in self.test_records
            if r.total_marks > 0
        )
        return total_perc / len(self.test_records) if len(self.test_records) > 0 else 0.0

    @property
    def family_access_code(self):
        from app.models.course import Batch
        sp = StudentProfile.query.filter_by(name=self.name).join(Batch).filter(Batch.course_class_id == self.course_id).first()
        return sp.family_access_code if sp else None

    @family_access_code.setter
    def family_access_code(self, value):
        from app.models.course import Batch
        sp = StudentProfile.query.filter_by(name=self.name).join(Batch).filter(Batch.course_class_id == self.course_id).first()
        if sp:
            sp.family_access_code = value

    @property
    def access_token(self):
        from app.models.course import Batch
        sp = StudentProfile.query.filter_by(name=self.name).join(Batch).filter(Batch.course_class_id == self.course_id).first()
        return sp.access_token if sp else None

    @access_token.setter
    def access_token(self, value):
        from app.models.course import Batch
        sp = StudentProfile.query.filter_by(name=self.name).join(Batch).filter(Batch.course_class_id == self.course_id).first()
        if sp:
            sp.access_token = value


class SimpleRecord:
    def __init__(self, id, topic_name, marks_obtained, total_marks, test_date):
        self.id = id
        self.topic_name = topic_name
        self.marks_obtained = marks_obtained
        self.total_marks = total_marks
        self.test_date = test_date


class StudentProfile(db.Model):
    __tablename__ = "student_profiles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    age = db.Column(db.Integer, nullable=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("batches.id"), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    student_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    parent_phone = db.Column(db.String(20), nullable=True)
    parent_phone_last10 = db.Column(db.String(10), nullable=True, index=True)  # F7
    access_token = db.Column(
        db.String(100),
        unique=True,
        nullable=True,
        default=lambda: str(uuid.uuid4()),
        server_default=db.text("uuid_generate_v4()")
    )
    family_access_code = db.Column(db.String(20), unique=True, nullable=False)
    student_pin = db.Column(db.String(200), nullable=True)
    account_status = db.Column(db.String(20), default="pending")
    has_deep_insight = db.Column(db.Boolean, default=False)
    date_of_birth = db.Column(db.Date, nullable=True)
    avatar_emoji = db.Column(db.String(20), nullable=True)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )
    institute_id = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="SET NULL"), nullable=True
    )

    parent = db.relationship("User", foreign_keys=[parent_id], backref="student_profiles", lazy=True)
    student_user = db.relationship("User", foreign_keys=[student_user_id], backref="enrolled_student_profiles", lazy=True)
    institute = db.relationship("Institute", backref="student_profiles", lazy=True)

    __table_args__ = (
        db.Index("idx_student_batch", "batch_id"),
        db.Index("idx_student_parent", "parent_id"),
        db.Index("idx_student_user", "student_user_id"),
    )

    def renew_family_access(self) -> None:
        """New family link and code; the old ones stop working. The caller commits."""
        from app.helpers import _generate_family_code
        self.access_token = secrets.token_urlsafe(24)
        self.family_access_code = _generate_family_code()

    def check_pin(self, pin):
        if not self.student_pin:
            return False
        return check_password_hash(self.student_pin, pin)

    # ── Parent by phone ─────────────────────────────────────────────────
    @classmethod
    def query_for_verified_phone(cls, user):
        """Children whose saved parent phone is this user's own number.

        Only for a number the user has *proved* is theirs (phone_verified), and
        only when the whole number is the same. Typing somebody else's number
        into your profile must never open their child's records.
        """
        digits = re.sub(r"\D", "", user.phone_number or "")
        if not user.phone_verified or len(digits) < 10:
            return cls.query.filter(db.false())
        # F7: the stored last 10 digits are indexed, so this is one quick
        # lookup. The country code has to be the same too.
        from app.helpers import same_phone
        ids = [c.id for c in cls.query.filter(cls.parent_phone_last10 == digits[-10:])
               if same_phone(c.parent_phone, user.phone_number)]
        return cls.query.filter(cls.id.in_(ids))

    # ── Scores ──────────────────────────────────────────────────────────
    # Pages that show many students call ``StudentProfile.preload_scores``
    # first: one query loads every student's scores and exams, instead of
    # one query per score per student (audit point 2).
    _SCORE_CACHE_ATTR = "_tt_scores_with_exams"

    def _scores_with_exams(self):
        cached = self.__dict__.get(self._SCORE_CACHE_ATTR)
        if cached is not None:
            return cached
        from app.models.assessment import Exam, Score
        return (
            db.session.query(Score, Exam)
            .join(Exam, Score.exam_id == Exam.id)
            .filter(Score.student_id == self.id)
            .order_by(Score.id)
            .all()
        )

    @classmethod
    def preload_scores(cls, students):
        """Load scores + exams for all ``students`` in one query.

        Only affects the given objects for the current request, so it never
        serves stale data across requests.
        """
        from app.models.assessment import Exam, Score
        profiles = [s for s in students if isinstance(s, cls) and s.id is not None]
        if not profiles:
            return
        by_student = {p.id: [] for p in profiles}
        rows = (
            db.session.query(Score, Exam)
            .join(Exam, Score.exam_id == Exam.id)
            .filter(Score.student_id.in_(list(by_student)))
            .order_by(Score.id)
            .all()
        )
        for score, exam in rows:
            by_student[score.student_id].append((score, exam))
        for p in profiles:
            p.__dict__[cls._SCORE_CACHE_ATTR] = by_student[p.id]

    @property
    def average_percentage(self):
        total_perc = 0.0
        valid_count = 0
        for score, exam in self._scores_with_exams():
            if exam.total_marks and exam.total_marks > 0:
                total_perc += (score.marks_obtained / exam.total_marks) * 100
                valid_count += 1
        return total_perc / valid_count if valid_count > 0 else 0.0

    @property
    def test_records(self):
        return [
            SimpleRecord(
                id=score.id,
                topic_name=exam.name,
                marks_obtained=score.marks_obtained,
                total_marks=exam.total_marks,
                test_date=exam.date,
            )
            for score, exam in self._scores_with_exams()
        ]


class StudentRoster(db.Model):
    __tablename__ = "student_roster"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    teacher_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status = db.Column(db.String(50), default="Unassigned")

    student = db.relationship(
        "User", foreign_keys=[student_id], backref="roster_as_student", lazy=True
    )
    teacher = db.relationship(
        "User", foreign_keys=[teacher_id], backref="roster_as_teacher", lazy=True
    )


class StudentPost(db.Model):
    __tablename__ = "student_posts"

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(
        db.Integer, db.ForeignKey("batches.id", ondelete="CASCADE"), nullable=False
    )
    student_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    content = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(50), default="Pending")
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )

    batch = db.relationship("Batch", backref="posts", lazy=True)
    student = db.relationship("User", backref="posts", lazy=True)


class Badge(db.Model):
    __tablename__ = "badges"

    id = db.Column(db.Integer, primary_key=True)
    # Stable name the code awards by (e.g. "exam_ace"); see utils/badge_logic.
    code = db.Column(db.String(50), unique=True, nullable=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255), nullable=False)
    icon_name = db.Column(db.String(50), nullable=False)
    criteria_type = db.Column(db.String(50), nullable=False)


class StudentBadge(db.Model):
    __tablename__ = "student_badges"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    badge_id = db.Column(
        db.Integer, db.ForeignKey("badges.id", ondelete="CASCADE"), nullable=False
    )
    awarded_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )

    student_profile = db.relationship(
        "StudentProfile", backref="earned_badges", lazy=True
    )
    badge = db.relationship("Badge", backref="awarded_to", lazy=True)


class WhatsAppParentChatState(db.Model):
    """Where a parent is in the WhatsApp concierge chat. Kept in the database
    so every gunicorn worker sees the same state (audit point 12)."""
    __tablename__ = "whatsapp_parent_chat_states"

    wa_id = db.Column(db.String(32), primary_key=True)
    state = db.Column(db.String(40), nullable=False, default="IDLE")
    active_student_id = db.Column(db.Integer, nullable=True)
    # Unix seconds, to keep the 15-minute expiry check simple and timezone-free.
    updated_at = db.Column(db.Float, nullable=False)


class WhatsAppOnboardingState(db.Model):
    __tablename__ = "whatsapp_onboarding_states"

    id = db.Column(db.Integer, primary_key=True)
    phone_number = db.Column(db.String(20), unique=True, nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    batch_id = db.Column(db.Integer, db.ForeignKey("batches.id"), nullable=False)
    step = db.Column(db.String(50), default="AWAITING_STUDENT_NAME")
    student_name = db.Column(db.String(150), nullable=True)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.datetime.now(datetime.UTC),
        onupdate=lambda: datetime.datetime.now(datetime.UTC),
    )

    teacher = db.relationship("User", foreign_keys=[teacher_id], lazy=True)
    batch = db.relationship("Batch", lazy=True)

