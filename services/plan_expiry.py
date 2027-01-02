"""Paid plans end when the payment period ends (audit point 10).

Before, the Razorpay webhook handled only subscription start and charge
events and nothing ever wrote ``paid_until``, so a cancelled or failed
subscription kept its paid plan forever.

* ``record_paid_period`` is called when money arrives (subscription charge,
  one-time plan purchase) and moves ``paid_until`` forward.
* ``record_lapse`` is called on subscription cancel / halt / complete and
  sets ``paid_until`` to the end of the period already paid for.
* ``run_plan_expiry`` runs nightly (n8n calls /api/n8n/plan-expiry). It
  emails a warning 3 days before the end and moves expired accounts back to
  the free Starter plan.

Safety: an account is only ever downgraded when ``paid_until`` has been set
and has passed, and no paid one-time period (``trial_ends_at`` on a
non-trial account) is still running. Accounts that never had ``paid_until``
written are left alone.
"""
from __future__ import annotations

import datetime
import logging

from app.extensions import db

logger = logging.getLogger(__name__)

FREE_PLAN = "starter"
WARN_DAYS_BEFORE = 3
# Razorpay can charge a little after the period ends; don't downgrade on the
# exact second.
GRACE = datetime.timedelta(days=1)


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC).replace(tzinfo=None)


def _naive(dt):
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(datetime.UTC).replace(tzinfo=None)
    return dt


def _from_unix(ts):
    try:
        return datetime.datetime.fromtimestamp(int(ts), datetime.UTC).replace(tzinfo=None)
    except (TypeError, ValueError, OverflowError):
        return None


def _monthly_price(plan_type) -> float:
    """Price per month; the free plan counts as the cheapest paid one."""
    from app.plan_limits import PLAN_CONFIG
    prices = {name: float(cfg.get("price_inr") or 0) for name, cfg in PLAN_CONFIG.items()}
    return prices.get(plan_type) or min(p for p in prices.values() if p > 0)


def _same_value_end(end, old_plan, new_plan):
    """Time left on the old plan, as the time the same money buys on the new one."""
    left = end - _now()
    if left <= datetime.timedelta(0):
        return end
    return _now() + left * (_monthly_price(old_plan) / _monthly_price(new_plan))


def record_paid_period(user, *, current_end=None, days=None, previous_plan=None) -> None:
    """Money arrived: paid_until moves forward, never back (referral free
    months may already have pushed it further). On a change of plan, time left
    from the old plan counts for its value, not day for day."""
    end = _from_unix(current_end) if current_end else None
    if end is None and days:
        end = _now() + datetime.timedelta(days=days)
    if end is None:
        return
    changed = bool(previous_plan) and previous_plan != user.plan_type
    existing = _effective_end(user) if changed else _naive(user.paid_until)
    if existing and changed:
        existing = _same_value_end(existing, previous_plan, user.plan_type)
    user.paid_until = max(existing, end) if existing else end
    if changed and not user.is_trial:
        user.trial_ends_at = user.paid_until  # the old plan's end date no longer counts
    _clear_warning(user)


def record_lapse(user, *, current_end=None) -> None:
    """Subscription stopped: the plan runs to the end of the period already
    paid for (or ends now if Razorpay gave no period end)."""
    end = _from_unix(current_end) or _now()
    user.paid_until = end


def take_back_period(user, *, days) -> None:
    """A payment was refunded in full: remove the time it bought."""
    end = (_effective_end(user) or _now()) - datetime.timedelta(days=days)
    if end <= _now() + GRACE:
        user.plan_type, end = FREE_PLAN, _now()
    user.paid_until = end
    if not user.is_trial:
        user.trial_ends_at = end


def _effective_end(user):
    """Latest moment this account is known to be paid up to, or None."""
    ends = [_naive(user.paid_until)]
    if not getattr(user, "is_trial", False):
        ends.append(_naive(getattr(user, "trial_ends_at", None)))
    ends = [e for e in ends if e]
    return max(ends) if ends else None


def _clear_warning(user) -> None:
    meta = user.app_metadata or {}
    if meta.pop("plan_expiry_warned_for", None) is not None:
        user.app_metadata = meta


def _warn(user, end) -> bool:
    meta = user.app_metadata or {}
    key = end.strftime("%Y-%m-%d")
    if meta.get("plan_expiry_warned_for") == key:
        return False
    email = user.username if user.username and "@" in user.username else None
    if email:
        try:
            from flask_mail import Message
            from app.helpers import send_email_async

            msg = Message("Your The Tutor Track plan ends soon", recipients=[email])
            msg.body = (
                f"Hi {user.display_name or 'there'},\n\n"
                f"Your The Tutor Track {user.plan_type.replace('_', ' ').title()} plan is paid up to "
                f"{end.strftime('%d %b %Y')}. After that your account moves to the free Starter plan "
                f"and paid features stop. You can renew any time from Billing in the app.\n\n"
                f"— The Tutor Track"
            )
            send_email_async(msg)
        except Exception as e:  # noqa: BLE001
            logger.warning("Plan expiry warning email failed for user %s: %s", user.id, e)
    meta["plan_expiry_warned_for"] = key
    user.app_metadata = meta
    return True


def run_plan_expiry(dry_run: bool = False) -> dict:
    from app.models.user import User

    now = _now()
    warn_before = now + datetime.timedelta(days=WARN_DAYS_BEFORE)
    candidates = User.query.filter(
        User.plan_type.isnot(None),
        User.plan_type != FREE_PLAN,
        User.paid_until.isnot(None),
        User.paid_until <= warn_before,
    ).all()

    downgraded, warned = [], []
    for user in candidates:
        end = _effective_end(user)
        if end is None:
            continue
        if end + GRACE <= now:
            downgraded.append({"user_id": user.id, "plan": user.plan_type, "paid_until": end.isoformat()})
            if not dry_run:
                logger.warning("Plan expired: user %s %s -> %s (paid until %s)",
                               user.id, user.plan_type, FREE_PLAN, end)
                user.plan_type = FREE_PLAN
                _clear_warning(user)
        elif end <= warn_before:
            if dry_run:
                warned.append({"user_id": user.id, "plan": user.plan_type, "paid_until": end.isoformat()})
            elif _warn(user, end):
                warned.append({"user_id": user.id, "plan": user.plan_type, "paid_until": end.isoformat()})

    if not dry_run and (downgraded or warned):
        db.session.commit()
    return {"dry_run": dry_run, "downgraded": downgraded, "warned": warned}
