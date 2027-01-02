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
    # Orders "stored at Razorpay": fetch() returns exactly what the server created.
    mock_client.orders = {}

    def fake_create_order(data):
        order = {
            "id": f"order_mock_{int(data.get('amount', 50000))}_{len(mock_client.orders)}",
            "amount": data.get("amount", 50000),
            "currency": data.get("currency", "INR"),
            "receipt": data.get("receipt", "rcpt_mock"),
            "status": "created",
            "notes": data.get("notes", {})
        }
        mock_client.orders[order["id"]] = order
        return order

    mock_client.order.create = fake_create_order
    mock_client.order.fetch = lambda oid: mock_client.orders.get(oid, {"id": oid, "status": "paid", "notes": {}})
    mock_client.payment.fetch.side_effect = Exception("not mocked")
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


def _sig(app, order_id, payment_id):
    secret = app.config.get("RAZORPAY_KEY_SECRET", "test_secret")
    msg = f"{order_id}|{payment_id}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _make_teacher(app, username, **kw):
    from app.models.user import User
    from app.extensions import db
    with app.app_context():
        user = User(username=username, password_hash="testhash123", role="teacher",
                    plan_type="starter", is_verified=True, is_trial=False, **kw)  # free time over
        db.session.add(user)
        db.session.commit()
        return user.id


def _login(client, user_id):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user_id)


def test_plan_upgrade_order_requires_login(client):
    """SEC-C4: a plan order can't be created anonymously."""
    resp = client.post("/api/create-order", json={
        "amount": 59900,
        "notes": {"payment_type": "plan_upgrade", "plan_type": "pro_lite", "user_id": 999},
    })
    assert resp.status_code == 401


def test_plan_upgrade_order_uses_server_price(client, app, mock_razorpay_client):
    """SEC-C4: the browser's amount and user_id are ignored; the plan's real price is charged."""
    uid = _make_teacher(app, "price_teacher@example.com")
    _login(client, uid)
    resp = client.post("/api/create-order", json={
        "amount": 100,
        "currency": "INR",
        "notes": {"payment_type": "plan_upgrade", "plan_type": "pro_whatsapp",
                  "billing_cycle": "monthly", "user_id": 999},
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["amount"] == 99900
    order = mock_razorpay_client.orders[data["order_id"]]
    assert order["notes"]["user_id"] == str(uid)
    assert order["notes"]["plan_type"] == "pro_whatsapp"


def test_verify_payment_activates_plan_and_credits(client, app, mock_razorpay_client):
    """A real plan order activates the plan, once."""
    from app.models.user import User
    from app.extensions import db

    uid = _make_teacher(app, "teacher_upgrade_test@example.com", ai_credits=10)
    _login(client, uid)
    created = client.post("/api/create-order", json={
        "notes": {"payment_type": "plan_upgrade", "plan_type": "pro_whatsapp", "billing_cycle": "monthly"},
    }).get_json()
    order_id = created["order_id"]
    payment_id = "pay_plan_upgrade_test_2"

    resp = client.post("/api/verify-payment", json={
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": _sig(app, order_id, payment_id),
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "success"
    assert data.get("redirect") == "/dashboard"

    with app.app_context():
        updated_user = db.session.get(User, uid)
        assert updated_user.plan_type == "pro_whatsapp"
        assert updated_user.ai_credits == 300
        assert updated_user.is_trial is False
        assert updated_user.account_status == "active"
        assert updated_user.trial_ends_at is not None


def test_verify_ignores_notes_sent_by_browser(client, app, mock_razorpay_client):
    """SEC-C4: a cheap 'standard' order plus forged notes grants nothing."""
    from app.models.user import User
    from app.extensions import db

    uid = _make_teacher(app, "forger@example.com", ai_credits=0)
    created = client.post("/api/create-order", json={"amount": 100}).get_json()
    order_id = created["order_id"]
    payment_id = "pay_forged_1"
    resp = client.post("/api/verify-payment", json={
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": _sig(app, order_id, payment_id),
        "notes": {"payment_type": "plan_upgrade", "plan_type": "center", "user_id": uid},
    })
    assert resp.status_code == 200
    with app.app_context():
        user = db.session.get(User, uid)
        assert user.plan_type == "starter"
        assert (user.ai_credits or 0) == 0


def test_verify_payment_ai_credits_topup_once(client, app, mock_razorpay_client):
    """An AI credit pack adds its credits once, even if the receipt is replayed."""
    from app.models.user import User
    from app.extensions import db

    uid = _make_teacher(app, "teacher_topup_test@example.com", ai_credits=25)
    _login(client, uid)
    created = client.post("/api/create-order", json={
        "notes": {"payment_type": "ai_credits_topup", "credits": 1000000},
    }).get_json()
    assert created["amount"] == 14900  # 100 credits for Rs 149 (Dec 24 decision)
    order_id = created["order_id"]
    payment_id = "pay_topup_test_2"
    body = {
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": _sig(app, order_id, payment_id),
    }
    assert client.post("/api/verify-payment", json=body).get_json()["status"] == "success"
    assert client.post("/api/verify-payment", json=body).get_json()["status"] == "success"

    with app.app_context():
        assert db.session.get(User, uid).ai_credits == 125
