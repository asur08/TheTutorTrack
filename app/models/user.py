"""User, TeacherCode, and Plan models."""

import datetime
import json
import secrets

from flask_login import UserMixin

from app.extensions import db


class User(UserMixin, db.Model):
    __tablename__ = "users"

    PUBLIC_SIGNUP_FIELDS = frozenset({
        "username",
        "display_name",
        "upi_id",
        "referred_by",
        "parent_guardian_email",
        "age",
    })
    PROFILE_UPDATE_FIELDS = frozenset({
        "username",
        "display_name",
        "institute_name",
        "upi_id",
        "phone_number",
    })
    PROTECTED_FIELDS = frozenset({
        "id",
        "role",
        "is_superadmin",
        "is_approved",
        "is_verified",
        "is_suspended",
        "account_status",
        "ai_credits",
        "plan_type",
        "paid_until",
        "is_trial",
        "trial_started_at",
        "trial_ends_at",
        "primary_institute_id",
        "institute_admin_of",
        "password_hash",
        "session_token",
        "google_sub",
        "reports_running_since",
        "otp_code",
        "otp_expiry",
        "phone_otp_hash",
        "phone_otp_expiry",
        "app_metadata_json",
    })

    def safe_update(self, data, *, allowed_fields=None, strict: bool = True):
        """Update only explicitly allowlisted attributes on this User instance."""
        from app.security import safe_assign

        fields = self.PROFILE_UPDATE_FIELDS if allowed_fields is None else allowed_fields
        safe_fields = set(fields) - set(self.PROTECTED_FIELDS)
        return safe_assign(self, data, safe_fields, strict=strict)

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    uuid = db.Column(db.String(36), unique=True, nullable=True)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), default="student")
    is_verified = db.Column(db.Boolean, default=False)
    otp_code = db.Column(db.String(6), nullable=True)
    otp_expiry = db.Column(db.DateTime, nullable=True)
    is_superadmin = db.Column(db.Boolean, default=False)
    trial_ends_at = db.Column(db.DateTime, nullable=True)
    referral_code = db.Column(db.String(50), unique=True, nullable=True)
    referred_by = db.Column(db.String(50), nullable=True)
    referral_credits_months = db.Column(db.Integer, default=0, nullable=False)
    referral_discount_cycles_remaining = db.Column(db.Integer, default=0, nullable=False)
    paid_until = db.Column(db.DateTime, nullable=True)
    is_approved = db.Column(db.Boolean, default=True)
    is_suspended = db.Column(db.Boolean, default=False)
    account_status = db.Column(db.String(20), default="active")
    upi_id = db.Column(db.String(100), nullable=True)
    institute_name = db.Column(db.String(150), nullable=True)
    teacher_id = db.Column(db.String(20), unique=True, nullable=True)
    ai_credits = db.Column(db.Integer, default=10)
    is_trial = db.Column(db.Boolean, default=True)
    plan_type = db.Column(db.String(20), default="starter", nullable=False)
    credits_reset_at = db.Column(db.DateTime, nullable=True)
    whatsapp_usage_count = db.Column(db.Integer, default=0, nullable=False)
    whatsapp_extra_credits = db.Column(db.Integer, default=0, nullable=False)
    whatsapp_reset_at = db.Column(db.DateTime, nullable=True)
    has_completed_onboarding = db.Column(db.Boolean, default=False)
    display_name = db.Column(db.String(150), nullable=True)
    avatar_url = db.Column(db.String(500), nullable=True)
    has_completed_profile_onboarding = db.Column(db.Boolean, default=False, nullable=False)
    app_metadata_json = db.Column(db.String, nullable=True)
    trial_started_at = db.Column(db.DateTime, nullable=True)

    # Phone Verification Columns
    phone_number = db.Column(db.String(20), unique=True, nullable=True)
    # F7: last 10 digits of phone_number, kept in step by app/models/_phone.py
    phone_last10 = db.Column(db.String(10), nullable=True, index=True)
    phone_verified = db.Column(db.Boolean, default=False)
    temp_phone = db.Column(db.String(20), nullable=True)
    # Kept apart from otp_code, which is only for codes sent by email.
    phone_otp_hash = db.Column(db.String(64), nullable=True)
    phone_otp_expiry = db.Column(db.DateTime, nullable=True)
    otp_attempts = db.Column(db.Integer, default=0)
    otp_cooldown_ends_at = db.Column(db.DateTime, nullable=True)
    session_token = db.Column(db.String(64), nullable=True)
    # Google's permanent id for the linked Google account ("sub").
    google_sub = db.Column(db.String(64), unique=True, nullable=True)
    # Set while monthly reports are being sent, so two runs never overlap.
    reports_running_since = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )

    # Student Self-Registration Fields
    student_code = db.Column(db.String(12), unique=True, nullable=True)
    linked_teacher_id = db.Column(
        db.Integer, db.ForeignKey("users.id"), nullable=True
    )
    linked_batch_id = db.Column(
        db.Integer, db.ForeignKey("batches.id"), nullable=True
    )
    linked_at = db.Column(db.DateTime, nullable=True)
    parent_guardian_email = db.Column(db.String(255), nullable=True)
    age = db.Column(db.Integer, nullable=True)
    consent_granted = db.Column(db.Boolean, default=False)
    consent_timestamp = db.Column(db.DateTime, nullable=True)

    # Multi-Tenancy Columns
    primary_institute_id = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="SET NULL", use_alter=True), nullable=True
    )
    institute_admin_of = db.Column(
        db.Integer, db.ForeignKey("institutes.id", ondelete="SET NULL", use_alter=True), nullable=True
    )

    # Relationships
    primary_institute = db.relationship(
        "Institute",
        foreign_keys=[primary_institute_id],
        backref="primary_members",
        lazy=True,
    )
    admin_institute = db.relationship(
        "Institute",
        foreign_keys=[institute_admin_of],
        backref="admin_users",
        lazy=True,
    )
    courses = db.relationship(
        "CourseClass", backref="tutor", lazy=True, cascade="all, delete-orphan"
    )
    tickets = db.relationship(
        "SupportTicket", backref="user", lazy=True, cascade="all, delete-orphan"
    )

    __table_args__ = (
        db.Index("idx_user_role", "role"),
        db.Index("idx_user_username", "username"),
    )

    # -- Properties ----------------------------------------------------------

    @property
    def email(self) -> str:
        return self.username

    @email.setter
    def email(self, value: str):
        self.username = value

    @property
    def is_teacher_account(self) -> bool:
        """True if user registered as a teacher/admin or owns course classes."""
        return self.role in ("teacher", "admin") or bool(getattr(self, "courses", None))

    @property
    def is_parent_account(self) -> bool:
        """True if a child is linked to this account, or this account has
        proved it owns the phone number a teacher saved for a child."""
        if self.role == "parent":
            return True
        from app.models.student import StudentProfile
        if getattr(self, "student_profiles", None):
            return True
        if self.id and StudentProfile.query.filter_by(parent_id=self.id).first() is not None:
            return True
        return StudentProfile.query_for_verified_phone(self).first() is not None

    @property
    def has_dual_persona(self) -> bool:
        """True if user is both an active tutor and an enrolled student's parent."""
        return self.is_teacher_account and self.is_parent_account

    @property
    def is_student_linked(self):
        return self.linked_teacher_id is not None

    @property
    def free_until(self):
        """Last free moment of a teacher who has not paid (app/free_period.py)."""
        if self.trial_ends_at:
            return self.trial_ends_at
        from app.free_period import free_until
        return free_until(self.created_at)

    @property
    def is_trial_eligible(self):
        """May this teacher use any plan now without paying?

        There is one free period, counted from the day they joined. Picking or
        changing a plan inside it is free and does not make it longer.
        """
        return self.is_trial is not False and datetime.datetime.utcnow() < self.free_until

    @property
    def is_trial_active(self):
        if not self.trial_ends_at:
            return False
        return datetime.datetime.utcnow() < self.trial_ends_at

    @property
    def trial_days_left(self):
        if not self.trial_ends_at:
            return 0
        delta = self.trial_ends_at - datetime.datetime.utcnow()
        return max(0, delta.days)

    @property
    def trial_percent_used(self):
        """How much of the free period is gone, 0 to 100, for the progress bar."""
        start = self.trial_started_at or self.created_at
        if not self.trial_ends_at or not start or self.trial_ends_at <= start:
            return 0
        used = (datetime.datetime.utcnow() - start) / (self.trial_ends_at - start)
        return round(min(1, max(0, used)) * 100)

    @property
    def app_metadata(self):
        if self.app_metadata_json:
            try:
                return json.loads(self.app_metadata_json)
            except Exception:
                return {}
        return {}

    @app_metadata.setter
    def app_metadata(self, val):
        if val is not None:
            self.app_metadata_json = json.dumps(val)
        else:
            self.app_metadata_json = None

    @property
    def status_label(self) -> str:
        if self.is_suspended:
            return "Suspended"
        if self.account_status == "deleted":
            return "Deleted"
        return "Active"

    @property
    def status_color(self) -> str:
        if self.is_suspended:
            return "bg-error"
        if self.account_status == "deleted":
            return "bg-outline"
        return "bg-primary"

    @property
    def is_active(self) -> bool:
        """Flask-Login: a suspended or deleted account can't sign in."""
        return self.is_active_account

    def end_all_sessions(self) -> None:
        """Sign this account out everywhere. The caller commits."""
        self.session_token = secrets.token_hex(16)

    @property
    def is_active_account(self) -> bool:
        return (
            not bool(self.is_suspended)
            and self.account_status not in ("deleted", "suspended")
        )


class TeacherCode(db.Model):
    __tablename__ = "teacher_codes"

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    code = db.Column(db.String(6), unique=True, nullable=False)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC)
    )

    teacher = db.relationship("User", backref="codes", lazy=True)


class Plan(db.Model):
    __tablename__ = "plans"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    price = db.Column(db.Integer, nullable=False)
    tier = db.Column(db.String(50), nullable=False)


class ConsentAuditLog(db.Model):
    __tablename__ = "consent_audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    parent_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    consent_type = db.Column(db.String(50), default="DPDP_2023_PARENTAL_CONSENT")
    policy_version = db.Column(db.String(10), default="v2026.1")
    ip_address = db.Column(db.String(45), nullable=False)
    user_agent = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))

    parent = db.relationship("User", backref="consent_logs", lazy=True)


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    action = db.Column(db.String(100), nullable=False)
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), nullable=False)
    details = db.Column(db.Text, nullable=True)
    timestamp = db.Column(db.DateTime, default=lambda: datetime.datetime.now(datetime.UTC))

    user = db.relationship("User", backref="audit_logs", lazy=True)

    __table_args__ = (
        # One grant per paid order, even if the browser and Razorpay's own
        # message arrive at the same moment.
        db.Index(
            "uq_audit_payment_fulfilled", "details", unique=True,
            sqlite_where=db.text("action = 'payment_fulfilled'"),
            postgresql_where=db.text("action = 'payment_fulfilled'"),
        ),
    )


