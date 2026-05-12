"""Flask context processors — injected into every template render."""

from __future__ import annotations

import os

from flask_login import current_user

from app.extensions import db


def inject_globals() -> dict:
    return {
        "default_upi": os.environ.get(
            "DEFAULT_UPI_ID", "tutortrack.billing@okhdfcbank"
        ),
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
        pass
    return {
        "pending_approvals_count": approvals_count,
        "open_tickets_count": tickets_count,
    }


def inject_teacher_courses() -> dict:
    courses: list = []
    if (
        current_user
        and current_user.is_authenticated
        and current_user.role == "teacher"
    ):
        try:
            from app.models.course import CourseClass

            courses = CourseClass.query.filter_by(
                user_id=current_user.id
            ).all()
        except Exception:
            pass
    return {"all_teacher_courses": courses}


def inject_teacher_notifications() -> dict:
    counts = {
        "pending_enrollments_count": 0,
        "pending_fees_count": 0,
        "pending_posts_count": 0,
    }
    if (
        current_user
        and current_user.is_authenticated
        and current_user.role == "teacher"
    ):
        try:
            from app.models.course import CourseClass, Enrollment
            from app.models.finance import FeeLedger
            from app.models.student import StudentPost

            course_ids = [
                c.id
                for c in CourseClass.query.filter_by(
                    user_id=current_user.id
                ).all()
            ]
            if course_ids:
                counts["pending_enrollments_count"] = Enrollment.query.filter(
                    Enrollment.class_id.in_(course_ids),
                    Enrollment.status == "pending",
                ).count()

                counts["pending_fees_count"] = FeeLedger.query.filter(
                    FeeLedger.class_id.in_(course_ids),
                    FeeLedger.status == "claimed_paid",
                ).count()

                from app.models.course import Batch

                counts["pending_posts_count"] = (
                    StudentPost.query.join(Batch)
                    .join(CourseClass)
                    .filter(
                        CourseClass.user_id == current_user.id,
                        StudentPost.status == "Pending",
                    )
                    .count()
                )
        except Exception:
            pass
    return counts


def check_teacher_onboarding(user) -> None:
    """Auto-complete onboarding when teacher hits all three milestones."""
    if user.has_completed_onboarding:
        return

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


def register_context_processors(app) -> None:
    """Attach all context processors to *app*."""
    app.context_processor(inject_globals)
    app.context_processor(inject_pending_approvals)
    app.context_processor(inject_teacher_courses)
    app.context_processor(inject_teacher_notifications)
