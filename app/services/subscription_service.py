"""Service to handle Institute subscriptions and plan activations."""

import datetime
from app.extensions import db
from app.models import Institute, User
from app.plan_limits import get_ai_credits_for_plan


class SubscriptionService:
    @staticmethod
    def activate_institute_plan(institute_id: int, plan_type: str, subscription_id: str | None = None) -> bool:
        """Activate or upgrade the subscription plan for an institute and replenish admin credits."""
        inst = db.session.get(Institute, institute_id)
        if not inst:
            return False

        plan_type = plan_type.lower().strip()
        inst.subscription_plan = plan_type
        if subscription_id:
            inst.razorpay_subscription_id = subscription_id
        inst.is_active = True

        # Replenish admin AI credits to plan default
        admin = db.session.get(User, inst.admin_user_id)
        if admin:
            admin.plan_type = plan_type
            credits = get_ai_credits_for_plan(plan_type)
            if credits:
                admin.ai_credits = max(admin.ai_credits or 0, credits)
            admin.credits_reset_at = datetime.datetime.now(datetime.UTC)

        db.session.commit()
        return True
