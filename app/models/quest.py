"""Quest Pass: paid yearly unlock, hero avatar, earned gear, practice quests.

Entitlement        who has the Quest Pass and until when (one row per purchase)
PassRequest        a student's "Ask my parent" request
AvatarProfile      the hero's look and what is worn in each slot
StudentItem        gear a student has earned (kept forever once earned)
PracticeAttempt    a finished practice quest, boss battle or revision quest
XpLedger           every points award as its own line, given once per source
TeacherPick        a teacher's "Teacher's pick" shout-out for a student
"""
import datetime

from app.extensions import db


def _now():
    return datetime.datetime.now(datetime.UTC).replace(tzinfo=None)


class Entitlement(db.Model):
    __tablename__ = "entitlements"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False
    )
    product = db.Column(db.String(40), nullable=False, default="quest_pass")
    starts_at = db.Column(db.DateTime, nullable=False, default=_now)
    ends_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="active")  # active | refunded | cancelled
    order_id = db.Column(db.String(64), unique=True, nullable=True)
    payment_id = db.Column(db.String(64), nullable=True)
    amount_inr = db.Column(db.Integer, nullable=True)
    paid_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reminded_14 = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    reminded_3 = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    created_at = db.Column(db.DateTime, nullable=False, default=_now)
    refunded_at = db.Column(db.DateTime, nullable=True)

    student_profile = db.relationship("StudentProfile", backref="entitlements", lazy=True)

    __table_args__ = (db.Index("idx_entitlement_student_product", "student_profile_id", "product"),)


class PassRequest(db.Model):
    __tablename__ = "pass_requests"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False
    )
    requested_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status = db.Column(db.String(20), nullable=False, default="pending")  # pending | bought | dismissed
    created_at = db.Column(db.DateTime, nullable=False, default=_now)
    resolved_at = db.Column(db.DateTime, nullable=True)

    student_profile = db.relationship("StudentProfile", backref="pass_requests", lazy=True)


class AvatarProfile(db.Model):
    __tablename__ = "avatar_profiles"

    student_profile_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    skin = db.Column(db.Integer, nullable=False, default=0)
    hair = db.Column(db.Integer, nullable=False, default=0)
    equipped = db.Column(db.JSON, nullable=True)  # {slot: item_id}
    updated_at = db.Column(db.DateTime, nullable=False, default=_now, onupdate=_now)


class StudentItem(db.Model):
    __tablename__ = "student_items"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False
    )
    item_id = db.Column(db.String(40), nullable=False)
    earned_at = db.Column(db.DateTime, nullable=False, default=_now)

    __table_args__ = (db.UniqueConstraint("student_profile_id", "item_id", name="uq_student_item"),)


class PracticeAttempt(db.Model):
    __tablename__ = "practice_attempts"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False
    )
    kind = db.Column(db.String(20), nullable=False, default="practice")  # practice | boss | revision
    topic_id = db.Column(db.Integer, db.ForeignKey("topics.id", ondelete="CASCADE"), nullable=True)
    unit_name = db.Column(db.String(120), nullable=True)
    course_id = db.Column(db.Integer, db.ForeignKey("course_classes.id", ondelete="CASCADE"), nullable=True)
    score = db.Column(db.Integer, nullable=False, default=0)
    total = db.Column(db.Integer, nullable=False, default=0)
    passed = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=_now)

    __table_args__ = (db.Index("idx_practice_student_topic", "student_profile_id", "topic_id"),)

    @property
    def pct(self):
        return round(self.score / self.total * 100, 1) if self.total else 0


class XpLedger(db.Model):
    __tablename__ = "xp_ledger"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False
    )
    amount = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(80), nullable=False)
    ref_type = db.Column(db.String(30), nullable=False)
    ref_id = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=_now)

    __table_args__ = (db.UniqueConstraint("student_profile_id", "ref_type", "ref_id", name="uq_xp_source"),)


class TeacherPick(db.Model):
    __tablename__ = "teacher_picks"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False
    )
    course_id = db.Column(db.Integer, db.ForeignKey("course_classes.id", ondelete="CASCADE"), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    note = db.Column(db.String(140), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_now)
