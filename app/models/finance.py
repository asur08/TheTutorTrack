"""FeeLedger model."""

import datetime

from app.extensions import db
from app.utils import ist_today


class FeeLedger(db.Model):
    __tablename__ = "fee_ledger"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    student_profile_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=True
    )
    class_id = db.Column(
        db.Integer, db.ForeignKey("course_classes.id", ondelete="CASCADE"), nullable=False
    )
    month_year = db.Column(db.String(20), nullable=False)
    amount_due = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), default="unpaid")
    paid_at = db.Column(db.DateTime, nullable=True)
    payment_method = db.Column(db.String(30), nullable=True)
    transaction_ref = db.Column(db.String(100), nullable=True)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )
    institute_id = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="SET NULL"), nullable=True
    )
    # Overdue reminders go out on days 3, 7 and 14 after due_date, then stop
    # (services/fee_reminder_schedule.py, audit point 6). Old rows without a
    # due date count from created_at.
    due_date = db.Column(db.Date, nullable=True, default=ist_today)
    reminder_count = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    last_reminded_at = db.Column(db.DateTime, nullable=True)

    __table_args__ = (
        db.Index("idx_fee_student", "student_id"),
        db.Index("idx_fee_status", "status"),
        db.Index("idx_fee_student_profile", "student_profile_id"),
    )

    student_user = db.relationship("User", backref="fee_records")
    student_profile = db.relationship(
        "StudentProfile",
        foreign_keys=[student_profile_id],
        backref=db.backref("fee_records", cascade="all, delete-orphan"),
        lazy=True,
    )
    course = db.relationship(
        "CourseClass",
        backref=db.backref("fee_records", cascade="all, delete-orphan"),
    )
    institute = db.relationship("Institute", backref="fee_records", lazy=True)

    @classmethod
    def belongs_to_profile(cls, profile):
        """SQL condition for "this fee is for this child".

        ``student_id`` holds a *users* id and ``student_profile_id`` a
        *student_profiles* id. Comparing one with the other shows a family
        somebody else's fees, so every lookup by child must go through here.
        Old rows have no profile id: match those on the child's own accounts,
        and only inside the child's own class.
        """
        user_ids = [i for i in (profile.student_user_id, profile.parent_id) if i]
        own = cls.student_profile_id == profile.id
        class_id = profile.batch.course_class_id if profile.batch else None
        if not user_ids or class_id is None:
            return own
        return db.or_(
            own,
            db.and_(
                cls.student_profile_id.is_(None),
                cls.class_id == class_id,
                cls.student_id.in_(user_ids),
            ),
        )

    @property
    def payer_name(self) -> str:
        """The child's name, whichever kind of row this is."""
        if self.student_profile:
            return self.student_profile.name
        if self.student_user:
            return self.student_user.display_name or self.student_user.username
        return "Student"

    @property
    def child(self):
        """The StudentProfile this fee is for, or None if it can't be told.

        Old rows only name an account. The account may be a parent with two
        children in the class, so match only when there is exactly one.
        """
        if self.student_profile_id:
            return self.student_profile
        if not self.student_id:
            return None
        from app.models.course import Batch
        from app.models.student import StudentProfile
        in_class = StudentProfile.query.join(Batch).filter(Batch.course_class_id == self.class_id)
        for column in (StudentProfile.student_user_id, StudentProfile.parent_id):
            matches = in_class.filter(column == self.student_id).limit(2).all()
            if matches:
                return matches[0] if len(matches) == 1 else None
        return None

    @property
    def child_name(self) -> str:
        return self.child.name if self.child else self.payer_name

    @property
    def upi_link(self):
        """A upi:// link that opens a payment app with everything filled in,
        or None when whoever collects this fee has no UPI ID."""
        from app.utils import generate_upi_link
        name, upi_id = self.payee
        if not upi_id or (self.amount_due or 0) <= 0:
            return None
        link = generate_upi_link(upi_id, name, self.amount_due, f"{self.child_name} {self.month_year} fee"[:50])
        # Payment apps show "+" as a plus sign, and some refuse "%40".
        return link.replace("+", "%20").replace("%40", "@")

    @property
    def class_label(self) -> str:
        return f"Class {self.course.grade_level} {self.course.subject}" if self.course else "Class"

    @property
    def payee(self):
        """(name, upi_id) of who collects this fee: the institute if the class
        belongs to one with a UPI ID, otherwise the class's own teacher."""
        return self.payee_for(self.course)

    @staticmethod
    def payee_for(course):
        """(name, upi_id) of who collects the fees of this class."""
        if course is None:
            return ("Teacher", None)
        if course.institute and course.institute.upi_id:
            return (course.institute.name, course.institute.upi_id)
        tutor = course.tutor
        if tutor is None:
            return ("Teacher", None)
        if not tutor.is_active_account:
            return (tutor.display_name or "Teacher", None)
        from app.services import DataScopingService
        if not DataScopingService.teaches(tutor, course):
            return (course.institute.name, None)  # the teacher has left the institute
        return (tutor.display_name or tutor.username, tutor.upi_id)

    @property
    def is_late(self) -> bool:
        return self.status == "unpaid" and self.due_date is not None and self.due_date < ist_today()

    @property
    def is_paid(self) -> bool:
        return self.status == "confirmed"

    @property
    def is_pending_verification(self) -> bool:
        return self.status == "claimed_paid"

    @property
    def is_unpaid(self) -> bool:
        return self.status == "unpaid"

    @property
    def status_label(self) -> str:
        return {
            "unpaid": "Unpaid",
            "claimed_paid": "Waiting for teacher",
            "confirmed": "Paid",
        }.get(self.status or "unpaid", "Unknown")

    @property
    def status_color(self) -> str:
        return {
            "unpaid": "bg-amber-100 text-amber-800",
            "claimed_paid": "bg-blue-100 text-blue-800",
            "confirmed": "bg-emerald-100 text-emerald-800",
        }.get(self.status or "unpaid", "bg-zinc-100 text-zinc-800")
