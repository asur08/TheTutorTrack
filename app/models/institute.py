"""Institute, InstituteTeacher, and InstituteInvitation models."""

import datetime
from app.extensions import db


class Institute(db.Model):
    __tablename__ = "institutes"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    address = db.Column(db.String(255), nullable=True)
    logo_url = db.Column(db.String(500), nullable=True)
    subscription_plan = db.Column(db.String(50), default="starter", nullable=False)
    razorpay_subscription_id = db.Column(db.String(100), nullable=True)
    admin_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )

    # Relationships
    admin = db.relationship(
        "User",
        foreign_keys=[admin_user_id],
        backref="administered_institute",
        lazy=True,
    )
    teachers = db.relationship(
        "InstituteTeacher",
        back_populates="institute",
        cascade="all, delete-orphan",
    )
    invitations = db.relationship(
        "InstituteInvitation",
        back_populates="institute",
        cascade="all, delete-orphan",
    )


class InstituteTeacher(db.Model):
    __tablename__ = "institute_teachers"

    id = db.Column(db.Integer, primary_key=True)
    institute_id = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="CASCADE"), nullable=False
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role = db.Column(db.String(50), default="instructor", nullable=False)
    joined_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    # Relationships
    institute = db.relationship("Institute", back_populates="teachers")
    user = db.relationship("User", backref="institute_memberships")

    __table_args__ = (
        db.UniqueConstraint("institute_id", "user_id", name="uq_institute_user"),
    )


class InstituteInvitation(db.Model):
    __tablename__ = "institute_invitations"

    id = db.Column(db.Integer, primary_key=True)
    institute_id = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="CASCADE"), nullable=False
    )
    email = db.Column(db.String(255), nullable=False)
    token = db.Column(db.String(100), unique=True, nullable=False)
    role = db.Column(db.String(50), default="instructor", nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    created_by = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=False
    )
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )

    # Relationships
    institute = db.relationship("Institute", back_populates="invitations")
    creator = db.relationship("User", foreign_keys=[created_by])
