"""Flask context processors — injected into every template render.

Query results are cached on Flask ``g`` so multiple processors sharing
the same data (e.g. teacher courses) only hit the DB once per request.

Key note: ``_get_teacher_courses`` uses ``subqueryload`` to eagerly fetch
the ``batches`` relationship in a single extra SQL query.  Without this,
Jinja's lazy access to ``course.batches`` would fire N+1 queries and, if
the SQLAlchemy session expired between the context-processor run and the
template render, raise ``DetachedInstanceError`` — silently caught and
returned as an empty list, leaving the Schedule modal dropdown blank.
"""

from __future__ import annotations

import datetime
import logging
import os

from flask import g
from flask_login import current_user
from sqlalchemy.orm import subqueryload

from app.extensions import db

logger = logging.getLogger(__name__)


def _get_teacher_courses() -> list:
    """Return current teacher's courses, cached on ``g`` for the request.

    Uses ``subqueryload`` to eagerly hydrate the ``batches`` relationship so
    that Jinja template access to ``course.batches`` never triggers a
    lazy-load after the session may have expired, and to avoid N+1 queries.
    """
    if hasattr(g, "teacher_courses"):
        return g.teacher_courses

    from app.models.course import CourseClass
    from app.services import DataScopingService

    try:
        courses = (
            CourseClass.query
            .filter(DataScopingService.own_courses(current_user))
            .options(subqueryload(CourseClass.batches))
            .order_by(CourseClass.grade_level, CourseClass.subject)
            .all()
        )
    except Exception:
        db.session.rollback()
        logger.exception(
            "DB error fetching courses for teacher %s — returning empty list",
            current_user.id,
        )
        courses = []

    g.teacher_courses = courses
    return courses


def _is_teacher() -> bool:
    return (
        current_user
        and current_user.is_authenticated
        and current_user.role == "teacher"
    )


def ist_text(when, fmt: str = "%d %b %Y, %I:%M %p") -> str:
    """A stored UTC time as people in India read it, or '' when missing."""
    if not when:
        return ""
    if when.tzinfo is not None:
        when = when.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return (when + datetime.timedelta(hours=5, minutes=30)).strftime(fmt)


def material_icons_url() -> str:
    """Google Fonts link for only the icons the app uses (plan F1).

    The full icon font was about 4 MB on every page; this one is about 120 KB.
    The list lives in app/material_icons.py (scripts/update_icon_list.py).
    """
    from app.material_icons import ICON_NAMES

    return (
        "https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:"
        "wght,FILL@100..700,0..1&icon_names=" + ",".join(ICON_NAMES) + "&display=block"
    )


def inject_globals() -> dict:
    from flask import current_app
    from app.helpers import pop_analytics_events

    raw_same_as = (
        current_app.config.get("SOCIAL_SAME_AS")
        or os.environ.get("SOCIAL_SAME_AS")
        or ""
    )
    social_same_as = [u.strip() for u in raw_same_as.split(",") if u.strip()]

    social_links = {}
    for url in social_same_as:
        low = url.lower()
        if "linkedin.com" in low and "linkedin" not in social_links:
            social_links["linkedin"] = url
        elif "instagram.com" in low and "instagram" not in social_links:
            social_links["instagram"] = url

    from app.utils import ist_today, whatsapp_chat_link

    today = ist_today()
    return {
        # Dates in India, ready for <input type="date">.
        "today_iso": today.isoformat(),
        "tomorrow_iso": (today + datetime.timedelta(days=1)).isoformat(),
        # Only a UPI ID the owner set on the server; never a made-up one
        # (plan A3). Empty means "contact support to pay".
        "default_upi": (os.environ.get("DEFAULT_UPI_ID") or "").strip(),
        "material_icons_url": material_icons_url(),
        "whatsapp_chat_link": whatsapp_chat_link,
        "ist_text": ist_text,
        "pop_analytics_events": pop_analytics_events,
        "social_same_as": social_same_as,
        "social_links": social_links,
    }


def inject_pending_approvals() -> dict:
    approvals_count = 0
    tickets_count = 0
    try:
        if current_user.is_authenticated and (
            current_user.is_superadmin or current_user.role == "admin"
        ):
            from app.models.misc import SupportTicket
            from app.models.user import User

            approvals_count = User.query.filter_by(
                role="teacher", is_approved=False
            ).count()
            tickets_count = SupportTicket.query.filter_by(
                status="open"
            ).count()
    except Exception:
        db.session.rollback()
        logger.exception("Failed to load pending approvals for admin context")
    return {
        "pending_approvals_count": approvals_count,
        "open_tickets_count": tickets_count,
    }


def inject_teacher_courses() -> dict:
    """Inject ``all_teacher_courses`` and ``teacher_courses_load_error`` into
    every template context for the current teacher.

    ``teacher_courses_load_error`` is ``True`` when a network drop, security
    header violation, or DB error prevented the data from being fetched.  The
    template uses this flag to show a distinct error message instead of
    treating the failure identically to a legitimately empty course roster.
    """
    courses: list = []
    load_error: bool = False

    try:
        if _is_teacher():
            courses = _get_teacher_courses()
    except Exception:
        load_error = True
        db.session.rollback()
        logger.exception(
            "Failed to load courses for teacher %s — modal dropdown will "
            "show error fallback",
            getattr(current_user, "id", "anonymous"),
        )

    return {
        "all_teacher_courses": courses,
        "teacher_courses_load_error": load_error,
    }


def inject_teacher_notifications() -> dict:
    counts = {
        "pending_enrollments_count": 0,
        "pending_fees_count": 0,
        "pending_posts_count": 0,
    }
    try:
        if _is_teacher():
            from app.models.course import Batch, CourseClass, Enrollment
            from app.models.finance import FeeLedger
            from app.models.student import StudentPost

            courses = _get_teacher_courses()
            course_ids = [c.id for c in courses]

            if course_ids:
                counts["pending_enrollments_count"] = Enrollment.query.filter(
                    Enrollment.class_id.in_(course_ids),
                    Enrollment.status == "pending",
                ).count()

                counts["pending_fees_count"] = FeeLedger.query.filter(
                    FeeLedger.class_id.in_(course_ids),
                    FeeLedger.status == "claimed_paid",
                ).count()

                counts["pending_posts_count"] = (
                    StudentPost.query.join(Batch)
                    .join(CourseClass)
                    .filter(
                        CourseClass.id.in_(course_ids),
                        StudentPost.status == "Pending",
                    )
                    .count()
                )
    except Exception:
        db.session.rollback()
        logger.exception(
            "Failed to load notifications for teacher %s",
            getattr(current_user, "id", "anonymous"),
        )
    return counts


def check_teacher_onboarding(user) -> None:
    """Auto-complete onboarding when teacher hits all three milestones."""
    if getattr(user, "has_completed_onboarding", True):
        return

    try:
        from app.models.assessment import Score
        from app.models.course import CourseClass
        from app.models.student import StudentProfile

        courses = CourseClass.query.filter_by(user_id=user.id).all()
        if not courses:
            return

        has_batch = any(c.batches for c in courses)
        if not has_batch:
            return

        batch_ids = [b.id for c in courses for b in c.batches]
        has_student = (
            StudentProfile.query.filter(
                StudentProfile.batch_id.in_(batch_ids)
            ).first()
            is not None
        )
        if not has_student:
            return

        all_exam_ids = [
            e.id for c in courses for b in c.batches for e in b.exams
        ]
        has_score = (
            Score.query.filter(Score.exam_id.in_(all_exam_ids)).first() is not None
            if all_exam_ids
            else False
        )
        if has_batch and has_student and has_score:
            user.has_completed_onboarding = True
            db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception(
            "Failed to safely check onboarding for teacher %s",
            getattr(user, "id", "unknown"),
        )


def inject_pricing() -> dict:
    """Inject canonical plans and add-on pricing into all templates."""
    from app.plan_limits import (
        PLAN_CONFIG,
        ADDON_CONFIG,
        ai_credit_pack,
        get_public_individual_plans,
        get_public_institution_plans,
        get_pricing_tiers_for_refund,
    )
    return {
        "PLANS": PLAN_CONFIG,
        "ADDONS": ADDON_CONFIG,
        "ai_credit_pack": ai_credit_pack,
        "INDIVIDUAL_PLANS": get_public_individual_plans(),
        "INSTITUTION_PLANS": get_public_institution_plans(),
        "REFUND_PLANS": get_pricing_tiers_for_refund(),
    }


def register_context_processors(app) -> None:
    """Attach all context processors to *app*."""
    app.context_processor(inject_globals)
    app.context_processor(inject_pending_approvals)
    app.context_processor(inject_teacher_courses)
    app.context_processor(inject_teacher_notifications)
    app.context_processor(inject_pricing)
