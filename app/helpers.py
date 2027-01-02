"""Utility functions shared across blueprints and services."""

import datetime
import os
import secrets
import urllib.parse
from threading import Thread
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
    # Browsers drop tabs and newlines, read "\\" as "/", and treat any run of
    # leading slashes as the start of another site's address.
    if _re.search(r"[\x00-\x20\\]", target) or target.startswith("//"):
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


# ---------------------------------------------------------------------------
# Phone numbers
# ---------------------------------------------------------------------------

def normalise_phone(raw: Optional[str]) -> Optional[str]:
    """'98765 00001', '098765 00001' and '+91 98765 00001' are all
    +919876500001. Returns None when it can't be a phone number."""
    digits = _re.sub(r"\D", "", raw or "").lstrip("0")
    if len(digits) == 10:
        digits = "91" + digits
    if not 11 <= len(digits) <= 15:
        return None
    return "+" + digits


def same_phone(a: Optional[str], b: Optional[str]) -> bool:
    """The same number in full, country code included, however it is typed."""
    first = normalise_phone(a)
    return first is not None and first == normalise_phone(b)


def phone_holders(phone: str, exclude_user_id: Optional[int] = None) -> list:
    """The other accounts that have this number, however it was saved."""
    from app.models.user import User

    wanted = normalise_phone(phone)
    if not wanted:
        return []
    return [user for user in User.query.filter(User.phone_last10 == wanted[-10:])
            if user.id != exclude_user_id and same_phone(user.phone_number, wanted)]


def phone_owner(phone: str, exclude_user_id: Optional[int] = None):
    """Another account with this number, or None."""
    return next(iter(phone_holders(phone, exclude_user_id)), None)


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

def _deliver_async(app, msg) -> None:
    """Run inside a daemon thread with its own app context. Best-effort: SMTP
    failures are logged, never raised, so they cannot surface to the request."""
    if app.config.get('TESTING') or app.config.get('MAIL_SUPPRESS_SEND'):
        return
    with app.app_context():
        try:
            mail.send(msg)
        except Exception as e:  # noqa: BLE001
            app.logger.warning(f"[email] background send failed to {msg.recipients}: {e}")


def is_internal_address(address: Optional[str]) -> bool:
    """True for the domains used by accounts that the app opens itself
    (parent_...@tutortrack.local, student_...@thetutortrack.com)."""
    return (address or "").strip().lower().endswith(
        ("@tutortrack.local", "@thetutortrack.com", "@tutortrack.ai")
    )


def has_real_email(address: Optional[str]) -> bool:
    """False for the made-up addresses given to accounts opened with a family code."""
    return "@" in (address or "") and not is_internal_address(address)


def admin_session_mark(admin) -> str:
    """Ties a "view as" session to the admin's own sessions: it changes when
    their session token does (password change, reset, "end all sessions")."""
    import hashlib
    return hashlib.sha256(f"view-as:{admin.id}:{admin.session_token}".encode()).hexdigest()


def view_as_is_valid(sess) -> bool:
    """False when an admin's "view as" session has outlived the admin's rights."""
    import hmac
    from app.extensions import db
    from app.models.user import User

    admin_id = sess.get("impersonator_id")
    if not admin_id:
        return True
    admin = db.session.get(User, admin_id)
    return bool(
        admin and admin.is_superadmin and admin.is_active_account
        and hmac.compare_digest(str(sess.get("impersonator_mark") or ""), admin_session_mark(admin))
    )


def send_email_async(msg) -> bool:
    """Dispatch a prepared Message on a daemon thread so smtplib never blocks the
    request thread. Returns True if dispatch started (delivery is best-effort).

    Why: Flask-Mail/smtplib exposes no timeout. A stalled SMTP connection on
    Hetzner's restricted egress would otherwise hang the worker until the global
    socket timeout, consuming a scarce worker slot. Off-thread dispatch removes
    email from the request path entirely.
    """
    try:
        app = current_app._get_current_object()
        Thread(target=_deliver_async, args=(app, msg), daemon=True).start()
        return True
    except Exception as e:  # noqa: BLE001
        current_app.logger.error(f"[email] dispatch failed: {e}")
        return False


def send_smart_email(
    recipient_email: str,
    subject: str,
    template_name: str,
    **kwargs,
) -> bool:
    """Render a Jinja2 email template (in-request) and dispatch it off-thread."""
    try:
        msg = Message(subject, recipients=[recipient_email])
        msg.html = render_template(f"emails/{template_name}.html", **kwargs)
    except Exception as e:
        current_app.logger.error(f"Failed to build email for {recipient_email}: {e}")
        return False
    return send_email_async(msg)


def send_report_email(
    recipient_email: str,
    subject: str,
    body_html: str,
    pdf_bytes: bytes,
    pdf_filename: str,
) -> bool:
    """Build a PDF-attached report email and dispatch it off-thread."""
    try:
        msg = Message(subject, recipients=[recipient_email])
        msg.html = body_html
        msg.attach(
            pdf_filename,
            "application/pdf",
            pdf_bytes,
        )
    except Exception as e:
        current_app.logger.error(f"Failed to build report for {recipient_email}: {e}")
        return False
    return send_email_async(msg)


DEFAULT_BASE_URL = "https://thetutortrack.com"


def public_base_url() -> str:
    """Return the site's public base URL (no trailing slash).

    SEC-H1: links that are emailed or sent on WhatsApp must never be built from
    the incoming request's Host / X-Forwarded-Host headers, because an attacker
    controls those. Set BASE_APP_URL to use another address than the live site.
    Only a developer's own machine may use the address in the request.
    """
    from flask import request

    base = (os.environ.get("BASE_APP_URL") or current_app.config.get("BASE_APP_URL") or "").strip()
    if base:
        return base.rstrip("/")
    host = (request.host or "").split(":")[0].lower()
    if host in ("localhost", "127.0.0.1") and not current_app.config.get("IS_PRODUCTION"):
        return request.url_root.rstrip("/")
    return DEFAULT_BASE_URL


def public_url(endpoint: str, **values) -> str:
    """Absolute URL for *endpoint* built on public_base_url()."""
    from flask import url_for

    values.pop("_external", None)
    return public_base_url() + url_for(endpoint, **values)


def send_reset_email(user) -> None:
    """Send a password-reset email with a time-limited token."""
    from itsdangerous import URLSafeTimedSerializer

    ts = URLSafeTimedSerializer(current_app.secret_key)
    # SEC-M3: the token carries a fingerprint of the current password hash, so
    # it stops working as soon as the password changes (single use).
    token = ts.dumps(
        {"e": user.username, "h": (user.password_hash or "")[-16:]},
        salt="password-reset-salt",
    )
    reset_url = public_url("auth.reset_password", token=token)
    msg = Message(
        subject="Password Reset Request - The Tutor Track",
        sender=current_app.config["MAIL_DEFAULT_SENDER"],
        recipients=[user.username],
        body=(
            f"Hi,\n\n"
            f"We received a request to reset your The Tutor Track password.\n\n"
            f"Click the link below to reset your password (valid for 1 hour):\n"
            f"{reset_url}\n\n"
            f"If you did not request this, you can safely ignore this email.\n\n"
            f"— The Tutor Track Team\n\n"
            f"You are receiving this email because you have an account with The Tutor Track, "
            f"a software product operated by Common Man Ventures, Eroor North, Tripunithura, Kochi, Kerala, India."
        ),
    )
    send_email_async(msg)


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
    """Calculate monthly bill for a teacher based on their active plan."""
    # Lazy imports to avoid circular dependency at module level.
    from app.models.course import CourseClass
    from app.plan_limits import get_plan_config

    now = datetime.datetime.utcnow()
    billing_month = now.strftime("%B %Y")

    plan_cfg = get_plan_config(teacher, enforce_trial=False)
    plan_name = plan_cfg.get('display_name', 'Starter')
    plan_price = plan_cfg.get('price_inr', 0)
    price_display = plan_cfg.get('price_display', f'₹{plan_price}')

    students_billed = 0
    student_breakdown: list[dict] = []

    courses = CourseClass.query.filter_by(user_id=teacher.id).all()
    for course in courses:
        for batch in course.batches:
            for student in batch.students:
                if student.account_status != "active":
                    continue

                students_billed += 1
                student_breakdown.append(
                    {
                        "name": student.name,
                        "batch": batch.name,
                        "class": f"{course.grade_level} {course.subject}",
                        "enrolled_on": (
                            student.created_at.date() if student.created_at else None
                        ),
                        "billable": True,
                        "reason": "Active student",
                    }
                )

    total_due = plan_price
    if teacher.is_trial_active:
        total_due = 0

    return {
        "teacher_id": teacher.id,
        "teacher_email": teacher.username,
        "billing_month": billing_month,
        "students_billed": students_billed,
        "plan_name": plan_name,
        "plan_price": plan_price,
        "price_display": price_display,
        "rate_per_student": plan_price,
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
    """Return ``(model_name, temperature)``. The model comes from the single
    GEMINI_MODEL setting (app/config.py)."""
    from app.config import GEMINI_MODEL
    return GEMINI_MODEL, 0.4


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
    Flashes *success_msg* (if given) on success and *error_msg* on failure for HTML pages.
    """
    from app import db
    from flask import flash, has_request_context, request
    import logging as _logging

    _log = logger or _logging.getLogger(__name__)
    should_flash = False
    if has_request_context():
        path = getattr(request, 'path', '') or ''
        is_api = path.startswith('/api/') or path.startswith('/whatsapp') or getattr(request, 'is_json', False)
        should_flash = not is_api

    try:
        db.session.commit()
        if success_msg and should_flash:
            flash(success_msg, "success")
        return True
    except Exception as exc:
        db.session.rollback()
        _log.exception("DB commit failed: %s", exc)
        if error_msg and should_flash:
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


def parse_marks(raw, total) -> Optional[float]:
    """Marks typed by a teacher, or None when they aren't a number from 0 to
    *total* ("nan", "inf", "-3" and "95" out of 80 are all refused)."""
    import math
    try:
        marks = float(str(raw).strip())
    except (ValueError, TypeError):
        return None
    if not math.isfinite(marks) or marks < 0 or marks > (total or 0):
        return None
    return marks


# ---------------------------------------------------------------------------
# Product analytics event queue (PostHog)
# ---------------------------------------------------------------------------

def queue_analytics_event(event_name: str, properties: Optional[dict] = None) -> None:
    """Queue a conversion/product event in the user's Flask session for PostHog.

    Events are drained once on the next rendered HTML page via
    ``pop_analytics_events()`` inside ``templates/_partials/posthog.html``.
    No-ops safely outside a request context.
    """
    from flask import has_request_context, session

    if not event_name or not has_request_context():
        return
    try:
        events = list(session.get("_posthog_events") or [])
        if len(events) >= 20:
            events = events[-19:]
        events.append({"event": str(event_name), "properties": dict(properties or {})})
        session["_posthog_events"] = events
        session.modified = True
    except Exception:
        pass


def pop_analytics_events() -> list[dict]:
    """Pop and return queued PostHog events from the current Flask session."""
    from flask import has_request_context, session

    if not has_request_context():
        return []
    try:
        events = session.pop("_posthog_events", None)
        return events if isinstance(events, list) else []
    except Exception:
        return []
