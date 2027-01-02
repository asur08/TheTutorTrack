"""CourseClass, Enrollment, Batch, ClassSchedule, DashboardBatch models."""


from app.extensions import db


class CourseClass(db.Model):
    __tablename__ = "course_classes"

    id = db.Column(db.Integer, primary_key=True)
    grade_level = db.Column(db.Integer, nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    class_code = db.Column(db.String(6), unique=True, nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    monthly_fee = db.Column(db.Integer, default=0)
    institute_id = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="SET NULL", use_alter=True), nullable=True
    )

    institute = db.relationship("Institute", backref="course_classes", lazy=True)
    students = db.relationship(
        "Student", backref="course", lazy=True, cascade="all, delete-orphan"
    )
    topics = db.relationship(
        "Topic", backref="course", lazy=True, cascade="all, delete-orphan",
        order_by="(Topic.order_index, Topic.id)",
    )
    batches = db.relationship(
        "Batch", backref="course_class", lazy=True, cascade="all, delete-orphan"
    )


class Enrollment(db.Model):
    __tablename__ = "enrollments"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    class_id = db.Column(
        db.Integer, db.ForeignKey("course_classes.id", ondelete="CASCADE"), nullable=False
    )
    status = db.Column(db.String(20), default="pending")

    student_user = db.relationship("User", backref="enrollments", lazy=True)
    course = db.relationship(
        "CourseClass",
        backref=db.backref("course_enrollments", cascade="all, delete-orphan"),
        lazy=True,
    )


class Batch(db.Model):
    __tablename__ = "batches"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    course_class_id = db.Column(
        db.Integer,
        db.ForeignKey("course_classes.id", ondelete="CASCADE"),
        nullable=False,
    )
    is_dormant = db.Column(db.Boolean, default=False, nullable=False)
    dormant_until = db.Column(db.Date, nullable=True)
    dormant_allowance_used = db.Column(db.Integer, default=0, nullable=False)
    institute_id = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="SET NULL", use_alter=True), nullable=True
    )

    institute = db.relationship("Institute", backref="batches", lazy=True)
    students = db.relationship(
        "StudentProfile", backref="batch", lazy=True, cascade="all, delete-orphan"
    )
    exams = db.relationship(
        "Exam", backref="batch", lazy=True, cascade="all, delete-orphan"
    )
    homeworks = db.relationship(
        "Homework", backref="batch", lazy=True, cascade="all, delete-orphan"
    )


class ClassSchedule(db.Model):
    __tablename__ = "class_schedule"

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(
        db.Integer, db.ForeignKey("batches.id", ondelete="CASCADE"), nullable=False
    )
    teacher_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title = db.Column(db.String(255), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    is_recurring = db.Column(db.Boolean, default=False)
    recurrence_pattern = db.Column(db.JSON, nullable=True)

    # Relationship missing from original model — caused AttributeError on teacher dashboard
    batch = db.relationship(
        "Batch",
        backref=db.backref("scheduled_classes", lazy="dynamic"),
        lazy=True,
    )


class DashboardBatch(db.Model):
    __tablename__ = "dashboard_batches"

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    batch_name = db.Column(db.String(255), nullable=False)
    subject = db.Column(db.String(255), nullable=False)

    topics = db.relationship(
        "SyllabusTopic",
        foreign_keys="SyllabusTopic.batch_id",
        primaryjoin="DashboardBatch.id == SyllabusTopic.batch_id",
        lazy=True,
        cascade="all, delete-orphan",
    )
    test_scores = db.relationship(
        "TestScore", backref="batch", lazy=True, cascade="all, delete-orphan"
    )
