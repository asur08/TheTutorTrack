"""Tests for Phase 3: Institute blueprint and routing views."""

from werkzeug.security import generate_password_hash

from app.models import InstituteTeacher, InstituteInvitation, User
from app.services import InstituteService

import pytest

pytestmark = pytest.mark.usefixtures("institutes_on")


def _make_user(db, username, primary_institute_id=None, institute_admin_of=None):
    user = User(
        username=username,
        password_hash=generate_password_hash("test-pass"),
        role="teacher",
        primary_institute_id=primary_institute_id,
        institute_admin_of=institute_admin_of,
        plan_type="starter",
        is_verified=True,
        is_approved=True,
    )
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)


def test_unauthenticated_redirect(client):
    """Verify that unauthenticated users are redirected to login."""
    resp = client.get("/institute/dashboard")
    assert resp.status_code == 302
    assert "login" in resp.headers["Location"]


def test_non_admin_forbidden(client, db):
    """Verify that teachers without admin permissions receive Forbidden (403 or redirect)."""
    admin = _make_user(db, "admin_user")
    inst = InstituteService.create_institute("Test Inst", admin.id)

    non_admin = _make_user(db, "non_admin_user", primary_institute_id=inst.id)

    _login(client, non_admin)
    resp = client.get("/institute/dashboard")
    assert resp.status_code == 302
    assert "teacher/dashboard" in resp.headers["Location"]


def test_dashboard_success(client, db):
    """Verify that institute admin can access the dashboard."""
    admin = _make_user(db, "dashboard_admin")
    InstituteService.create_institute("Super Institute", admin.id)

    _login(client, admin)
    resp = client.get("/institute/dashboard")
    assert resp.status_code == 200
    assert b"Super Institute" in resp.data
    assert b"Overview" in resp.data


def test_teachers_view_and_invite(client, db):
    """Verify listing teachers and sending an invitation works."""
    admin = _make_user(db, "invite_admin")
    inst = InstituteService.create_institute("Invite Inst", admin.id)

    _login(client, admin)

    # Check initial list
    resp = client.get("/institute/teachers")
    assert resp.status_code == 200
    assert b"invite_admin" in resp.data

    # POST Invite
    resp_invite = client.post("/institute/invite", data={
        "email": "tutor@test.com",
        "role": "instructor"
    })
    assert resp_invite.status_code == 302
    assert "teachers" in resp_invite.headers["Location"]

    # Check invitation is created
    inv = InstituteInvitation.query.filter_by(institute_id=inst.id, email="tutor@test.com").first()
    assert inv is not None
    assert inv.role == "instructor"


def test_remove_teacher(client, db):
    """Verify removing a teacher from the institute."""
    admin = _make_user(db, "remove_admin")
    inst = InstituteService.create_institute("Remove Inst", admin.id)

    teacher = _make_user(db, "remove_tutor", primary_institute_id=inst.id)
    membership = InstituteTeacher(institute_id=inst.id, user_id=teacher.id, role="instructor")
    db.session.add(membership)
    db.session.commit()

    _login(client, admin)

    # Remove tutor
    resp_remove = client.post(f"/institute/remove/{teacher.id}")
    assert resp_remove.status_code == 302
    assert "teachers" in resp_remove.headers["Location"]

    # Verify membership deleted
    memb = InstituteTeacher.query.filter_by(institute_id=inst.id, user_id=teacher.id).first()
    assert memb is None


def test_join_invitation_flow_unauth(client, db):
    """Verify accepting an invitation link while unauthenticated."""
    admin = _make_user(db, "join_admin")
    inst = InstituteService.create_institute("Join Inst", admin.id)
    inv = InstituteService.invite_teacher(inst.id, "joiner@test.com", "instructor", admin.id)

    # Unauthenticated user joining should redirect to signup
    resp_unauth = client.get(f"/institute/join/{inv.token}")
    assert resp_unauth.status_code == 302
    assert "signup" in resp_unauth.headers["Location"]
    assert f"token={inv.token}" in resp_unauth.headers["Location"]


def test_join_invitation_flow_auth(client, db):
    """Verify accepting an invitation link while authenticated."""
    admin = _make_user(db, "join_admin_auth")
    inst = InstituteService.create_institute("Join Inst Auth", admin.id)
    inv = InstituteService.invite_teacher(inst.id, "joiner_auth@test.com", "instructor", admin.id)

    # Authenticated user joining
    joiner = _make_user(db, "joiner_auth@test.com")
    _login(client, joiner)
    assert client.get(f"/institute/join/{inv.token}").status_code == 200  # asks first
    resp_auth = client.post(f"/institute/join/{inv.token}")
    assert resp_auth.status_code == 302
    assert "teacher/dashboard" in resp_auth.headers["Location"]

    # Verify membership is active
    db.session.refresh(joiner)
    assert joiner.primary_institute_id == inst.id
    memb = InstituteTeacher.query.filter_by(institute_id=inst.id, user_id=joiner.id).first()
    assert memb is not None
    assert memb.role == "instructor"


def test_settings_update(client, db):
    """Verify updating institute settings."""
    admin = _make_user(db, "settings_admin")
    inst = InstituteService.create_institute("Settings Inst", admin.id)

    _login(client, admin)

    # GET settings page
    resp_get = client.get("/institute/settings")
    assert resp_get.status_code == 200
    assert b"Settings Inst" in resp_get.data

    # POST settings update
    resp_post = client.post("/institute/settings", data={
        "name": "Updated Settings Inst",
        "address": "456 Oak Rd",
        "logo_url": "http://example.com/updated_logo.png"
    })
    assert resp_post.status_code == 302
    assert "settings" in resp_post.headers["Location"]

    # Verify DB update
    db.session.refresh(inst)
    assert inst.name == "Updated Settings Inst"
    assert inst.address == "456 Oak Rd"
    assert inst.logo_url == "http://example.com/updated_logo.png"


def test_billing_and_analytics_views(client, db):
    """Verify billing and analytics views load correctly."""
    admin = _make_user(db, "billing_admin")
    InstituteService.create_institute("Billing Inst", admin.id)

    _login(client, admin)

    # Billing
    resp_bill = client.get("/institute/billing")
    assert resp_bill.status_code == 200
    assert b"Plan Quotas" in resp_bill.data

    # Analytics
    resp_analy = client.get("/institute/analytics")
    assert resp_analy.status_code == 200
    assert b"Exam Average" in resp_analy.data
