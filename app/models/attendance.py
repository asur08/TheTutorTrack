"""ClassSession and Attendance models."""

from app.extensions import db


class ClassSession(db.Model):
    __tablename__ = "class_sessions"

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey("batches.id"), nullable=False)
    topic_id = db.Column(db.Integer, db.ForeignKey("topics.id"), nullable=True)
    date = db.Column(db.Date, nullable=False)
    label = db.Column(db.String(200), nullable=True)
    portion_notes = db.Column(db.Text, nullable=True)
    is_final_lesson = db.Column(db.Boolean, default=False)

    batch = db.relationship("Batch", backref=db.backref("sessions", cascade="all, delete-orphan"), lazy=True)
    attendance = db.relationship(
        "Attendance", backref="session", lazy=True, cascade="all, delete-orphan"
    )
    topic = db.relationship("Topic", backref="class_sessions", lazy=True)


class Attendance(db.Model):
    __tablename__ = "attendance"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(
        db.Integer, db.ForeignKey("class_sessions.id"), nullable=False
    )
    student_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id"), nullable=False
    )
    is_present = db.Column(db.Boolean, default=True, nullable=False)
    institute_id = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="SET NULL"), nullable=True
    )

    institute = db.relationship("Institute", backref="attendance_records", lazy=True)

    __table_args__ = (
        db.UniqueConstraint(
            "session_id", "student_id", name="uq_session_student"
        ),
    )
