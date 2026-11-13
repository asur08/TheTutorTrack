"""
Plan limits configuration and enforcement helpers.

Plan tiers:  'starter' | 'pro' | 'center' | 'enterprise'

Usage in routes:
    from app.plan_limits import get_plan_config, check_course_limit, check_student_limit
"""
import datetime
from flask_login import current_user

# ---------------------------------------------------------------------------
# Plan configuration table
# ---------------------------------------------------------------------------

PLAN_CONFIG = {
    'starter': {
        'max_courses': 1,        # classes / batches
        'max_students': 10,      # total students across all classes
        'ai_credits_monthly': 10,
        'whatsapp_monthly_quota': 0,
        'price_inr': 0,
        'display_name': 'Starter',
    },
    'pro': {  # Backwards compatibility alias for Pro Lite
        'max_courses': 3,
        'max_students': 50,
        'ai_credits_monthly': 150,
        'whatsapp_monthly_quota': 0,
        'price_inr': 599,
        'display_name': 'Pro Lite',
    },
    'pro_lite': {
        'max_courses': 3,
        'max_students': 50,
        'ai_credits_monthly': 150,
        'whatsapp_monthly_quota': 0,
        'price_inr': 599,
        'display_name': 'Pro Lite',
    },
    'pro_whatsapp': {
        'max_courses': 5,
        'max_students': 100,
        'ai_credits_monthly': 300,
        'whatsapp_monthly_quota': 500,
        'price_inr': 999,
        'display_name': 'Pro WhatsApp',
    },
    'center': {
        'max_courses': None,     # unlimited
        'max_students': 300,
        'ai_credits_monthly': 1000,
        'whatsapp_monthly_quota': 1500,
        'price_inr': 1999,
        'display_name': 'Coaching Center',
    },
    'enterprise': {
        'max_courses': None,
        'max_students': None,    # unlimited
        'ai_credits_monthly': None,  # unlimited
        'whatsapp_monthly_quota': None,  # unlimited
        'price_inr': 4999,
        'display_name': 'Enterprise',
    },
}

# Fallback when plan_type is NULL (old accounts created before this feature)
_DEFAULT_PLAN = 'starter'


def get_plan_config(user=None):
    """Return the plan config dict for a user (or the current_user)."""
    u = user or current_user
    if not u or u.is_anonymous:
        return PLAN_CONFIG[_DEFAULT_PLAN]

    # If user belongs to an institute, use institute plan limits
    if getattr(u, 'primary_institute_id', None):
        from app.extensions import db
        from app.models.institute import Institute
        inst = db.session.get(Institute, u.primary_institute_id)
        if inst and inst.subscription_plan:
            return PLAN_CONFIG.get(inst.subscription_plan, PLAN_CONFIG[_DEFAULT_PLAN])

    plan = getattr(u, 'plan_type', None) or _DEFAULT_PLAN
    return PLAN_CONFIG.get(plan, PLAN_CONFIG[_DEFAULT_PLAN])


def get_ai_credits_for_plan(plan_type: str) -> int:
    """Return the monthly AI credit allocation for a given plan slug."""
    cfg = PLAN_CONFIG.get(plan_type, PLAN_CONFIG[_DEFAULT_PLAN])
    return cfg['ai_credits_monthly'] or 0


def get_whatsapp_quota_for_plan(plan_type: str) -> int:
    """Return the monthly WhatsApp message allocation for a given plan slug."""
    cfg = PLAN_CONFIG.get(plan_type, PLAN_CONFIG[_DEFAULT_PLAN])
    return cfg.get('whatsapp_monthly_quota') or 0


# ---------------------------------------------------------------------------
# Limit check helpers (return True if allowed, False if limit exceeded)
# ---------------------------------------------------------------------------

def _count_teacher_courses(user):
    """Total CourseClass rows owned by this teacher."""
    from app import CourseClass, db
    return CourseClass.query.filter(
        db.cast(CourseClass.user_id, db.String) == str(user.id)
    ).count()


def _count_institute_courses(institute_id):
    """Total CourseClass rows in this institute."""
    from app.models import CourseClass
    return CourseClass.query.filter_by(institute_id=institute_id).count()


def _count_teacher_students(user):
    """
    Total distinct StudentProfile rows across all batches that belong to
    courses owned by this teacher.
    """
    from app import CourseClass, Batch, StudentProfile, db
    course_ids = [
        c.id for c in CourseClass.query.filter(
            db.cast(CourseClass.user_id, db.String) == str(user.id)
        ).all()
    ]
    if not course_ids:
        return 0
    batch_ids = [
        b.id for b in Batch.query.filter(Batch.course_class_id.in_(course_ids)).all()
    ]
    if not batch_ids:
        return 0
    return StudentProfile.query.filter(
        StudentProfile.batch_id.in_(batch_ids)
    ).count()


def _count_institute_students(institute_id):
    """Total distinct StudentProfile rows in this institute."""
    from app.models import StudentProfile
    return StudentProfile.query.filter_by(institute_id=institute_id).count()


def can_create_course(user=None) -> tuple[bool, str]:
    """
    Returns (allowed: bool, reason: str).
    reason is empty string when allowed.
    """
    u = user or current_user
    cfg = get_plan_config(u)
    limit = cfg['max_courses']
    if limit is None:
        return True, ''
    
    if getattr(u, 'primary_institute_id', None):
        current_count = _count_institute_courses(u.primary_institute_id)
    else:
        current_count = _count_teacher_courses(u)

    if current_count >= limit:
        plan_name = cfg['display_name']
        return False, (
            f"You've reached the {plan_name} plan limit of {limit} "
            f"class{'es' if limit != 1 else ''}. "
            f"Upgrade your plan to create more."
        )
    return True, ''


def can_add_student(user=None) -> tuple[bool, str]:
    """
    Returns (allowed: bool, reason: str).
    """
    u = user or current_user
    cfg = get_plan_config(u)
    limit = cfg['max_students']
    if limit is None:
        return True, ''

    if getattr(u, 'primary_institute_id', None):
        current_count = _count_institute_students(u.primary_institute_id)
    else:
        current_count = _count_teacher_students(u)

    if current_count >= limit:
        plan_name = cfg['display_name']
        return False, (
            f"You've reached the {plan_name} plan limit of {limit} students. "
            f"Upgrade your plan to add more."
        )
    return True, ''


# ---------------------------------------------------------------------------
# Plan activation helper (called from payment webhook)
# ---------------------------------------------------------------------------

def activate_plan(user, plan_type: str):
    """
    Set the user's plan_type and replenish AI credits to the plan allocation.
    Call this inside a db.session that will be committed by the caller.
    """
    plan_type = plan_type.lower().strip()
    if plan_type not in PLAN_CONFIG:
        raise ValueError(f"Unknown plan_type: {plan_type!r}")
    user.plan_type = plan_type
    credits = get_ai_credits_for_plan(plan_type)
    if credits:                     # None means unlimited — don't cap
        user.ai_credits = max(user.ai_credits or 0, credits)
    user.credits_reset_at = datetime.datetime.utcnow()


# ---------------------------------------------------------------------------
# AI credit pricing policy (I6) — the single place that says what costs what.
#
# Rules:
#   * Teacher-initiated generation costs credits (checked before the API
#     call, deducted only on success — services/ai_service.py).
#   * Per-question generation costs 1 credit per question.
#   * Parent/assistant narrative flows are free: they are rate-limited
#     engagement surfaces, not content factories, and parents have no
#     upgrade path to buy credits.
#   * Background report dispatch is free for the same reason; its cost
#     control is the time budget, not credits.
# Routes must reference these constants instead of hardcoding integers.
# ---------------------------------------------------------------------------

AI_CREDIT_COSTS = {
    'quiz_generation': 1,        # teacher_content/ai_tools.py generate_ai_quiz
    'question_per_item': 1,      # generate_ai_questions (credits = count * this)
    'question_regenerate': 1,    # regenerate_single_question
    'batch_analysis_draft': 1,   # teacher_content/exams.py draft route decorator
    'ai_insight': 1,             # blueprints/api.py ai_insight
    'parent_narrative': 0,       # parent dashboard narrative — free by policy
    'assistant_chat': 0,         # streaming assistant — free, rate-limited
    'report_dispatch': 0,        # monthly reports — free, time-budgeted
}
