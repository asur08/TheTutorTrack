"""
Plan limits configuration and enforcement helpers.

Plan tiers:  'starter' | 'pro' | 'center' | 'enterprise'

Usage in routes:
    from app.plan_limits import get_plan_config, check_course_limit, check_student_limit
"""
import datetime
import os

from flask import current_app, has_app_context
from flask_login import current_user


def institutes_enabled() -> bool:
    """Are the plans and pages for several teachers open to customers?

    Hidden since Jan 2 2027 (Anand): nobody uses them yet, and paying for one
    does not work properly. Fix the billing before setting INSTITUTES_ENABLED=true.
    """
    if has_app_context() and 'INSTITUTES_ENABLED' in current_app.config:
        return bool(current_app.config['INSTITUTES_ENABLED'])
    return os.environ.get('INSTITUTES_ENABLED', 'false').lower() in ('true', '1', 'yes')


# Plans for more than one teacher. Not shown or sold while institutes are hidden.
MULTI_TEACHER_PLANS = frozenset({'center', 'institute', 'enterprise'})


def plan_on_sale(plan_type: str) -> bool:
    return plan_type not in MULTI_TEACHER_PLANS or institutes_enabled()

# ---------------------------------------------------------------------------
# Plan configuration table (Single Source of Truth)
# ---------------------------------------------------------------------------

PLAN_CONFIG = {
    'starter': {
        'id': 'starter',
        'display_name': 'Starter',
        'price_inr': 0,
        'price_display': '₹0',
        'period_display': '/forever',
        'annual_price_inr': 0,
        'annual_price_display': '₹0',
        'annual_savings_inr': 0,
        'max_courses': 1,        # classes / batches
        'max_students': 10,      # total students across all classes
        'max_tutors': 1,
        'ai_credits_monthly': 10,
        'whatsapp_monthly_quota': 0,
        'tagline': 'Try the platform with a small batch. No time limit.',
        'is_popular': False,
        'is_seat_based': False,
        'target_audience': 'individual',
        'features': [
            'Up to 10 Students',
            '1 Class / Batch',
            'Attendance Tracking',
            'Basic Progress Notes',
            '10 AI Credits / mo',
        ],
    },
    'pro_lite': {
        'id': 'pro_lite',
        'display_name': 'Pro Lite',
        'price_inr': 599,
        'price_display': '₹599',
        'period_display': '/mo',
        'annual_price_inr': 5999,
        'annual_price_display': '₹5,999',
        'annual_savings_inr': 1189,
        'max_courses': 3,
        'max_students': 50,
        'max_tutors': 1,
        'ai_credits_monthly': 150,
        'whatsapp_monthly_quota': 100,
        'tagline': 'Track fees and send 100 WhatsApp alerts a month.',
        'is_popular': False,
        'is_seat_based': False,
        'target_audience': 'individual',
        'features': [
            'Up to 50 Students',
            '3 Classes / Batches',
            '100 WhatsApp Alerts / mo',
            'AI Monthly Reports (Email)',
            'Parent Portal (read-only)',
            'Basic Fee Tracking',
            '150 AI Credits / mo',
            'NCERT Syllabus Maps',
        ],
    },
    'pro': {  # Backwards compatibility alias for Pro Lite
        'id': 'pro_lite',
        'display_name': 'Pro Lite',
        'price_inr': 599,
        'price_display': '₹599',
        'period_display': '/mo',
        'annual_price_inr': 5999,
        'annual_price_display': '₹5,999',
        'annual_savings_inr': 1189,
        'max_courses': 3,
        'max_students': 50,
        'max_tutors': 1,
        'ai_credits_monthly': 150,
        'whatsapp_monthly_quota': 100,
        'tagline': 'Track fees and send 100 WhatsApp alerts a month.',
        'is_popular': False,
        'is_seat_based': False,
        'target_audience': 'individual',
        'features': [
            'Up to 50 Students',
            '3 Classes / Batches',
            '100 WhatsApp Alerts / mo',
            'AI Monthly Reports (Email)',
            'Parent Portal (read-only)',
            'Basic Fee Tracking',
            '150 AI Credits / mo',
            'NCERT Syllabus Maps',
        ],
    },
    'pro_whatsapp': {
        'id': 'pro_whatsapp',
        'display_name': 'Pro WhatsApp',
        'price_inr': 999,
        'price_display': '₹999',
        'period_display': '/mo',
        'annual_price_inr': 9999,
        'annual_price_display': '₹9,999',
        'annual_savings_inr': 1989,
        'max_courses': 5,
        'max_students': 100,
        'max_tutors': 1,
        'ai_credits_monthly': 300,
        'whatsapp_monthly_quota': 500,
        'tagline': 'Automate attendance & report cards directly on WhatsApp.',
        'is_popular': True,
        'is_seat_based': False,
        'target_audience': 'individual',
        'features': [
            'Up to 100 Students',
            '5 Classes / Batches',
            '500 WhatsApp Alerts / mo',
            'WhatsApp PDF Report Cards',
            'WhatsApp Attendance Alerts',
            'Interactive Parent Portal',
            'AI Question Sets & Worksheets',
            '300 AI Credits / mo',
            'Full Fee Ledger',
            'Priority 24hr Support',
        ],
    },
    'center': {
        'id': 'center',
        'display_name': 'Coaching Center',
        'price_inr': 4999,
        'price_display': '₹4,999',
        'period_display': '/mo',
        'annual_price_inr': 49999,
        'annual_price_display': '₹49,999',
        'annual_savings_inr': 9989,
        'max_courses': None,     # unlimited
        'max_students': 300,
        'max_tutors': 8,
        'ai_credits_monthly': 1000,
        'whatsapp_monthly_quota': 1500,
        'tagline': 'For coaching academies with multiple tutors.',
        'is_popular': False,
        'is_seat_based': False,
        'target_audience': 'individual',
        'features': [
            'Up to 300 Students',
            'Up to 8 Tutors / Teachers',
            'Unlimited Classes / Batches',
            '1,500 WhatsApp Alerts / mo',
            'Full Fee Ledger & Reconciliation',
            'Your Logo on Parent Emails',
            '1,000 AI Credits / mo',
            'Multi-Tutor Analytics & Roles',
            'Dedicated Onboarding Call',
        ],
    },
    'institute': {
        'id': 'institute',
        'display_name': 'Institutions',
        'price_inr': 2000,
        'price_display': '₹2,000',
        'period_display': '/tutor/mo',
        'annual_price_inr': 19999,
        'annual_price_display': '₹19,999',
        'annual_savings_inr': 4001,
        'max_courses': None,     # unlimited
        'max_students': 1000,
        'max_tutors': 8,
        'ai_credits_monthly': 1000,
        'whatsapp_monthly_quota': 1500,
        'tagline': 'Centralized payment and governance for tutoring centers.',
        'is_popular': False,
        'is_seat_based': True,
        'target_audience': 'institution',
        'features': [
            'Centralized Admin Dashboard',
            'Up to 8 Tutors / Teachers',
            'Shared parent/student portal across classes',
            'Centralized billing (owner pays for all seats)',
            'Role-Based Access (Admin vs Instructor)',
            '1,000 AI Credits per tutor / mo',
            'Standard SLA & Onboarding call',
        ],
    },
    'enterprise': {
        'id': 'enterprise',
        'display_name': 'Enterprise',
        'price_inr': 0,
        'price_display': 'Custom',
        'period_display': 'pricing',
        'annual_price_inr': None,
        'annual_price_display': 'Custom',
        'annual_savings_inr': 0,
        'max_courses': None,     # unlimited
        'max_students': None,    # unlimited
        'max_tutors': None,      # unlimited
        'ai_credits_monthly': None,  # unlimited
        'whatsapp_monthly_quota': None,  # unlimited
        'tagline': 'Tailored quote based on scale, SLA, and onboarding needs.',
        'is_popular': False,
        'is_seat_based': False,
        'target_audience': 'institution',
        'features': [
            'Unlimited Students',
            'Unlimited Tutors / Instructors',
            'Multi-location / Franchise Panel',
            'White-label Option (custom domain)',
            'Custom API Access & Integrations',
            'SSO + Bulk Onboarding',
            'Dedicated Account Manager',
            'Guaranteed High Availability SLA',
        ],
    },
}

# ---------------------------------------------------------------------------
# Add-on configuration table
# ---------------------------------------------------------------------------

ADDON_CONFIG = [
    {
        'id': 'ai_credits_100',
        'title': '100 AI Credits',
        'credits': 100,
        'price_inr': 149,
        'price_display': '₹149',
        'period': 'One-time top-up',
        'tagline': 'Pay only for what you generate without tier jumps.',
        'icon': 'sparkles',
    },
    {
        'id': 'students_50',
        'title': '+50 Students',
        'price_inr': 199,
        'price_display': '₹199',
        'period': '/mo',
        'tagline': 'Grow without tier jump.',
        'icon': 'users',
    },
    {
        'id': 'sms_pack',
        'title': 'SMS Pack',
        'price_inr': 99,
        'price_display': '₹99',
        'period': '/mo',
        'tagline': 'For parents without WhatsApp.',
        'icon': 'message-circle',
    },
    {
        'id': 'priority_support',
        'title': 'Priority Support',
        'price_inr': 299,
        'price_display': '₹299',
        'period': '/mo',
        'tagline': '24hr dedicated response time.',
        'icon': 'headphones',
    },
    {
        'id': 'whatsapp_1000',
        'title': '1,000 WhatsApp Alerts',
        'price_inr': 249,
        'price_display': '₹249',
        'period': 'One-time top-up',
        'tagline': 'Never pause parent alerts. Carries forward indefinitely.',
        'icon': 'message-square',
        'whatsapp_credits': 1000,
    },
]


def get_public_individual_plans() -> list[dict]:
    """Return ordered list of plans for individual tutors."""
    plans = [PLAN_CONFIG['starter'], PLAN_CONFIG['pro_lite'], PLAN_CONFIG['pro_whatsapp']]
    return plans + [PLAN_CONFIG['center']] if institutes_enabled() else plans


def get_public_institution_plans() -> list[dict]:
    """Return ordered list of plans for institutions."""
    return [PLAN_CONFIG['institute'], PLAN_CONFIG['enterprise']] if institutes_enabled() else []


def get_pricing_tiers_for_refund() -> list[dict]:
    """Return representative plans to display on refund policy."""
    plans = [PLAN_CONFIG['pro_lite'], PLAN_CONFIG['pro_whatsapp']]
    return plans + [PLAN_CONFIG['center'], PLAN_CONFIG['institute']] if institutes_enabled() else plans

# Fallback when plan_type is NULL (old accounts created before this feature)
_DEFAULT_PLAN = 'starter'


def institute_paid_plan(user) -> str | None:
    """The paid plan of this teacher's institute, or None.

    An institute on the free plan says nothing about the teacher: typing a
    centre name at sign-up used to create one, and it must not cut the limits
    of a plan the teacher pays for."""
    if not getattr(user, 'primary_institute_id', None):
        return None
    from app.extensions import db
    from app.models.institute import Institute
    inst = db.session.get(Institute, user.primary_institute_id)
    plan = inst.subscription_plan if inst else None
    return plan if plan in PLAN_CONFIG and plan != _DEFAULT_PLAN else None


def get_plan_config(user=None, enforce_trial: bool = True):
    """Return the plan config dict for a user (or the current_user).

    enforce_trial=False returns the plan the user picked (used for billing,
    which shows what is owed after the trial).
    """
    u = user or current_user
    if not u or u.is_anonymous:
        return PLAN_CONFIG[_DEFAULT_PLAN]

    # A paid institute covers its teachers; otherwise their own plan counts.
    inst_plan = institute_paid_plan(u)
    if inst_plan:
        return PLAN_CONFIG[inst_plan]

    plan = getattr(u, 'plan_type', None) or _DEFAULT_PLAN
    # SEC-H3: a paid plan is free to use at first (app/free_period.py). Once that
    # is over and nothing was paid (is_trial still True), fall back to Starter.
    if enforce_trial and plan != _DEFAULT_PLAN and _trial_expired_unpaid(u):
        return PLAN_CONFIG[_DEFAULT_PLAN]
    return PLAN_CONFIG.get(plan, PLAN_CONFIG[_DEFAULT_PLAN])


def _trial_expired_unpaid(user) -> bool:
    import datetime as _dt
    if not getattr(user, 'is_trial', False):
        return False
    ends = getattr(user, 'free_until', None)
    if not ends:
        return False
    if ends.tzinfo is not None:
        ends = ends.astimezone(_dt.UTC).replace(tzinfo=None)
    return _dt.datetime.now(_dt.UTC).replace(tzinfo=None) >= ends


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


def _lock_owner(u) -> None:
    """Hold the owner's row until the commit, so two requests at the same moment
    can't both take the last place. An UPDATE that changes nothing locks on
    SQLite too, where SELECT ... FOR UPDATE does nothing."""
    from app.extensions import db
    from app.models import Institute, User
    if getattr(u, 'primary_institute_id', None):
        db.session.query(Institute).filter_by(id=u.primary_institute_id).update(
            {'id': Institute.id}, synchronize_session=False)
    elif getattr(u, 'id', None):
        db.session.query(User).filter_by(id=u.id).update({'id': User.id}, synchronize_session=False)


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

    _lock_owner(u)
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

    _lock_owner(u)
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


def switch_plan_while_free(user, plan_type: str) -> None:
    """Move a teacher who is still in the free period to another plan.

    The free period keeps its end date. AI credits are only added when the new
    plan has more than any plan already tried, so switching back and forth
    earns nothing. The caller commits."""
    meta = user.app_metadata or {}
    given = max(meta.get('free_plan_credits', 0), get_ai_credits_for_plan(user.plan_type))
    offered = get_ai_credits_for_plan(plan_type)
    user.ai_credits = (user.ai_credits or 0) + max(0, offered - given)
    meta['free_plan_credits'] = max(given, offered)
    user.app_metadata = meta
    user.plan_type = plan_type
    if not user.trial_ends_at:
        user.trial_ends_at = user.free_until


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
    'batch_analysis_draft': 1,   # per student drafted, teacher_content/exams.py (Dec 24 2026)
    'ai_insight': 1,             # blueprints/api.py ai_insight
    'parent_narrative': 0,       # parent dashboard narrative — free by policy
    'assistant_chat': 0,         # streaming assistant — free, rate-limited
    'report_dispatch': 0,        # monthly reports — free, time-budgeted
}


def ai_credit_pack() -> dict:
    """The one AI credit pack sold anywhere in the app (Dec 2026 decision:
    100 credits for Rs 149; the old 50-for-Rs 25 pack is gone)."""
    pack = next(a for a in ADDON_CONFIG if a['id'] == 'ai_credits_100')
    return {"price_inr": pack['price_inr'], "credits": pack['credits'],
            "price_display": pack['price_display']}
