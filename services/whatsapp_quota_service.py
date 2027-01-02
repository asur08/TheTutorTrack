"""
WhatsApp Quota and Usage Tracking Service.
Enforces plan-level WhatsApp quotas, rolling 30-day billing cycle resets,
and add-on credit consumption.
"""
import datetime
import logging
from app.extensions import db
from app.helpers import safe_commit
from app.models.user import User
from app.plan_limits import get_plan_config, institute_paid_plan

logger = logging.getLogger(__name__)


TRIAL_WHATSAPP_CAP = 100  # messages per 30 days during an unpaid free trial


def _in_unpaid_trial(user) -> bool:
    """A teacher on a free trial who has not paid yet (a payment sets
    is_trial to False). Members of a paid institute are covered by it."""
    if getattr(user, "role", None) != "teacher" or institute_paid_plan(user):
        return False
    return bool(getattr(user, "is_trial", False)) and bool(getattr(user, "is_trial_active", False))


def get_user_whatsapp_status(user) -> dict:
    """
    Computes current WhatsApp quota, usage, and available credits for a user.
    Handles rolling 30-day reset if cycle has elapsed.
    """
    if not user:
        return {
            "plan_id": "starter",
            "plan_name": "Starter",
            "base_quota": 0,
            "usage_count": 0,
            "extra_credits": 0,
            "remaining_base": 0,
            "total_remaining": 0,
            "can_send": False,
            "percent_used": 0,
            "reset_at": None,
            "next_reset_date": None,
        }

    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)

    # Initialize or reset rolling 30-day cycle
    reset_at = user.whatsapp_reset_at
    if reset_at is not None and getattr(reset_at, "tzinfo", None) is not None:
        reset_at = reset_at.astimezone(datetime.UTC).replace(tzinfo=None)

    if reset_at is None:
        user.whatsapp_reset_at = now
        user.whatsapp_usage_count = 0
        safe_commit()
        reset_at = now
    elif (now - reset_at) >= datetime.timedelta(days=30):
        logger.info(
            "Resetting 30-day WhatsApp usage count for user %s (previous usage: %s)",
            user.id,
            user.whatsapp_usage_count,
        )
        user.whatsapp_usage_count = 0
        user.whatsapp_reset_at = now
        safe_commit()
        reset_at = now

    plan_cfg = get_plan_config(user)
    base_quota = plan_cfg.get("whatsapp_monthly_quota")  # int or None (unlimited)
    if _in_unpaid_trial(user):
        # Anand, Jan 1 2027: nobody checks new teachers by hand any more, so a
        # free trial that nobody has paid for sends at most TRIAL_WHATSAPP_CAP
        # messages. Bought extra messages still count on top.
        base_quota = TRIAL_WHATSAPP_CAP if base_quota is None else min(base_quota, TRIAL_WHATSAPP_CAP)
    usage_count = user.whatsapp_usage_count or 0
    extra_credits = user.whatsapp_extra_credits or 0
    next_reset = reset_at + datetime.timedelta(days=30) if reset_at else None

    if base_quota is None:
        return {
            "plan_id": plan_cfg.get("id", "enterprise"),
            "plan_name": plan_cfg.get("display_name", "Enterprise"),
            "base_quota": None,
            "usage_count": usage_count,
            "extra_credits": extra_credits,
            "remaining_base": None,
            "total_remaining": None,
            "can_send": True,
            "percent_used": 0,
            "reset_at": reset_at,
            "next_reset_date": next_reset,
        }

    remaining_base = max(0, base_quota - usage_count)
    total_remaining = remaining_base + extra_credits
    can_send = total_remaining > 0

    if base_quota > 0:
        percent_used = min(100, round((usage_count / base_quota) * 100))
    else:
        percent_used = 100 if usage_count > 0 else 0

    return {
        "plan_id": plan_cfg.get("id", "starter"),
        "plan_name": plan_cfg.get("display_name", "Starter"),
        "base_quota": base_quota,
        "usage_count": usage_count,
        "extra_credits": extra_credits,
        "remaining_base": remaining_base,
        "total_remaining": total_remaining,
        "can_send": can_send,
        "percent_used": percent_used,
        "reset_at": reset_at,
        "next_reset_date": next_reset,
    }


def record_whatsapp_dispatch(user) -> bool:
    """
    Attempts to charge 1 WhatsApp message against user's quota.
    Deducts from base_quota first; if exhausted, deducts from extra_credits.
    Returns True if quota was available and recorded, False if quota exceeded.
    """
    if not user:
        return False

    status = get_user_whatsapp_status(user)
    if not status["can_send"]:
        logger.warning(
            "WhatsApp quota exceeded for user %s (plan=%s, usage=%s, extra=%s)",
            user.id,
            status["plan_id"],
            status["usage_count"],
            status["extra_credits"],
        )
        return False

    # One UPDATE with the limit in it, so messages sent at the same moment
    # can't go over the plan.
    used = db.func.coalesce(User.whatsapp_usage_count, 0)
    extra = db.func.coalesce(User.whatsapp_extra_credits, 0)
    row = User.query.filter(User.id == user.id)
    quota = status["base_quota"]
    in_plan = row if quota is None else row.filter(used < quota)
    taken = in_plan.update({"whatsapp_usage_count": used + 1}, synchronize_session=False) or row.filter(extra > 0).update(
        {"whatsapp_usage_count": used + 1, "whatsapp_extra_credits": extra - 1}, synchronize_session=False)
    if not safe_commit():
        return False
    db.session.refresh(user)
    return bool(taken)


def send_counted(user, send, **message) -> bool:
    """Send one WhatsApp message and charge it to this teacher's plan.

    Returns False, without sending, when no messages are left."""
    if not user or not get_user_whatsapp_status(user)["can_send"]:
        return False
    extra_before = user.whatsapp_extra_credits or 0
    if not record_whatsapp_dispatch(user):  # reserved before it is sent
        return False
    paid_with_extra = (user.whatsapp_extra_credits or 0) < extra_before
    sent = False
    try:
        sent = bool(send(**message))
    finally:
        if not sent:
            User.query.filter(User.id == user.id).update({
                "whatsapp_usage_count": User.whatsapp_usage_count - 1,
                "whatsapp_extra_credits": db.func.coalesce(User.whatsapp_extra_credits, 0) + int(paid_with_extra),
            }, synchronize_session=False)
            safe_commit()
    return sent
