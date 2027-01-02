"""Tests for paths that had none (audit point 20): institute join request
approve/reject, deleting a class, 'delete my account', the student data
purge, and subscription create/verify."""
import pytest
import datetime
from unittest.mock import patch

from app.models import InstituteJoinRequest, InstituteTeacher
from app.models.assessment import Exam, Score
from app.models.course import Batch, CourseClass
from app.models.student import StudentProfile
from app.models.user import User
from app.services import InstituteService


def _user(db, name, **kw):
    kw.setdefault("role", "teacher")
    u = User(username=name, password_hash="x", is_verified=True, is_approved=True, **kw)
    db.session.add(u)
    db.session.commit()
    return u


def _login(client, user_id):
    from flask import g
    g.pop("_login_user", None)
    with client.session_transaction() as s:
        s.clear()
        s["_user_id"] = str(user_id)


# ── institute join requests ───────────────────────────────────────────────

def _institute_with_request(db):
    admin = _user(db, "jr_admin@test.com")
    inst = InstituteService.create_institute("JR Inst", admin.id)
    teacher = _user(db, "jr_teacher@test.com")
    req = InstituteJoinRequest(institute_id=inst.id, user_id=teacher.id, status="pending")
    db.session.add(req)
    db.session.commit()
    return admin.id, inst.id, teacher.id, req.id


@pytest.mark.usefixtures("institutes_on")
def test_join_request_approve(client, db):
    admin_id, inst_id, teacher_id, req_id = _institute_with_request(db)
    _login(client, admin_id)
    resp = client.post(f"/institute/requests/{req_id}/approve")
    assert resp.status_code == 302
    db.session.expire_all()
    assert db.session.get(InstituteJoinRequest, req_id).status == "approved"
    assert InstituteTeacher.query.filter_by(institute_id=inst_id, user_id=teacher_id).count() == 1
    assert db.session.get(User, teacher_id).primary_institute_id == inst_id
    # Approving twice does nothing more.
    client.post(f"/institute/requests/{req_id}/approve")
    assert InstituteTeacher.query.filter_by(institute_id=inst_id, user_id=teacher_id).count() == 1


@pytest.mark.usefixtures("institutes_on")
def test_join_request_reject(client, db):
    admin_id, inst_id, teacher_id, req_id = _institute_with_request(db)
    _login(client, admin_id)
    client.post(f"/institute/requests/{req_id}/reject")
    db.session.expire_all()
    assert db.session.get(InstituteJoinRequest, req_id).status == "rejected"
    assert InstituteTeacher.query.filter_by(user_id=teacher_id).count() == 0


def test_other_institute_admin_cannot_decide(client, db):
    _, _, teacher_id, req_id = _institute_with_request(db)
    other = _user(db, "jr_other@test.com")
    InstituteService.create_institute("Other Inst", other.id)
    _login(client, other.id)
    client.post(f"/institute/requests/{req_id}/approve")
    db.session.expire_all()
    assert db.session.get(InstituteJoinRequest, req_id).status == "pending"


# ── deleting a class ──────────────────────────────────────────────────────

def _class(db, teacher):
    c = CourseClass(grade_level=9, subject="Physics", user_id=teacher.id)
    db.session.add(c)
    db.session.commit()
    return c


def test_teacher_deletes_own_class_only(client, db):
    owner = _user(db, "dc_owner@test.com")
    other = _user(db, "dc_other@test.com")
    mine, theirs = _class(db, owner), _class(db, other)
    mine_id, theirs_id = mine.id, theirs.id
    _login(client, owner.id)
    client.post(f"/teacher/class/delete/{mine_id}")
    client.post(f"/teacher/class/delete/{theirs_id}")
    db.session.expire_all()
    assert db.session.get(CourseClass, mine_id) is None
    assert db.session.get(CourseClass, theirs_id) is not None


# ── delete my account ─────────────────────────────────────────────────────

def test_delete_my_account(client, db):
    u = _user(db, "dm_user@test.com")
    _login(client, u.id)
    resp = client.post("/delete_my_account")
    assert resp.status_code == 302
    db.session.expire_all()
    assert db.session.get(User, u.id).account_status == "deleted"


def test_superadmin_cannot_self_delete(client, db):
    a = _user(db, "dm_admin@test.com", role="admin", is_superadmin=True)
    _login(client, a.id)
    client.post("/delete_my_account")
    db.session.expire_all()
    assert db.session.get(User, a.id).account_status != "deleted"


# ── student data purge ────────────────────────────────────────────────────

def _student_with_score(db, teacher, parent=None):
    c = _class(db, teacher)
    b = Batch(name="A", course_class_id=c.id)
    db.session.add(b)
    db.session.commit()
    sp = StudentProfile(name="Purge Me", batch_id=b.id, family_access_code=f"PG{c.id}",
                        parent_id=parent.id if parent else None)
    db.session.add(sp)
    db.session.commit()
    e = Exam(batch_id=b.id, name="T1", date=datetime.date(2026, 12, 1), total_marks=10)
    db.session.add(e)
    db.session.commit()
    db.session.add(Score(exam_id=e.id, student_id=sp.id, marks_obtained=5))
    db.session.commit()
    return sp.id


def test_purge_by_teacher_removes_student_and_scores(client, db):
    t = _user(db, "pg_teacher@test.com")
    sid = _student_with_score(db, t)
    _login(client, t.id)
    resp = client.post("/api/compliance/purge-student", json={"student_id": sid})
    assert resp.status_code == 200 and resp.get_json()["success"]
    db.session.expire_all()
    assert db.session.get(StudentProfile, sid) is None
    assert Score.query.filter_by(student_id=sid).count() == 0


def test_purge_refused_for_unrelated_teacher(client, db):
    t = _user(db, "pg_owner@test.com")
    stranger = _user(db, "pg_stranger@test.com")
    sid = _student_with_score(db, t)
    _login(client, stranger.id)
    resp = client.post("/api/compliance/purge-student", json={"student_id": sid})
    assert resp.status_code == 403
    assert db.session.get(StudentProfile, sid) is not None


def test_purge_by_parent(client, db):
    t = _user(db, "pg_t2@test.com")
    parent = _user(db, "pg_parent@test.com", role="parent")
    sid = _student_with_score(db, t, parent=parent)
    _login(client, parent.id)
    assert client.post("/api/compliance/purge-student", json={"student_id": sid}).status_code == 200


# ── subscription create / verify ──────────────────────────────────────────

def test_create_subscription(client, db):
    t = _user(db, "sub_create@test.com", is_trial=False)
    _login(client, t.id)
    with patch("blueprints.payment.payment_service.create_subscription",
               return_value={"id": "sub_TEST"}) as create:
        resp = client.post("/payment/api/create-subscription", json={"plan_type": "pro_lite"})
    assert resp.status_code == 200
    assert resp.get_json()["subscription_id"] == "sub_TEST"
    notes = create.call_args.kwargs["notes"]
    assert notes["user_id"] == t.id and notes["plan_type"] == "pro_lite"


def test_create_subscription_rejects_unknown_plan(client, db):
    t = _user(db, "sub_bad@test.com")
    _login(client, t.id)
    assert client.post("/payment/api/create-subscription", json={"plan_type": "gold"}).status_code == 400


def test_verify_subscription_bad_signature(client, db):
    t = _user(db, "sub_sig@test.com", plan_type="starter")
    _login(client, t.id)
    with patch("blueprints.payment.payment_service.verify_subscription_signature", return_value=False):
        resp = client.post("/payment/verify_subscription", json={
            "razorpay_payment_id": "pay_1", "razorpay_subscription_id": "sub_1",
            "razorpay_signature": "bad"})
    assert resp.status_code == 400
    db.session.expire_all()
    assert db.session.get(User, t.id).plan_type == "starter"


def test_verify_subscription_activates_plan_and_records_period(client, db):
    t = _user(db, "sub_ok@test.com", plan_type="starter")
    _login(client, t.id)
    end = int((datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=30)).timestamp())

    class _Sub:
        @staticmethod
        def fetch(_id):
            return {"id": "sub_1", "status": "active", "current_end": end,
                    "notes": {"plan_type": "pro_lite", "user_id": str(t.id)}}

    from unittest.mock import PropertyMock
    from blueprints.payment import payment_service
    fake_client = type("C", (), {"subscription": _Sub})()
    with patch("blueprints.payment.payment_service.verify_subscription_signature", return_value=True), \
         patch.object(type(payment_service), "client", new_callable=PropertyMock, return_value=fake_client), \
         patch("blueprints.payment._fire_plan_purchase_event_webhook"):
        resp = client.post("/payment/verify_subscription", json={
            "razorpay_payment_id": "pay_1", "razorpay_subscription_id": "sub_1",
            "razorpay_signature": "good"})
    assert resp.status_code == 200, resp.get_json()
    db.session.expire_all()
    u = db.session.get(User, t.id)
    assert u.plan_type == "pro_lite"
    assert u.paid_until is not None


# ── Razorpay webhook ──────────────────────────────────────────────────────

def _post_webhook(client, monkeypatch, body, secret="whsec_t", sign=True):
    import hashlib
    import hmac
    import json
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", secret)
    raw = json.dumps(body).encode()
    sig = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest() if sign else "forged"
    return client.post("/payment/razorpay-webhook", data=raw,
                       headers={"X-Razorpay-Signature": sig, "Content-Type": "application/json"})


def test_webhook_rejects_bad_signature(client, monkeypatch):
    with patch("blueprints.payment.fulfill_order") as fulfil:
        resp = _post_webhook(client, monkeypatch, {"event": "payment.captured"}, sign=False)
    assert resp.status_code == 400
    fulfil.assert_not_called()


def test_webhook_payment_captured_fulfils_once_per_call(client, monkeypatch):
    body = {"event": "payment.captured",
            "payload": {"payment": {"entity": {"id": "pay_9", "order_id": "order_9"}}}}
    with patch("blueprints.payment.fulfill_order") as fulfil:
        resp = _post_webhook(client, monkeypatch, body)
    assert resp.status_code == 200
    fulfil.assert_called_once_with("order_9", "pay_9")


def test_webhook_ignores_unknown_events(client, monkeypatch):
    with patch("blueprints.payment.fulfill_order") as fulfil:
        resp = _post_webhook(client, monkeypatch, {"event": "refund.created"})
    assert resp.status_code == 200
    fulfil.assert_not_called()
