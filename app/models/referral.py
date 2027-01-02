"""TeacherReferral model for 2-sided teacher referral program."""
import datetime

from app.extensions import db


class TeacherReferral(db.Model):
    __tablename__ = "teacher_referrals"

    id = db.Column(db.Integer, primary_key=True)
    referrer_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    referee_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    referral_code = db.Column(db.String(50), nullable=False)
    status = db.Column(
        db.String(30), default="registered", nullable=False
    )  # registered, qualified, qualified_cap_reached, expired
    discount_cycles_used = db.Column(db.Integer, default=0, nullable=False)
    last_order_id = db.Column(db.String(100), nullable=True)
    reward_granted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC), nullable=False
    )

    referrer = db.relationship(
        "User",
        foreign_keys=[referrer_id],
        backref=db.backref("referrals_given", cascade="all, delete-orphan"),
        lazy=True,
    )
    referee = db.relationship(
        "User",
        foreign_keys=[referee_id],
        backref=db.backref("referral_received", cascade="all, delete-orphan", uselist=False),
        lazy=True,
    )

    __table_args__ = (
        db.Index("idx_teacher_referrals_referrer", "referrer_id"),
        db.Index("idx_teacher_referrals_referee", "referee_id", unique=True),
        db.UniqueConstraint("referrer_id", "referee_id", name="uq_referrer_referee"),
    )
