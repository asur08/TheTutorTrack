"""
Tests for 2027 Teacher Referral Program:
- Referral code creation and signup linking
- Anti-fraud guards (self-referral and matching phone numbers)
- 50% discount calculation restricted to individual tutor tiers for 3 cycles
- Referrer rewards (1 free month, 30-day paid_until advance, max 6 months cap)
- Idempotency with order_id
- Teacher dashboard referral statistics
"""
import datetime
from unittest.mock import PropertyMock, patch

from app.free_period import free_until
from app.models.referral import TeacherReferral
from app.models.user import User
from app.services.referral_service import (
    MAX_REFERRER_FREE_MONTHS,
    REFERRAL_DISCOUNT_CYCLES,
    ReferralService,
)


def _create_teacher(db, username, referral_code, phone=None, credits=0, paid_until=None):
    user = User(
        username=username,
        password_hash="dummy_hash_for_testing",
        role="teacher",
        referral_code=referral_code,
        phone_number=phone,
        referral_credits_months=credits,
        referral_discount_cycles_remaining=0,
        paid_until=paid_until,
        is_verified=True,
        is_approved=True,
    )
    db.session.add(user)
    db.session.commit()
    return user


def test_referral_linking_success(app, db):
    with app.app_context():
        referrer = _create_teacher(db, "t1@test.com", "TCH-ALICE01", phone="+919876543210")
        referee = _create_teacher(db, "t2@test.com", "TCH-BOB02", phone="+919876543211")

        ref = ReferralService.link_teacher_referral(referee, "TCH-ALICE01")
        assert ref is not None
        assert ref.referrer_id == referrer.id
        assert ref.referee_id == referee.id
        assert ref.status == "registered"
        assert referee.referral_discount_cycles_remaining == REFERRAL_DISCOUNT_CYCLES
        assert referee.referred_by == "TCH-ALICE01"


def test_referral_anti_fraud_self_referral(app, db):
    with app.app_context():
        teacher = _create_teacher(db, "self@test.com", "TCH-SELF01")
        ref = ReferralService.link_teacher_referral(teacher, "TCH-SELF01")
        assert ref is None

        count = TeacherReferral.query.filter_by(referee_id=teacher.id).count()
        assert count == 0


def test_referral_anti_fraud_duplicate_phone(app, db):
    with app.app_context():
        _create_teacher(db, "r1@test.com", "TCH-PHONE01", phone="+919876543210")
        referee = _create_teacher(db, "r2@test.com", "TCH-PHONE02", phone="9876543210")

        ref = ReferralService.link_teacher_referral(referee, "TCH-PHONE01")
        assert ref is None

        referee_record = TeacherReferral.query.filter_by(referee_id=referee.id).first()
        assert referee_record is None


def test_referral_discount_amount(app, db):
    with app.app_context():
        referee = _create_teacher(db, "referee@test.com", "TCH-DISC01")
        referee.referral_discount_cycles_remaining = 3
        db.session.commit()

        # Individual Tiers qualify for 50%
        amt, disc = ReferralService.get_referral_discount_amount(referee, "pro_lite", 599.0)
        assert disc is True
        assert amt == 299.5

        amt, disc = ReferralService.get_referral_discount_amount(referee, "pro_whatsapp", 999.0)
        assert disc is True
        assert amt == 499.5

        # Coaching Center plan is excluded
        amt, disc = ReferralService.get_referral_discount_amount(referee, "center", 2499.0)
        assert disc is False
        assert amt == 2499.0

        # When cycles exhausted
        referee.referral_discount_cycles_remaining = 0
        db.session.commit()
        amt, disc = ReferralService.get_referral_discount_amount(referee, "pro_lite", 599.0)
        assert disc is False
        assert amt == 599.0


def test_paid_conversion_grants_free_month_and_consumes_cycle(app, db):
    with app.app_context():
        now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
        referrer = _create_teacher(db, "ref_p1@test.com", "TCH-PAY01", phone="919123456780", paid_until=now)
        referee = _create_teacher(db, "ref_p2@test.com", "TCH-PAY02", phone="919123456781")

        ReferralService.link_teacher_referral(referee, "TCH-PAY01")
        assert referee.referral_discount_cycles_remaining == 3

        with patch("app.services.whatsapp_service.whatsapp_service.send_referral_reward_alert") as mock_wa:
            mock_wa.return_value = True

            # First conversion
            ref_rec = ReferralService.process_referral_on_paid_conversion(
                referee, "pro_lite", order_id="order_test_101"
            )

            assert ref_rec.status == "qualified"
            assert ref_rec.discount_cycles_used == 1
            assert referee.referral_discount_cycles_remaining == 2
            assert referrer.referral_credits_months == 1
            assert referrer.paid_until is not None
            assert (referrer.paid_until - now).days >= 29
            mock_wa.assert_called_once()

            # Idempotency check with the same order_id
            ref_rec_dup = ReferralService.process_referral_on_paid_conversion(
                referee, "pro_lite", order_id="order_test_101"
            )
            assert ref_rec_dup.discount_cycles_used == 1
            assert referee.referral_discount_cycles_remaining == 2
            assert referrer.referral_credits_months == 1

            # Subsequent billing cycle (order 2)
            ref_rec_2 = ReferralService.process_referral_on_paid_conversion(
                referee, "pro_lite", order_id="order_test_102"
            )
            assert ref_rec_2.discount_cycles_used == 2
            assert referee.referral_discount_cycles_remaining == 1
            # Referrer does not receive another month for second cycle
            assert referrer.referral_credits_months == 1


def test_paid_conversion_cap_at_six_months(app, db):
    with app.app_context():
        # Referrer already at max 6 free months
        referrer = _create_teacher(
            db, "max_ref@test.com", "TCH-MAX01", phone="919000000001", credits=MAX_REFERRER_FREE_MONTHS
        )
        referee = _create_teacher(db, "new_t@test.com", "TCH-MAX02", phone="919000000002")

        ReferralService.link_teacher_referral(referee, "TCH-MAX01")

        ref_rec = ReferralService.process_referral_on_paid_conversion(
            referee, "pro_whatsapp", order_id="order_cap_999"
        )
        assert ref_rec.status == "qualified_cap_reached"
        assert referrer.referral_credits_months == MAX_REFERRER_FREE_MONTHS
        assert referee.referral_discount_cycles_remaining == 2


def test_teacher_referral_stats(app, db):
    with app.app_context():
        teacher = _create_teacher(db, "stats@test.com", "TCH-STAT99", credits=2)
        referee = _create_teacher(db, "sub@test.com", "TCH-SUB01")
        ReferralService.link_teacher_referral(referee, "TCH-STAT99")

        stats = ReferralService.get_teacher_referral_stats(teacher, "https://thetutortrack.com")
        assert stats["referral_code"] == "TCH-STAT99"
        assert "ref=TCH-STAT99" in stats["share_url"]
        assert "50% off for 3 months" in stats["whatsapp_share_text"]
        assert stats["total_referrals"] == 1
        assert stats["free_months_banked"] == 2
        assert stats["max_free_months"] == 6
        assert stats["cap_reached"] is False


def test_signup_integration_links_referral(client, app, db):
    with app.app_context():
        referrer = _create_teacher(db, "alice_ref@example.com", "TCH-ALICE99")
        referrer_id = referrer.id

    with patch("app.send_email_async") as mock_email:
        mock_email.return_value = True
        resp = client.post(
            "/signup",
            data={
                "username": "bob_new@example.com",
                "password": "Password123!@#",
                "role": "teacher",
                "display_name": "Bob Tutor",
                "referred_by": "TCH-ALICE99",
            },
            follow_redirects=False,
        )
        assert resp.status_code == 302

    with app.app_context():
        bob = User.query.filter_by(username="bob_new@example.com").first()
        assert bob is not None
        assert bob.referral_discount_cycles_remaining == 3
        assert bob.referred_by == "TCH-ALICE99"

        ref = TeacherReferral.query.filter_by(referee_id=bob.id).first()
        assert ref is not None
        assert ref.referrer_id == referrer_id
        assert ref.status == "registered"


def test_api_create_order_applies_referral_discount(client, app, db):
    from blueprints.payment import payment_service

    with app.app_context():
        teacher = _create_teacher(db, "ref_discount_teacher@example.com", "TCH-DISC50")
        teacher.referral_discount_cycles_remaining = 3
        teacher.is_trial = False  # the free time is over
        db.session.commit()
        teacher_id = teacher.id

    # SEC-C4: plan orders need a signed-in buyer; the price comes from the server.
    with client.session_transaction() as sess:
        sess["_user_id"] = str(teacher_id)

    with patch.object(type(payment_service), "is_configured", new_callable=PropertyMock, return_value=True), \
         patch.object(payment_service, "create_order") as mock_order:
        mock_order.return_value = {"id": "order_mock_123", "amount": 29950, "currency": "INR"}

        resp = client.post(
            "/api/create-order",
            json={
                "amount": 59900,  # ₹599 in paise
                "currency": "INR",
                "notes": {
                    "payment_type": "plan_upgrade",
                    "plan_type": "pro_lite",
                    "user_id": teacher_id,
                },
            },
        )
        assert resp.status_code == 200
        mock_order.assert_called_once()
        call_args = mock_order.call_args[1]
        assert call_args["amount"] == 29950
        assert call_args["notes"]["is_referral_discount"] == "true"


def test_founding_coupon_application(app, db):
    with app.app_context():
        teacher = _create_teacher(db, "founding_t@test.com", "TCH-FOUND01")
        assert ReferralService.is_founding_coupon("WELCOME2027") is True
        assert ReferralService.is_founding_coupon("welcome2027") is True
        assert ReferralService.is_founding_coupon("FOUNDING10") is True
        assert ReferralService.is_founding_coupon("BETA2027") is True

        applied, msg = ReferralService.apply_founding_coupon(teacher)
        assert applied is True
        assert "WELCOME2027" in msg
        assert teacher.plan_type == "pro"
        assert teacher.is_trial is True
        assert teacher.trial_ends_at == free_until(datetime.datetime(2027, 1, 1))
        assert teacher.referred_by == "WELCOME2027"
        assert teacher.app_metadata.get("founding_cohort") is True


def test_founding_coupon_cap(app, db):
    with app.app_context():
        with patch.object(ReferralService, "get_founding_coupon_claimed_count", return_value=10):
            late_teacher = _create_teacher(db, "late_t@test.com", "TCH-LATE01")
            applied, msg = ReferralService.apply_founding_coupon(late_teacher)
            assert applied is False
            assert "now full" in msg


def test_login_applies_welcome2027_but_changes_no_profile(app, db, client):
    from werkzeug.security import generate_password_hash
    with app.app_context():
        teacher = User(
            username="login_founding@test.com",
            password_hash=generate_password_hash("Secret123!"),
            role="teacher",
            is_verified=True,
            is_approved=True,
        )
        db.session.add(teacher)
        db.session.commit()

    resp = client.post("/login", data={
        "username": "login_founding@test.com",
        "password": "Secret123!",
        "display_name": "Dr. Ramesh Sharma",
        "upi_id": "teacher@okhdfcbank",
        "referral_code": "WELCOME2027",
    }, follow_redirects=True)
    assert resp.status_code == 200

    with app.app_context():
        updated = User.query.filter_by(username="login_founding@test.com").first()
        # The payout UPI ID changes only on the settings page, which alerts the owner.
        assert updated.display_name is None and updated.upi_id is None
        assert updated.plan_type == "pro"
        assert updated.trial_ends_at == free_until(datetime.datetime(2027, 1, 1))
        assert updated.referred_by == "WELCOME2027"
