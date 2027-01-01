"""MasterSyllabus, Topic, SyllabusTopic, CurriculumMaster models."""

from app.extensions import db


class MasterSyllabus(db.Model):
    __tablename__ = "master_syllabus"

    id = db.Column(db.Integer, primary_key=True)
    grade_level = db.Column(db.Integer, nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    topic_name = db.Column(db.String(200), nullable=False)


class Topic(db.Model):
    __tablename__ = "topics"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    is_completed = db.Column(db.Boolean, default=False)
    is_custom = db.Column(db.Boolean, default=False)
    course_id = db.Column(
        db.Integer, db.ForeignKey("course_classes.id", ondelete="CASCADE"), nullable=False
    )
    # Where the chapter sits on the Quest Map path, and the unit (region) it
    # belongs to. The teacher sets both; ties fall back to the order added.
    order_index = db.Column(db.Integer, default=0, server_default="0", nullable=False)
    unit_name = db.Column(db.String(120), nullable=True)


class SyllabusTopic(db.Model):
    __tablename__ = "syllabus_topics"

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(
        db.Integer,
        db.ForeignKey("dashboard_batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    topic_name = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(50), default="pending", nullable=False)
    planned_hours = db.Column(db.Float, default=0, nullable=False)
    taught_hours = db.Column(db.Float, default=0, nullable=False)
    order_index = db.Column(
        db.Integer, default=0, server_default="0", nullable=False
    )


class CurriculumMaster(db.Model):
    __tablename__ = "curriculum_master"

    id = db.Column(db.Integer, primary_key=True)
    subject = db.Column(db.String(100), nullable=False)
    class_level = db.Column(db.Integer, nullable=False)
    chapter_name = db.Column(db.String(255), nullable=False)
