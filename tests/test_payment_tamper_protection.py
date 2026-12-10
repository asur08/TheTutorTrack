"""Payments must be priced and described by the server, never by the browser.

Attack these tests guard against: a user edits the request in DevTools so
the order costs Rs 1 but says "enterprise plan" / "1,000,000 credits", pays
Rs 1, and the server grants whatever the order (or the verify request) claims.
"""
import hashlib
import hmac
import json

import pytest
from unittest.mock import MagicMock

from app.extensions import db
from app.models import Batch, CourseClass, FeeLedger, StudentProfile, User

KEY_ID = "rzp_test_tamper"
KEY_SECRET = "tamper_secret_123"
WEBHOOK_SECRET = "tamper_webhook_secret"


@pytest.fixture()
def razorpay(monkeypatch, app):
    """Fake Razorpay that remembers created orders, so fetch() returns them."""
    from app.services.payment_service import payment_service

    monkeypatch.setenv("RAZORPAY_KEY_ID", KEY_ID)
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", KEY_SECRET)
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", WEBHOOK_SECRET)
    monkeypatch.setitem(app.config, "RAZORPAY_KEY_ID", KEY_ID)
    monkeypatch.setitem(app.config, "RAZORPAY_KEY_SECRET", KEY_SECRET)

    orders = {}

    def create(data):
        oid = f"order_{len(orders) + 1}"
        orders[oid] = {"id": oid, "amount": data["amount"], "currency": "INR",
                       "status": "created",
                       # Razorpay hands notes back as text
                       "notes": {k: str(v) for k, v in (data.get("notes") or {}).items()}}
        return orders[oid]

    client = MagicMock()
    client.order.create = create
    client.order.fetch = lambda oid: orders[oid]
    monkeypatch.setattr(payment_service, "_cached_client", client)
    monkeypatch.setattr(payment_service, "_cached_keys", (KEY_ID, KEY_SECRET))
    return orders


def _sig(order_id, payment_id="pay_1"):
    return hmac.new(KEY_SECRET.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()


def _verify(client, order_id, url="/payment/verify-payment", **extra):
    body = {"razorpay_order_id": order_id, "razorpay_payment_id": "pay_1",
            "razorpay_signature": _sig(order_id)}
    body.update(extra)
    return client.post(url, json=body)


def _teacher(username="teacher@tamper.test", **kw):
    u = User(username=username, password_hash="x", role="teacher", is_verified=True,
             plan_type="starter", ai_credits=10, whatsapp_extra_credits=0, **kw)
    db.session.add(u)
    db.session.commit()
    return u


def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)
        sess["_fresh"] = True


# --------------------------------------------------------------------------
# Creating orders
# --------------------------------------------------------------------------

def test_plan_order_uses_server_price_not_browser_price(client, razorpay):
    t = _teacher()
    _login(client, t)
    resp = client.post("/api/create-order", json={
        "amount": 100,
        "notes": {"payment_type": "plan_upgrade", "plan_type": "pro_whatsapp", "billing_cycle": "monthly"},
    })
    assert resp.status_code == 200
    assert resp.get_json()["amount"] == 99900


def test_annual_plan_order_uses_server_annual_price(client, razorpay):
    t = _teacher()
    _login(client, t)
    resp = client.post("/api/create-order", json={
        "amount": 100,
        "notes": {"payment_type": "plan_upgrade", "plan_type": "center", "billing_cycle": "annual"},
    })
    assert resp.get_json()["amount"] == 4999900


def test_plan_order_requires_login(client, razorpay):
    t = _teacher()
    resp = client.post("/api/create-order", json={
        "amount": 59900,
        "notes": {"payment_type": "plan_upgrade", "plan_type": "pro_lite", "user_id": t.id},
    })
    assert resp.status_code == 401
    assert razorpay == {}


def test_order_ignores_browser_user_id_and_credit_amount(client, razorpay):
    me = _teacher("me@tamper.test")
    other = _teacher("other@tamper.test")
    _login(client, me)
    resp = client.post("/payment/api/create-order", json={
        "amount": 100,
        "notes": {"payment_type": "whatsapp_topup", "whatsapp_credits": 1000000, "user_id": other.id},
    })
    assert resp.status_code == 200
    order = razorpay[resp.get_json()["order_id"]]
    assert order["amount"] == 24900
    assert str(order["notes"]["user_id"]) == str(me.id)
    assert str(order["notes"]["whatsapp_credits"]) == "1000"


@pytest.mark.parametrize("payment_type", ["ai_credits_topup", "student_fee", "premium_insight", "made_up"])
def test_order_rejects_payment_types_not_sold_here(client, razorpay, payment_type):
    _login(client, _teacher())
    resp = client.post("/api/create-order", json={
        "amount": 100, "notes": {"payment_type": payment_type, "item_id": 1}})
    assert resp.status_code == 400
    assert razorpay == {}


@pytest.mark.parametrize("plan_type", ["starter", "enterprise", "not_a_plan"])
def test_order_rejects_free_custom_or_unknown_plans(client, razorpay, plan_type):
    _login(client, _teacher())
    resp = client.post("/api/create-order", json={
        "amount": 100, "notes": {"payment_type": "plan_upgrade", "plan_type": plan_type}})
    assert resp.status_code == 400


def test_plain_payment_order_grants_nothing(client, razorpay):
    """The generic 'pay an amount' checkout still works, but its order carries no fulfilment notes."""
    resp = client.post("/api/create-order", json={"amount": 50000})
    assert resp.status_code == 200
    order = razorpay[resp.get_json()["order_id"]]
    assert "payment_type" not in order["notes"]


# --------------------------------------------------------------------------
# Verifying payments
# --------------------------------------------------------------------------

def test_verify_ignores_notes_sent_by_browser(client, razorpay):
    """The exact Rs-1 attack: cheap order with no notes + forged notes in the verify call."""
    t = _teacher()
    _login(client, t)
    oid = client.post("/api/create-order", json={"amount": 100}).get_json()["order_id"]
    resp = _verify(client, oid, notes={"payment_type": "ai_credits_topup", "user_id": t.id, "credits": 1000000})
    assert resp.status_code == 200
    db.session.refresh(t)
    assert t.ai_credits == 10


def test_verify_refuses_orders_whose_notes_server_did_not_write(client, razorpay):
    """Orders made before this fix (browser-written notes) must not be fulfilled."""
    t = _teacher()
    razorpay["order_legacy"] = {"id": "order_legacy", "amount": 100, "currency": "INR", "notes": {
        "payment_type": "plan_upgrade", "plan_type": "center", "user_id": str(t.id)}}
    _verify(client, "order_legacy")
    db.session.refresh(t)
    assert t.plan_type == "starter"


def test_verify_refuses_notes_edited_after_signing(client, razorpay):
    t = _teacher()
    _login(client, t)
    oid = client.post("/api/create-order", json={
        "notes": {"payment_type": "whatsapp_topup"}}).get_json()["order_id"]
    razorpay[oid]["notes"]["whatsapp_credits"] = "1000000"
    _verify(client, oid)
    db.session.refresh(t)
    assert t.whatsapp_extra_credits == 0


def test_real_plan_purchase_still_activates_plan(client, razorpay):
    t = _teacher()
    _login(client, t)
    oid = client.post("/api/create-order", json={
        "notes": {"payment_type": "plan_upgrade", "plan_type": "pro_whatsapp", "billing_cycle": "monthly"},
    }).get_json()["order_id"]
    resp = _verify(client, oid, url="/api/verify-payment")
    assert resp.get_json().get("redirect") == "/dashboard"
    db.session.refresh(t)
    assert t.plan_type == "pro_whatsapp"
    assert t.is_trial is False


def test_real_whatsapp_topup_still_adds_credits(client, razorpay):
    t = _teacher()
    _login(client, t)
    oid = client.post("/payment/api/create-order", json={
        "amount": 24900, "notes": {"payment_type": "whatsapp_topup", "whatsapp_credits": 1000}}).get_json()["order_id"]
    _verify(client, oid)
    db.session.refresh(t)
    assert t.whatsapp_extra_credits == 1000


def _parent_with_fee():
    teacher = _teacher("fee_teacher@tamper.test")
    parent = User(username="parent@tamper.test", password_hash="x", role="parent", is_verified=True)
    db.session.add(parent)
    db.session.commit()
    course = CourseClass(grade_level=8, subject="Maths", user_id=teacher.id)
    db.session.add(course)
    db.session.commit()
    batch = Batch(name="B", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()
    child = StudentProfile(name="Kid", batch_id=batch.id, parent_id=parent.id,
                           family_access_code="FEEKID01", access_token="tok-fee")
    db.session.add(child)
    db.session.commit()
    ledger = FeeLedger(student_id=child.id, class_id=course.id, month_year="2026-12",
                       amount_due=1500, status="unpaid")
    db.session.add(ledger)
    db.session.commit()
    return parent, child, ledger


def test_server_created_fee_checkout_still_marks_fee_paid(client, razorpay):
    parent, child, ledger = _parent_with_fee()
    _login(client, parent)
    assert client.get(f"/payment/checkout/student_fee/{ledger.id}").status_code == 200
    (oid, order), = razorpay.items()
    assert order["amount"] == 150000
    resp = _verify(client, oid, url="/payment/verify")
    assert resp.get_json()["status"] == "success"
    db.session.refresh(ledger)
    assert ledger.status == "confirmed"


# --------------------------------------------------------------------------
# Razorpay webhook
# --------------------------------------------------------------------------

def _webhook(client, order_id):
    payload = json.dumps({"event": "order.paid", "payload": {
        "order": {"entity": {"id": order_id}}, "payment": {"entity": {"id": "pay_wh"}}}}).encode()
    sig = hmac.new(WEBHOOK_SECRET.encode(), payload, hashlib.sha256).hexdigest()
    return client.post("/payment/razorpay-webhook", data=payload,
                       headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig})


def test_webhook_refuses_orders_whose_notes_server_did_not_write(client, razorpay):
    t = _teacher()
    razorpay["order_legacy"] = {"id": "order_legacy", "amount": 100, "currency": "INR", "notes": {
        "payment_type": "whatsapp_topup", "whatsapp_credits": "1000000", "user_id": str(t.id)}}
    assert _webhook(client, "order_legacy").status_code == 200
    db.session.refresh(t)
    assert t.whatsapp_extra_credits == 0


def test_webhook_fulfils_server_created_order(client, razorpay):
    t = _teacher()
    _login(client, t)
    oid = client.post("/api/create-order", json={
        "notes": {"payment_type": "whatsapp_topup"}}).get_json()["order_id"]
    _webhook(client, oid)
    db.session.refresh(t)
    assert t.whatsapp_extra_credits == 1000
