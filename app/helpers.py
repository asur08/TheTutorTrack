"""Utility functions shared across blueprints and services."""

import datetime
import os
import secrets
import urllib.parse
from typing import Optional
import re as _re

import pytz
from flask import current_app, render_template, request
from flask_mail import Message
from urllib.parse import urlparse, urljoin

from app.extensions import mail


# ---------------------------------------------------------------------------
# URL safety
# ---------------------------------------------------------------------------

def is_safe_url(target: Optional[str]) -> bool:
    """Reject open-redirect targets."""
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


# ---------------------------------------------------------------------------
# Password strength
# ---------------------------------------------------------------------------


_COMMON_PASSWORDS = frozenset({
    "password", "12345678", "123456789", "1234567890", "qwerty123",
    "abcdefgh", "iloveyou", "sunshine", "princess", "football",
    "letmein1", "welcome1", "monkey123", "master12", "dragon12",
})

MIN_PASSWORD_LENGTH = 10


def validate_password_strength(password: str) -> tuple[bool, str]:
    """Check password meets minimum strength requirements.

    Returns (is_valid, error_message). error_message is empty when valid.
    """
    if not password or len(password) < MIN_PASSWORD_LENGTH:
        return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if not _re.search(r"[A-Z]", password):
        return False, "Password must contain at least one uppercase letter."
    if not _re.search(r"[a-z]", password):
        return False, "Password must contain at least one lowercase letter."
    if not _re.search(r"\d", password):
        return False, "Password must contain at least one digit."
    if password.lower() in _COMMON_PASSWORDS:
        return False, "This password is too common. Please choose a stronger one."
    return True, ""


# ---------------------------------------------------------------------------
# IST date helper
# ---------------------------------------------------------------------------

def format_ist_date(dt_obj) -> Optional[str]:
    """Return ISO-8601 string in IST, or ``None``."""
    if not dt_obj:
        return None
    if dt_obj.tzinfo is None:
        dt_obj = pytz.utc.localize(dt_obj)
    ist_tz = pytz.timezone("Asia/Kolkata")
    return dt_obj.astimezone(ist_tz).isoformat()


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------

def send_smart_email(
    recipient_email: str,
    subject: str,
    template_name: str,
    **kwargs,
) -> bool:
    """Send a professional email using a Jinja2 template."""
    try:
        msg = Message(subject, recipients=[recipient_email])
        msg.html = render_template(f"emails/{template_name}.html", **kwargs)
        mail.send(msg)
        return True
    except Exception as e:
        current_app.logger.error(f"Failed to send email to {recipient_email}: {e}")
        return False


def send_report_email(
    recipient_email: str,
    subject: str,
    body_html: str,
    pdf_bytes: bytes,
    pdf_filename: str,
) -> bool:
    """Send an email with an attached PDF report."""
    try:
        msg = Message(subject, recipients=[recipient_email])
        msg.html = body_html
        msg.attach(
            pdf_filename,
            "application/pdf",
            pdf_bytes,
        )
        mail.send(msg)
        return True
    except Exception as e:
        current_app.logger.error(f"Failed to send report to {recipient_email}: {e}")
        return False


def send_reset_email(user) -> None:
    """Send a password-reset email with a time-limited token."""
    from itsdangerous import URLSafeTimedSerializer
    from flask import url_for

    ts = URLSafeTimedSerializer(current_app.config.get("TOKEN_SIGNING_KEY", current_app.secret_key))
    token = ts.dumps(user.username, salt="password-reset-salt")
    reset_url = url_for("auth.reset_password", token=token, _external=True)
    msg = Message(
        subject="Password Reset Request - TutorTrack AI",
        sender=os.environ.get("MAIL_DEFAULT_SENDER", "tutortrackerai@gmail.com"),
        recipients=[user.username],
        body=(
            f"Hi,\n\n"
            f"We received a request to reset your TutorTrack AI password.\n\n"
            f"Click the link below to reset your password (valid for 1 hour):\n"
            f"{reset_url}\n\n"
            f"If you did not request this, you can safely ignore this email.\n\n"
            f"— TutorTrack AI Team"
        ),
    )
    try:
        mail.send(msg)
    except Exception as e:
        current_app.logger.error(
            f"[EMAIL ERROR] Failed to send reset email: {e}", exc_info=True
        )


# ---------------------------------------------------------------------------
# UPI / QR helpers
# ---------------------------------------------------------------------------

def generate_upi_link(upi_id: str, name: str, amount, note: str) -> str:
    """Generate a standard UPI deep-link."""
    clean_name = urllib.parse.quote(name)
    clean_note = urllib.parse.quote(note)
    return f"upi://pay?pa={upi_id}&pn={clean_name}&am={amount}&cu=INR&tn={clean_note}"


def generate_qr_url(data: str) -> str:
    """Generate a QR code image URL via the QRServer API."""
    encoded_data = urllib.parse.quote(data)
    return f"https://api.qrserver.com/v1/create-qr-code/?size=300x300&data={encoded_data}"


# ---------------------------------------------------------------------------
# Billing helper
# ---------------------------------------------------------------------------

def calculate_teacher_bill(teacher) -> dict:
    """Calculate monthly bill for a teacher based on active students."""
    # Lazy imports to avoid circular dependency at module level.
    from app.models.course import CourseClass

    now = datetime.datetime.utcnow()
    billing_month = now.strftime("%B %Y")

    students_billed = 0
    student_breakdown: list[dict] = []

    courses = CourseClass.query.filter_by(user_id=teacher.id).all()
    for course in courses:
        for batch in course.batches:
            for student in batch.students:
                if student.account_status != "active":
                    continue

                is_billable = True
                reason = "Enrolled before 7th"

                if student.created_at:
                    if (
                        student.created_at.month == now.month
                        and student.created_at.year == now.year
                    ):
                        if student.created_at.day > 7:
                            is_billable = False
                            reason = "Counts next month"

                if is_billable:
                    students_billed += 1

                student_breakdown.append(
                    {
                        "name": student.name,
                        "batch": batch.name,
                        "class": f"{course.grade_level} {course.subject}",
                        "enrolled_on": (
                            student.created_at.date() if student.created_at else None
                        ),
                        "billable": is_billable,
                        "reason": reason,
                    }
                )

    rate_per_student = 75
    total_due = students_billed * rate_per_student

    if teacher.is_trial_active:
        total_due = 0

    return {
        "teacher_id": teacher.id,
        "teacher_email": teacher.username,
        "billing_month": billing_month,
        "students_billed": students_billed,
        "rate_per_student": rate_per_student,
        "total_due": total_due,
        "student_breakdown": student_breakdown,
    }


# ---------------------------------------------------------------------------
# Code generators
# ---------------------------------------------------------------------------

def _generate_family_code() -> str:
    """Generate a unique 8-char family access code."""
    from app.models.student import StudentProfile

    while True:
        code = secrets.token_hex(4).upper()
        if not StudentProfile.query.filter_by(family_access_code=code).first():
            return code


def _generate_student_code() -> str:
    """Generate a unique 10-char student code."""
    from app.models.user import User

    while True:
        code = "STU-" + secrets.token_hex(3).upper()
        if not User.query.filter_by(student_code=code).first():
            return code


# ---------------------------------------------------------------------------
# AI service config
# ---------------------------------------------------------------------------

def get_ai_service_config(user) -> tuple[str, float]:
    """Return ``(model_name, temperature)`` based on user tier."""
    return "gemini-2.5-flash", 0.4


# ---------------------------------------------------------------------------
# Safe DB commit
# ---------------------------------------------------------------------------

def safe_commit(
    success_msg: Optional[str] = None,
    error_msg: str = "An error occurred. Please try again.",
    logger=None,
) -> bool:
    """Wrap ``db.session.commit()`` in try/except with rollback.

    Returns ``True`` on success, ``False`` on failure.
    Flashes *success_msg* (if given) on success and *error_msg* on failure.
    """
    from app import db
    from flask import flash
    import logging as _logging

    _log = logger or _logging.getLogger(__name__)
    try:
        db.session.commit()
        if success_msg:
            flash(success_msg, "success")
        return True
    except Exception as exc:
        db.session.rollback()
        _log.exception("DB commit failed: %s", exc)
        flash(error_msg, "error")
        return False


# ---------------------------------------------------------------------------
# Safe int cast
# ---------------------------------------------------------------------------

def safe_int(value, default: Optional[int] = None) -> Optional[int]:
    """Cast *value* to ``int``, returning *default* on failure."""
    try:
        return int(value)
    except (ValueError, TypeError):
        return default
