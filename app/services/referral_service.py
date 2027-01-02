"""Teacher referral program business logic and reward engine for 2027."""
import datetime
import logging
from typing import Optional, Tuple

from app.extensions import db
from app.free_period import LAUNCH_FREE_UNTIL
from app.helpers import safe_commit, same_phone
from app.models.referral import TeacherReferral
from app.models.user import User

logger = logging.getLogger(__name__)

# Constants (Canonical 2027 Rules)
INDIVIDUAL_TIERS = {"pro", "pro_lite", "pro_whatsapp"}
REFERRAL_DISCOUNT_PERCENT = 50
REFERRAL_DISCOUNT_CYCLES = 3
MAX_REFERRER_FREE_MONTHS = 6

# Founding Cohort Trial (Capped at 10 teachers, valid through March 31, 2027)
FOUNDING_COUPON_CODE = "WELCOME2027"
FOUNDING_COUPON_ALIASES = {FOUNDING_COUPON_CODE, "FOUNDING10", "FOUNDER10", "BETA2027"}
FOUNDING_COUPON_CAP = 10
FOUNDING_TRIAL_END_DATE = LAUNCH_FREE_UNTIL


class ReferralService:
    @staticmethod
    def is_founding_coupon(code: str) -> bool:
        """Check if code matches the special founding cohort coupon."""
        if not code:
            return False
        return code.strip().upper() in FOUNDING_COUPON_ALIASES

    @staticmethod
    def get_founding_coupon_claimed_count() -> int:
        """Return the count of teachers who have claimed the founding cohort promotion."""
        try:
            return User.query.filter(
                User.role == "teacher",
                User.is_verified.isnot(False),  # a sign-up that was never confirmed takes no place
                (
                    User.referred_by.in_(FOUNDING_COUPON_ALIASES)
                    | (User.app_metadata_json.like('%"founding_cohort": true%'))
                    | (User.app_metadata_json.like(f'%"coupon_code": "{FOUNDING_COUPON_CODE}"%'))
                    | (User.app_metadata_json.like('%"coupon_code": "FOUNDING10"%'))
                ),
            ).count()
        except Exception as e:
            logger.warning("Error querying founding coupon claimed count: %s", e)
            return FOUNDING_COUPON_CAP  # can't tell, so give nothing away

    @staticmethod
    def apply_founding_coupon(user: User) -> Tuple[bool, str]:
        """Apply the Founding Cohort Pro access until March 31, 2027 if within the 10-user limit."""
        if not user or user.role not in ("teacher", "admin"):
            return False, "This coupon is reserved exclusively for educators."

        meta = user.app_metadata or {}
        if meta.get("founding_cohort") or (user.referred_by and user.referred_by.upper() in FOUNDING_COUPON_ALIASES):
            return True, "🎉 Your Founding Educator Pro access is already active until March 31, 2027!"

        claimed = ReferralService.get_founding_coupon_claimed_count()
        if claimed >= FOUNDING_COUPON_CAP:
            return (
                False,
                f"The Founding Educator Cohort is now full (capped at {FOUNDING_COUPON_CAP} teachers). You still get the same free time as every new teacher.",
            )

        user.plan_type = "pro"
        user.is_trial = True
        user.trial_started_at = user.trial_started_at or datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
        # The code never shortens the free time the teacher already has.
        user.trial_ends_at = max(user.trial_ends_at or FOUNDING_TRIAL_END_DATE, FOUNDING_TRIAL_END_DATE)
        user.ai_credits = max(getattr(user, "ai_credits", 0) or 0, 150)
        user.referred_by = FOUNDING_COUPON_CODE

        meta["founding_cohort"] = True
        meta["coupon_code"] = FOUNDING_COUPON_CODE
        meta["promo_applied_at"] = datetime.datetime.now(datetime.UTC).isoformat()
        user.app_metadata = meta

        # Count again with this claim written: two teachers may have taken the
        # last place at the same moment.
        db.session.flush()
        if ReferralService.get_founding_coupon_claimed_count() > FOUNDING_COUPON_CAP:
            db.session.rollback()
            return False, "The Founding Educator Cohort is now full."

        if safe_commit():
            logger.info(
                "Founding coupon applied for user %s (%d/%d claimed)",
                user.id,
                claimed + 1,
                FOUNDING_COUPON_CAP,
            )
            return (
                True,
                "🎉 Promo code WELCOME2027 applied! Welcome to the Founding Educator Cohort — enjoy Pro tier access completely free until March 31, 2027.",
            )
        return False, "Failed to apply promotional code. Please try again."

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

        if referee.paid_until or (referee.plan_type not in (None, "starter") and not referee.is_trial):
            logger.info("Referral refused: %s already pays for a plan.", referee.id)
            return None
        if TeacherReferral.query.filter_by(referrer_id=referee.id, referee_id=referrer.id).first():
            logger.info("Referral refused: %s and %s would refer each other.", referee.id, referrer.id)
            return None

        if same_phone(referrer.phone_number, referee.phone_number):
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
        user: User, plan_type: str, full_amount: float, billing_cycle: str = "monthly"
    ) -> Tuple[float, bool]:
        """Calculate discounted billing amount if user is eligible under individual tiers."""
        if (
            user
            and plan_type in INDIVIDUAL_TIERS
            and billing_cycle == "monthly"  # "50% off for 3 months", not for years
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
        if referral.status == "registered" and referrer and same_phone(referrer.phone_number, referee.phone_number):
            # The number may have been added after the code was used.
            logger.warning("Referral reward refused: same phone number for %s and %s", referrer.id, referee.id)
            referral.status = "expired"
        elif referral.status == "registered" and referrer:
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
    def take_back_reward(referee: User, order_id: str) -> None:
        """The referee's payment was refunded: the free month it earned goes too."""
        referral = TeacherReferral.query.filter_by(referee_id=referee.id, last_order_id=order_id).first()
        if not referral or referral.status != "qualified" or not referral.referrer:
            return
        referrer = referral.referrer
        referrer.referral_credits_months = max(0, (referrer.referral_credits_months or 0) - 1)
        if referrer.paid_until:
            referrer.paid_until -= datetime.timedelta(days=30)
        referral.status, referral.reward_granted_at = "registered", None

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
            f"Hey! I use The Tutor Track to manage my classes, track student attendance, and automatically generate report cards. "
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
