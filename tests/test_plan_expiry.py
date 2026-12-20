"""Paid plans end with the paid period (audit point 10)."""
import datetime
import hashlib
import hmac
import json

from app.models.user import User
from services import plan_expiry


def _now():
    return datetime.datetime.now(datetime.UTC).replace(tzinfo=None)


def _teacher(db, name, plan="pro_lite", paid_until=None, **kw):
    u = User(username=name, password_hash="x", role="teacher", plan_type=plan,
             paid_until=paid_until, is_trial=False, **kw)
    db.session.add(u)
    db.session.commit()
    return u


def test_expired_plan_moves_to_starter(app, db):
    gone = _teacher(db, "pe_gone@test.com", paid_until=_now() - datetime.timedelta(days=3))
    soon = _teacher(db, "pe_soon@test.com", paid_until=_now() + datetime.timedelta(days=2))
    fine = _teacher(db, "pe_fine@test.com", paid_until=_now() + datetime.timedelta(days=20))
    never = _teacher(db, "pe_never@test.com", paid_until=None)

    result = plan_expiry.run_plan_expiry()
    assert [d["user_id"] for d in result["downgraded"]] == [gone.id]
    assert [w["user_id"] for w in result["warned"]] == [soon.id]
    assert db.session.get(User, gone.id).plan_type == "starter"
    for u in (soon, fine, never):
        assert db.session.get(User, u.id).plan_type == "pro_lite"

    # The warning goes out once per period end.
    assert plan_expiry.run_plan_expiry()["warned"] == []


def test_dry_run_changes_nothing(app, db):
    gone = _teacher(db, "pe_dry@test.com", paid_until=_now() - datetime.timedelta(days=3))
    result = plan_expiry.run_plan_expiry(dry_run=True)
    assert result["downgraded"][0]["user_id"] == gone.id
    assert db.session.get(User, gone.id).plan_type == "pro_lite"


def test_running_one_time_purchase_is_not_downgraded(app, db):
    # A referral gave paid_until = 30 days ago, but an annual one-time
    # purchase (kept in trial_ends_at) still runs.
    u = _teacher(db, "pe_annual@test.com", paid_until=_now() - datetime.timedelta(days=5),
                 trial_ends_at=_now() + datetime.timedelta(days=200))
    plan_expiry.run_plan_expiry()
    assert db.session.get(User, u.id).plan_type == "pro_lite"


def test_paid_period_only_moves_forward(app, db):
    later = _now() + datetime.timedelta(days=60)
    u = _teacher(db, "pe_fwd@test.com", paid_until=later)
    plan_expiry.record_paid_period(u, days=30)
    assert u.paid_until == later


def _signed(client, monkeypatch, body):
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "whsec_test")
    raw = json.dumps(body).encode()
    sig = hmac.new(b"whsec_test", raw, hashlib.sha256).hexdigest()
    return client.post("/payment/razorpay-webhook", data=raw,
                       headers={"X-Razorpay-Signature": sig, "Content-Type": "application/json"})


def test_webhook_charge_then_cancel(client, db, monkeypatch):
    u = _teacher(db, "pe_hook@test.com", plan="starter")
    end = int((_now() + datetime.timedelta(days=30)).replace(tzinfo=datetime.UTC).timestamp())
    entity = {"id": "sub_1", "current_end": end, "notes": {"user_id": str(u.id), "plan_type": "pro_lite"}}
    resp = _signed(client, monkeypatch, {"event": "subscription.charged",
                                         "payload": {"subscription": {"entity": entity}}})
    assert resp.status_code == 200
    db.session.expire_all()
    u = db.session.get(User, u.id)
    assert u.plan_type == "pro_lite"
    assert abs((u.paid_until - _now()).days - 30) <= 1

    cancel_end = int((_now() + datetime.timedelta(days=10)).replace(tzinfo=datetime.UTC).timestamp())
    entity = dict(entity, current_end=cancel_end)
    _signed(client, monkeypatch, {"event": "subscription.cancelled",
                                  "payload": {"subscription": {"entity": entity}}})
    db.session.expire_all()
    u = db.session.get(User, u.id)
    assert u.plan_type == "pro_lite"  # still paid for 10 more days
    assert abs((u.paid_until - _now()).days - 10) <= 1


def test_n8n_endpoint(client, db, monkeypatch):
    monkeypatch.setenv("N8N_INTERNAL_SECRET", "tok")
    _teacher(db, "pe_n8n@test.com", paid_until=_now() - datetime.timedelta(days=3))
    resp = client.post("/api/n8n/plan-expiry?dry_run=1", headers={"X-N8N-Internal-Token": "tok"})
    assert resp.status_code == 200
    assert len(resp.get_json()["downgraded"]) == 1
