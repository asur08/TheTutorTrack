"""
Automated tests for Razorpay Standard Web Checkout Integration.
Tests order creation, signature verification, error handling, and checkout page.
"""
import hashlib
import hmac
import pytest
from unittest.mock import MagicMock
import razorpay.errors


@pytest.fixture(autouse=True)
def mock_razorpay_client(monkeypatch, app):
    """Hermetic Razorpay client mock so automated tests don't fail when sandbox keys rotate."""
    from app.services.payment_service import payment_service

    dummy_key = "rzp_test_mockkeyid123"
    dummy_secret = "mock_razorpay_secret_12345"
    monkeypatch.setenv("RAZORPAY_KEY_ID", dummy_key)
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", dummy_secret)
    monkeypatch.setitem(app.config, "RAZORPAY_KEY_ID", dummy_key)
    monkeypatch.setitem(app.config, "RAZORPAY_KEY_SECRET", dummy_secret)

    mock_client = MagicMock()

    def fake_create_order(data):
        return {
            "id": f"order_mock_{int(data.get('amount', 50000))}",
            "amount": data.get("amount", 50000),
            "currency": data.get("currency", "INR"),
            "receipt": data.get("receipt", "rcpt_mock"),
            "status": "created",
            "notes": data.get("notes", {})
        }

    mock_client.order.create = fake_create_order
    mock_client.order.fetch = lambda oid: {"id": oid, "status": "paid", "notes": {}}
    monkeypatch.setattr(payment_service, "_cached_client", mock_client)
    monkeypatch.setattr(payment_service, "_cached_keys", (dummy_key, dummy_secret))
    yield mock_client


def test_create_order_missing_amount(client):
    """POST /api/create-order with missing amount returns 400 Bad Request."""
    resp = client.post("/api/create-order", json={})
    assert resp.status_code == 400
    data = resp.get_json()
    assert "error" in data
    assert "Amount is required" in data["error"]


def test_create_order_below_minimum_amount(client):
    """POST /api/create-order with amount < 100 paise returns 400."""
    resp = client.post("/api/create-order", json={"amount": 99})
    assert resp.status_code == 400
    data = resp.get_json()
    assert "error" in data
    assert "at least 100 paise" in data["error"]


def test_create_order_invalid_amount_type(client):
    """POST /api/create-order with non-numeric amount returns 400."""
    resp = client.post("/api/create-order", json={"amount": "invalid_num"})
    assert resp.status_code == 400
    data = resp.get_json()
    assert "error" in data
    assert "must be an integer" in data["error"]


def test_create_order_success(client):
    """POST /api/create-order creates an order and returns order_id, amount, currency."""
    resp = client.post("/api/create-order", json={"amount": 50000, "currency": "INR"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert "order_id" in data
    assert data["order_id"].startswith("order_")
    assert data["amount"] == 50000
    assert data["currency"] == "INR"
    assert "key_id" in data


def test_create_order_razorpay_auth_failure(client, monkeypatch):
    """Simulate Razorpay API authentication failure (returns 401)."""
    from app.services.payment_service import payment_service

    def mock_create(*args, **kwargs):
        raise razorpay.errors.BadRequestError("Authentication failed")

    mock_client = MagicMock()
    mock_client.order.create = mock_create
    monkeypatch.setattr(payment_service, "_cached_client", mock_client)
    monkeypatch.setattr(payment_service, "_cached_keys", (payment_service.key_id, payment_service.key_secret))

    resp = client.post("/api/create-order", json={"amount": 50000})
    assert resp.status_code == 401
    data = resp.get_json()
    assert "authentication failed" in data["error"].lower()


def test_create_order_razorpay_server_error(client, monkeypatch):
    """Simulate Razorpay API 500 ServerError (returns 500)."""
    from app.services.payment_service import payment_service

    def mock_create(*args, **kwargs):
        raise razorpay.errors.ServerError("Gateway Timeout")

    mock_client = MagicMock()
    mock_client.order.create = mock_create
    monkeypatch.setattr(payment_service, "_cached_client", mock_client)
    monkeypatch.setattr(payment_service, "_cached_keys", (payment_service.key_id, payment_service.key_secret))

    resp = client.post("/api/create-order", json={"amount": 50000})
    assert resp.status_code == 500
    data = resp.get_json()
    assert "server error" in data["error"].lower()


def test_verify_payment_missing_fields(client):
    """POST /api/verify-payment with missing fields returns 400."""
    resp = client.post("/api/verify-payment", json={"order_id": "order_123"})
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["status"] == "failure"
    assert "Missing required fields" in data["error"]


def test_verify_payment_invalid_signature(client, app):
    """POST /api/verify-payment with mismatched signature returns 400 failure."""
    resp = client.post("/api/verify-payment", json={
        "razorpay_order_id": "order_test_123",
        "razorpay_payment_id": "pay_test_456",
        "razorpay_signature": "0000000000000000000000000000000000000000000000000000000000000000"
    })
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["status"] == "failure"
    assert "Signature mismatch" in data["error"]


def test_verify_payment_valid_signature(client, app):
    """POST /api/verify-payment with mathematically valid HMAC-SHA256 signature returns 200 success."""
    order_id = "order_test_valid_999"
    payment_id = "pay_test_valid_888"
    secret = app.config.get("RAZORPAY_KEY_SECRET", "test_secret")

    msg = f"{order_id}|{payment_id}".encode("utf-8")
    valid_signature = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()

    resp = client.post("/api/verify-payment", json={
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": valid_signature
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "success"
    assert data["order_id"] == order_id
    assert data["payment_id"] == payment_id


def test_checkout_page_renders_with_razorpay_sdk(client):
    """GET /payment/checkout renders the checkout UI and includes Razorpay script."""
    resp = client.get("/payment/checkout")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "https://checkout.razorpay.com/v1/checkout.js" in html
    assert "rzp-button" in html
    assert "Pay ₹" in html
    assert "Powered by Razorpay" in html


def test_payment_blueprint_aliases(client, app):
    """Verify that both /payment/api/create-order and /payment/verify-payment work as aliases."""
    resp = client.post("/payment/api/create-order", json={"amount": 25000})
    assert resp.status_code == 200
    order_id = resp.get_json()["order_id"]

    payment_id = "pay_alias_test"
    secret = app.config.get("RAZORPAY_KEY_SECRET")
    msg = f"{order_id}|{payment_id}".encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()

    verify_resp = client.post("/payment/verify-payment", json={
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": sig
    })
    assert verify_resp.status_code == 200
    assert verify_resp.get_json()["status"] == "success"


def test_create_order_and_verify_with_form_data(client, app):
    """Verify that create-order and verify-payment work with form-encoded POST data."""
    resp = client.post("/api/create-order", data={"amount": "30000", "currency": "INR"})
    assert resp.status_code == 200
    order_id = resp.get_json()["order_id"]

    payment_id = "pay_form_test_123"
    secret = app.config.get("RAZORPAY_KEY_SECRET", "test_secret")
    msg = f"{order_id}|{payment_id}".encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()

    verify_resp = client.post("/api/verify-payment", data={
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": sig
    })
    assert verify_resp.status_code == 200
    assert verify_resp.get_json()["status"] == "success"


def test_verify_payment_generic_keys(client, app):
    """Verify that POST /api/verify-payment accepts order_id, payment_id, signature keys."""
    order_id = "order_generic_keys_1"
    payment_id = "pay_generic_keys_2"
    secret = app.config.get("RAZORPAY_KEY_SECRET", "test_secret")
    msg = f"{order_id}|{payment_id}".encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()

    verify_resp = client.post("/api/verify-payment", json={
        "order_id": order_id,
        "payment_id": payment_id,
        "signature": sig
    })
    assert verify_resp.status_code == 200
    assert verify_resp.get_json()["status"] == "success"


def _login_new_teacher(client, app, username, **fields):
    from app.models.user import User
    from app.extensions import db

    with app.app_context():
        user = User(username=username, password_hash="testhash123", role="teacher",
                    is_verified=True, **fields)
        db.session.add(user)
        db.session.commit()
        user_id = user.id
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user_id)
        sess["_fresh"] = True
    return user_id


def test_plan_upgrade_order_creation(client, app):
    """POST /api/create-order with plan_upgrade prices the order on the server."""
    _login_new_teacher(client, app, "plan_order_test@example.com")
    resp = client.post("/api/create-order", json={
        "amount": 100,
        "currency": "INR",
        "notes": {
            "payment_type": "plan_upgrade",
            "plan_type": "pro_lite",
            "billing_cycle": "monthly",
        }
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["order_id"].startswith("order_")
    assert data["amount"] == 59900


def test_verify_payment_activates_plan_and_credits(client, app, mock_razorpay_client):
    """A paid, server-created plan_upgrade order activates the plan and replenishes AI credits."""
    from app.models.user import User
    from app.extensions import db

    user_id = _login_new_teacher(client, app, "teacher_upgrade_test@example.com",
                                 plan_type="starter", ai_credits=10, is_trial=True)

    created = {}
    real_create = mock_razorpay_client.order.create

    def remember(data):
        created.update(real_create(data))
        return created

    mock_razorpay_client.order.create = remember
    mock_razorpay_client.order.fetch = lambda oid: created

    order_id = client.post("/api/create-order", json={"notes": {
        "payment_type": "plan_upgrade", "plan_type": "pro_whatsapp", "billing_cycle": "monthly",
    }}).get_json()["order_id"]
    payment_id = "pay_plan_upgrade_test_2"
    secret = app.config.get("RAZORPAY_KEY_SECRET", "test_secret")
    msg = f"{order_id}|{payment_id}".encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()

    resp = client.post("/api/verify-payment", json={
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": sig,
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "success"
    assert data.get("redirect") == "/dashboard"

    with app.app_context():
        updated_user = db.session.get(User, user_id)
        assert updated_user.plan_type == "pro_whatsapp"
        assert updated_user.ai_credits == 300
        assert updated_user.is_trial is False
        assert updated_user.account_status == "active"
        assert updated_user.trial_ends_at is not None


def test_verify_payment_ignores_browser_supplied_notes(client, app):
    """Notes sent by the browser in the verify call must never grant anything."""
    from app.models.user import User
    from app.extensions import db

    user_id = _login_new_teacher(client, app, "teacher_topup_test@example.com",
                                 plan_type="starter", ai_credits=25)

    order_id = "order_topup_test_1"
    payment_id = "pay_topup_test_2"
    secret = app.config.get("RAZORPAY_KEY_SECRET", "test_secret")
    msg = f"{order_id}|{payment_id}".encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()

    resp = client.post("/api/verify-payment", json={
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": sig,
        "notes": {
            "payment_type": "ai_credits_topup",
            "user_id": user_id,
            "credits": 100
        }
    })
    assert resp.status_code == 200

    with app.app_context():
        updated_user = db.session.get(User, user_id)
        assert updated_user.ai_credits == 25


