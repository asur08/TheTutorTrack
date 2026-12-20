"""FeeLedger model."""

import datetime

from app.extensions import db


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
    due_date = db.Column(db.Date, nullable=True, default=lambda: datetime.date.today())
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
            "claimed_paid": "Awaiting verification",
            "confirmed": "Paid",
        }.get(self.status or "unpaid", "Unknown")

    @property
    def status_color(self) -> str:
        return {
            "unpaid": "bg-amber-100 text-amber-800",
            "claimed_paid": "bg-blue-100 text-blue-800",
            "confirmed": "bg-emerald-100 text-emerald-800",
        }.get(self.status or "unpaid", "bg-zinc-100 text-zinc-800")
