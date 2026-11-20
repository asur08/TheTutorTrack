"""Teacher referral program business logic and reward engine for 2027."""
import datetime
import logging
from typing import Optional, Tuple

from app.extensions import db
from app.helpers import safe_commit
from app.models.referral import TeacherReferral
from app.models.user import User

logger = logging.getLogger(__name__)

# Constants (Canonical 2027 Rules)
INDIVIDUAL_TIERS = {"pro", "pro_lite", "pro_whatsapp"}
REFERRAL_DISCOUNT_PERCENT = 50
REFERRAL_DISCOUNT_CYCLES = 3
MAX_REFERRER_FREE_MONTHS = 6


class ReferralService:
    @staticmethod
    def link_teacher_referral(referee: User, referral_code: str) -> Optional[TeacherReferral]:
        """Validate referral code, check anti-fraud guards, and link referee to referrer."""
        if not referral_code or not referee or referee.role != "teacher":
            return None

        clean_code = referral_code.strip().upper()

        referrer = User.query.filter(
            db.func.upper(User.referral_code) == clean_code,
            User.role == "teacher",
        ).first()

        if not referrer or referrer.id == referee.id:
            logger.info("Invalid referral attempt: referrer not found or self-referral.")
            return None

        # Anti-fraud: phone uniqueness guard (normalizing digits to catch formatted variants)
        ref_digits = "".join(filter(str.isdigit, referrer.phone_number or ""))
        referee_digits = "".join(filter(str.isdigit, referee.phone_number or ""))
        if (
            ref_digits
            and referee_digits
            and (
                ref_digits == referee_digits
                or (
                    len(ref_digits) >= 10
                    and len(referee_digits) >= 10
                    and ref_digits[-10:] == referee_digits[-10:]
                )
            )
        ):
            logger.warning(
                "Referral rejected: matching phone number between referrer %s and referee %s",
                referrer.id,
                referee.id,
            )
            return None

        existing = TeacherReferral.query.filter_by(referee_id=referee.id).first()
        if existing:
            logger.info("Referee %s already has an associated referral record.", referee.id)
            return existing

        referral = TeacherReferral(
            referrer_id=referrer.id,
            referee_id=referee.id,
            referral_code=clean_code,
            status="registered",
            discount_cycles_used=0,
        )
        db.session.add(referral)

        # Initialize referee's 3-cycle 50% discount allowance
        referee.referral_discount_cycles_remaining = REFERRAL_DISCOUNT_CYCLES
        referee.referred_by = clean_code

        if safe_commit():
            logger.info(
                "Teacher referral linked successfully: %s referred by %s (code: %s)",
                referee.id,
                referrer.id,
                clean_code,
            )
            return referral
        return None

    @staticmethod
    def get_referral_discount_amount(
        user: User, plan_type: str, full_amount: float
    ) -> Tuple[float, bool]:
        """Calculate discounted billing amount if user is eligible under individual tiers."""
        if (
            user
            and plan_type in INDIVIDUAL_TIERS
            and getattr(user, "referral_discount_cycles_remaining", 0) > 0
        ):
            discounted = round(full_amount * (1.0 - REFERRAL_DISCOUNT_PERCENT / 100.0), 2)
            return discounted, True
        return full_amount, False

    @staticmethod
    def process_referral_on_paid_conversion(
        referee: User, plan_type: str, order_id: Optional[str] = None
    ) -> Optional[TeacherReferral]:
        """Trigger referrer reward and update discount cycle upon successful subscription payment."""
        if not referee or plan_type not in INDIVIDUAL_TIERS:
            return None

        referral = TeacherReferral.query.filter_by(referee_id=referee.id).first()
        if not referral:
            return None

        # Idempotency guard: if this exact order was already processed, avoid duplicate action
        if order_id and referral.last_order_id == order_id:
            logger.info("Order %s already processed for referral %s", order_id, referral.id)
            return referral

        if order_id:
            referral.last_order_id = order_id

        referrer = referral.referrer
        now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)

        # 1. First Paid Conversion: reward the referring teacher
        if referral.status == "registered" and referrer:
            if referrer.referral_credits_months < MAX_REFERRER_FREE_MONTHS:
                referrer.referral_credits_months += 1

                # Advance referrer's paid_until subscription timeline by 30 days
                if referrer.paid_until and referrer.paid_until > now:
                    referrer.paid_until = referrer.paid_until + datetime.timedelta(days=30)
                else:
                    referrer.paid_until = now + datetime.timedelta(days=30)

                referral.status = "qualified"
                referral.reward_granted_at = now
                logger.info(
                    "Referral qualified! Referrer %s granted 1 free month (total banked: %d/%d)",
                    referrer.id,
                    referrer.referral_credits_months,
                    MAX_REFERRER_FREE_MONTHS,
                )

                # Send notification to referring teacher
                try:
                    from app.services.whatsapp_service import whatsapp_service
                    if referrer.phone_number:
                        p_name = referrer.display_name or "Teacher"
                        referee_name = referee.display_name or "A colleague"
                        whatsapp_service.send_referral_reward_alert(
                            to_number=referrer.phone_number,
                            teacher_name=p_name,
                            colleague_name=referee_name,
                            free_months_banked=referrer.referral_credits_months,
                            max_cap=MAX_REFERRER_FREE_MONTHS,
                        )
                except Exception as exc:
                    logger.warning("Failed to dispatch WhatsApp referral reward notification: %s", exc)
            else:
                referral.status = "qualified_cap_reached"
                referral.reward_granted_at = now
                logger.info(
                    "Referral qualified but referrer %s reached annual cap of %d free months.",
                    referrer.id,
                    MAX_REFERRER_FREE_MONTHS,
                )

        # 2. Consume one discount cycle for the referee
        if referee.referral_discount_cycles_remaining > 0:
            referee.referral_discount_cycles_remaining -= 1
            referral.discount_cycles_used += 1

        safe_commit()
        return referral

    @staticmethod
    def get_teacher_referral_stats(user: User, base_url: str = "") -> dict:
        """Return comprehensive referral statistics and sharing payload for teacher dashboard."""
        if not user or user.role != "teacher":
            return {}

        referrals_query = TeacherReferral.query.filter_by(referrer_id=user.id)
        total_count = referrals_query.count()
        qualified_count = referrals_query.filter(
            TeacherReferral.status.in_(["qualified", "qualified_cap_reached"])
        ).count()

        code = user.referral_code
        if not code:
            from blueprints.auth import _generate_unique_referral_code
            code = _generate_unique_referral_code()
            user.referral_code = code
            safe_commit()

        share_url = f"{base_url.rstrip('/')}/signup?ref={code}&role=teacher" if code else ""
        wa_share_text = (
            f"Hey! I use TutorTrack AI to manage my classes, track student attendance, and automatically generate report cards. "
            f"Sign up with my link to get 50% off for 3 months: {share_url}"
        )

        return {
            "referral_code": code,
            "share_url": share_url,
            "whatsapp_share_text": wa_share_text,
            "total_referrals": total_count,
            "qualified_referrals": qualified_count,
            "free_months_banked": user.referral_credits_months,
            "max_free_months": MAX_REFERRER_FREE_MONTHS,
            "cap_reached": user.referral_credits_months >= MAX_REFERRER_FREE_MONTHS,
            "discount_cycles_remaining": getattr(user, "referral_discount_cycles_remaining", 0),
            "paid_until": user.paid_until.strftime("%d %b %Y") if user.paid_until else None,
        }


referral_service = ReferralService()
