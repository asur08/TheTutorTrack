"""SupportTicket, MigrationLog, StudyResource, study_resource_assignments."""

import datetime

from app.extensions import db


class SupportTicket(db.Model):
    __tablename__ = "support_tickets"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default="open")
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )


class MigrationLog(db.Model):
    __tablename__ = "migration_log"

    id = db.Column(db.Integer, primary_key=True)
    migration_key = db.Column(db.String(100), unique=True, nullable=False)
    ran_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)


study_resource_assignments = db.Table(
    "study_resource_assignments",
    db.Column(
        "study_resource_id",
        db.Integer,
        db.ForeignKey("study_resources.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    db.Column(
        "course_class_id",
        db.Integer,
        db.ForeignKey("course_classes.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class StudyResource(db.Model):
    """Foundation for NotebookLM-style Study Studio (RAG)."""

    __tablename__ = "study_resources"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(
        db.Integer,
        db.ForeignKey("course_classes.id", ondelete="CASCADE"),
        nullable=True,
    )
    title = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(512))
    content_text = db.Column(db.Text)
    vector_id = db.Column(db.String(100))
    file_hash = db.Column(db.String(255))
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )

    course = db.relationship(
        "CourseClass",
        backref=db.backref("study_resources", cascade="all, delete-orphan"),
        lazy=True,
    )
    assigned_courses = db.relationship(
        "CourseClass",
        secondary=study_resource_assignments,
        backref="shared_study_resources",
        lazy=True,
    )


class ParentInteraction(db.Model):
    __tablename__ = "parent_interactions"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category = db.Column(db.String(50), nullable=False)  # 'progress_note', 'fee'
    message = db.Column(db.Text, nullable=False)
    reply = db.Column(db.Text, nullable=True)
    is_resolved = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))
    resolved_at = db.Column(db.DateTime, nullable=True)

    student = db.relationship("StudentProfile", backref=db.backref("interactions", cascade="all, delete-orphan"))
    parent = db.relationship("User", foreign_keys=[parent_id])
    teacher = db.relationship("User", foreign_keys=[teacher_id])



class BackgroundJob(db.Model):
    """One piece of work done after the page has answered (plan B4).

    Messages used to wait only in memory, so a deploy or restart dropped them
    without a trace. Each job is now saved first, marked done when it works,
    retried a few times when it fails, and counted when it finally fails.
    ``func`` is "module:function" and ``args`` holds plain JSON values only.
    """
    __tablename__ = "background_jobs"

    id = db.Column(db.Integer, primary_key=True)
    func = db.Column(db.String(200), nullable=False)
    args = db.Column(db.JSON, nullable=False, default=dict)
    # pending -> running -> done | retry -> ... -> failed
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    last_error = db.Column(db.String(500))
    run_after = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.datetime.utcnow)
