"""
Unit and integration tests for WhatsApp quota enforcement, 30-day reset,
add-on extra credit deduction, and fallback to email.
"""
import datetime
from app.extensions import db
from app.models.user import User
from services.whatsapp_quota_service import get_user_whatsapp_status, record_whatsapp_dispatch


def test_whatsapp_status_by_plan(app):
    with app.app_context():
        # Starter user
        starter_user = User(username="starter_tutor@test.com", password_hash="dummy", role="teacher", plan_type="starter")
        db.session.add(starter_user)
        db.session.commit()

        status = get_user_whatsapp_status(starter_user)
        assert status["base_quota"] == 0
        assert status["can_send"] is False
        assert status["remaining_base"] == 0

        # Pro Lite user (email only)
        pro_lite_user = User(username="pro_lite_tutor@test.com", password_hash="dummy", role="teacher", plan_type="pro_lite")
        db.session.add(pro_lite_user)
        db.session.commit()

        status = get_user_whatsapp_status(pro_lite_user)
        assert status["base_quota"] == 0
        assert status["can_send"] is False

        # Pro WhatsApp user
        pro_wa_user = User(username="pro_wa_tutor@test.com", password_hash="dummy", role="teacher", plan_type="pro_whatsapp")
        db.session.add(pro_wa_user)
        db.session.commit()

        status = get_user_whatsapp_status(pro_wa_user)
        assert status["base_quota"] == 500
        assert status["usage_count"] == 0
        assert status["remaining_base"] == 500
        assert status["can_send"] is True


def test_whatsapp_quota_consumption_and_cap(app):
    with app.app_context():
        tutor = User(
            username="quota_tutor@test.com",
            password_hash="dummy",
            role="teacher",
            plan_type="pro_whatsapp",
            whatsapp_usage_count=499,
            whatsapp_extra_credits=0,
            whatsapp_reset_at=datetime.datetime.now(datetime.UTC),
        )
        db.session.add(tutor)
        db.session.commit()

        # 500th message: should succeed
        status = get_user_whatsapp_status(tutor)
        assert status["can_send"] is True
        assert status["remaining_base"] == 1

        success = record_whatsapp_dispatch(tutor)
        assert success is True
        assert tutor.whatsapp_usage_count == 500

        # 501st message: base quota exhausted, 0 extra credits -> should fail!
        status = get_user_whatsapp_status(tutor)
        assert status["can_send"] is False
        assert status["remaining_base"] == 0
        assert status["total_remaining"] == 0

        success = record_whatsapp_dispatch(tutor)
        assert success is False
        assert tutor.whatsapp_usage_count == 500


def test_whatsapp_extra_credits_consumption(app):
    with app.app_context():
        tutor = User(
            username="extra_credits_tutor@test.com",
            password_hash="dummy",
            role="teacher",
            plan_type="pro_whatsapp",
            whatsapp_usage_count=500,  # Base quota already reached
            whatsapp_extra_credits=2,  # Has 2 extra credits purchased
            whatsapp_reset_at=datetime.datetime.now(datetime.UTC),
        )
        db.session.add(tutor)
        db.session.commit()

        status = get_user_whatsapp_status(tutor)
        assert status["remaining_base"] == 0
        assert status["extra_credits"] == 2
        assert status["total_remaining"] == 2
        assert status["can_send"] is True

        # Send 1 message: should deduct from extra_credits
        assert record_whatsapp_dispatch(tutor) is True
        assert tutor.whatsapp_extra_credits == 1
        assert tutor.whatsapp_usage_count == 501

        # Send 2nd message: consumes last extra credit
        assert record_whatsapp_dispatch(tutor) is True
        assert tutor.whatsapp_extra_credits == 0
        assert tutor.whatsapp_usage_count == 502

        # 3rd message: now completely exhausted
        assert record_whatsapp_dispatch(tutor) is False
        assert tutor.whatsapp_extra_credits == 0


def test_whatsapp_rolling_30_day_reset(app):
    with app.app_context():
        past_date = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(days=31)
        tutor = User(
            username="reset_tutor@test.com",
            password_hash="dummy",
            role="teacher",
            plan_type="pro_whatsapp",
            whatsapp_usage_count=450,
            whatsapp_extra_credits=100,
            whatsapp_reset_at=past_date,
        )
        db.session.add(tutor)
        db.session.commit()

        status = get_user_whatsapp_status(tutor)
        # Usage should have reset to 0, reset_at updated, extra credits preserved
        assert tutor.whatsapp_usage_count == 0
        assert status["usage_count"] == 0
        assert status["extra_credits"] == 100
        assert status["remaining_base"] == 500
        assert status["total_remaining"] == 600
        now_naive = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
        assert (now_naive - tutor.whatsapp_reset_at).total_seconds() < 10


def test_payment_verify_whatsapp_topup(client, app, monkeypatch):
    """A paid, server-created WhatsApp top-up order adds 1,000 extra credits."""
    import hashlib
    import hmac
    from unittest.mock import MagicMock
    from app.services.payment_service import payment_service

    secret = "mock_razorpay_secret_12345"
    monkeypatch.setitem(app.config, "RAZORPAY_KEY_ID", "rzp_test_mock")
    monkeypatch.setitem(app.config, "RAZORPAY_KEY_SECRET", secret)
    orders = {}

    def create(data):
        orders["order_wa_topup_1"] = {"id": "order_wa_topup_1", "amount": data["amount"],
                                      "currency": "INR", "notes": data["notes"]}
        return orders["order_wa_topup_1"]

    rzp = MagicMock()
    rzp.order.create = create
    rzp.order.fetch = lambda oid: orders[oid]
    monkeypatch.setattr(payment_service, "_cached_client", rzp)
    monkeypatch.setattr(payment_service, "_cached_keys", ("rzp_test_mock", secret))

    with app.app_context():
        tutor = User(
            username="topup_test_tutor@test.com",
            password_hash="dummy",
            role="teacher",
            plan_type="pro_whatsapp",
            whatsapp_extra_credits=0,
        )
        db.session.add(tutor)
        db.session.commit()
        tutor_id = tutor.id

        with client.session_transaction() as sess:
            sess["_user_id"] = str(tutor_id)
            sess["_fresh"] = True

        created = client.post("/payment/api/create-order", json={
            "notes": {"payment_type": "whatsapp_topup", "whatsapp_credits": 1000},
        })
        assert created.get_json()["amount"] == 24900
        order_id = created.get_json()["order_id"]
        payment_id = "pay_wa_topup_2"
        msg = f"{order_id}|{payment_id}".encode("utf-8")
        sig = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()

        resp = client.post(
            "/payment/verify-payment",
            json={
                "razorpay_order_id": order_id,
                "razorpay_payment_id": payment_id,
                "razorpay_signature": sig,
            },
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["status"] == "success"

        # Check DB that credits were added
        updated_tutor = db.session.get(User, tutor_id)
        assert updated_tutor.whatsapp_extra_credits == 1000


def test_attendance_absent_alert_fallback_to_email(client, app, monkeypatch):
    from unittest.mock import MagicMock
    from app.models.course import CourseClass, Batch
    from app.models.student import StudentProfile
    from app.models.attendance import ClassSession

    email_mock = MagicMock(return_value=True)
    monkeypatch.setattr("app.helpers.send_smart_email", email_mock)

    with app.app_context():
        # Tutor on Pro Lite (0 WhatsApp quota)
        tutor = User(
            username="lite_tutor_email_fb@test.com",
            password_hash="dummy",
            role="teacher",
            plan_type="pro_lite",
            is_verified=True,
        )
        parent = User(
            username="parent_fallback@test.com",
            password_hash="dummy",
            role="student",
            is_verified=True,
        )
        db.session.add_all([tutor, parent])
        db.session.commit()

        course = CourseClass(user_id=tutor.id, subject="Physics", grade_level=12)
        db.session.add(course)
        db.session.commit()

        batch = Batch(course_class_id=course.id, name="Batch A")
        db.session.add(batch)
        db.session.commit()

        student = StudentProfile(
            name="Rahul Sharma",
            batch_id=batch.id,
            parent_id=parent.id,
            parent_phone="9876543210",
            family_access_code="FAM123FB",
            account_status="active",
        )
        db.session.add(student)
        db.session.commit()

        cs = ClassSession(batch_id=batch.id, date=datetime.date.today())
        db.session.add(cs)
        db.session.commit()

        session_id = cs.id
        tutor_id = tutor.id

    with client.session_transaction() as sess:
        sess['_user_id'] = str(tutor_id)

    # Post attendance leaving student un-checked (absent)
    resp = client.post(
        f"/session/{session_id}/attendance",
        data={
            "portion": "Kinematics",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200

    # Verify email fallback was called for parent
    assert email_mock.called
    call_kwargs = email_mock.call_args[1]
    assert call_kwargs["recipient_email"] == "parent_fallback@test.com"
    assert call_kwargs["template_name"] == "absent_alert"
    assert call_kwargs["student_name"] == "Rahul Sharma"

