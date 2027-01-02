"""Automated tests for trial re-eligibility policy and institute creation access control."""

import pytest
import datetime
from werkzeug.security import generate_password_hash
from app.models.user import User


def test_user_trial_eligibility_property(db):
    """Test User.is_trial_eligible logic across different user lifecycles."""
    # 1. Paid subscriber (is_trial = False) -> Never eligible for a trial
    paid_user = User(
        username="paid_teacher@test.com",
        role="teacher",
        is_trial=False,
        plan_type="pro_whatsapp",
    )
    assert paid_user.is_trial_eligible is False

    # 2. User with an expired trial (trial_started_at & trial_ends_at in past) -> Ineligible
    now = datetime.datetime.utcnow()
    expired_user = User(
        username="expired_teacher@test.com",
        role="teacher",
        is_trial=True,
        trial_started_at=now - datetime.timedelta(days=35),
        trial_ends_at=now - datetime.timedelta(days=5),
        plan_type="pro_lite",
    )
    assert expired_user.is_trial_eligible is False

    # 3. Still in the free period -> may use any plan free until that same date
    active_trial_user = User(
        username="active_trial_teacher@test.com",
        role="teacher",
        is_trial=True,
        trial_started_at=now - datetime.timedelta(days=10),
        trial_ends_at=now + datetime.timedelta(days=20),
        plan_type="pro_lite",
    )
    assert active_trial_user.is_trial_eligible is True

    # 4. Brand new user who has never consumed or started a trial -> Eligible
    fresh_user = User(
        username="fresh_teacher@test.com",
        role="teacher",
        is_trial=True,
        trial_started_at=None,
        trial_ends_at=None,
        plan_type="starter",
    )
    assert fresh_user.is_trial_eligible is True


def test_app_pricing_shows_subscribe_once_the_free_time_is_over(client, db):
    """Verify /app/pricing shows 'Subscribe to [Plan]' and no free buttons once the free time is over."""
    user = User.query.filter_by(username="trial_test_user@test.com").first()
    now = datetime.datetime.utcnow()
    if not user:
        user = User(
            username="trial_test_user@test.com",
            password_hash=generate_password_hash("pass1234"),
            role="teacher",
            is_verified=True,
            is_approved=True,
            has_completed_profile_onboarding=True,
            plan_type="pro_lite",
            is_trial=True,
            trial_started_at=now - datetime.timedelta(days=40),
            trial_ends_at=now - datetime.timedelta(days=10),
        )
        db.session.add(user)
        db.session.commit()

    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)

    resp = client.get("/app/pricing")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    # Must NOT offer to start a 30-day free trial
    assert "Start 30-Day Free Trial" not in html and "Use Pro WhatsApp free" not in html

    # Must show direct subscription / upgrade buttons
    assert "Subscribe to Pro WhatsApp" in html
    assert "Subscribe to Coaching Center" not in html  # institutes are hidden
    assert "Current Plan" in html


@pytest.mark.usefixtures("institutes_on")
def test_teacher_sidebar_removes_create_institute(client, db):
    """Verify that the teacher sidebar does NOT display 'Create Institute', but keeps 'Join Institute'."""
    user = User.query.filter_by(username="sidebar_teacher@test.com").first()
    if not user:
        user = User(
            username="sidebar_teacher@test.com",
            password_hash=generate_password_hash("pass1234"),
            role="teacher",
            is_verified=True,
            is_approved=True,
            has_completed_profile_onboarding=True,
            plan_type="pro_lite",
            primary_institute_id=None,
        )
        db.session.add(user)
        db.session.commit()

    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)

    resp = client.get("/dashboard")
    assert resp.status_code == 302  # redirects to teacher dashboard
    target_resp = client.get(resp.headers["Location"])
    assert target_resp.status_code == 200
    html = target_resp.get_data(as_text=True)

    # 'Create Institute' must be absent from teacher sidebar
    assert "Create Institute" not in html
    # 'Join Institute' must remain present
    assert "Join Institute" in html


@pytest.mark.usefixtures("institutes_on")
def test_institute_create_route_guarded_against_individual_teachers(client, db):
    """Verify individual teachers are redirected to /app/pricing?plan=center when visiting /institute/create."""
    teacher = User.query.filter_by(username="solo_teacher@test.com").first()
    if not teacher:
        teacher = User(
            username="solo_teacher@test.com",
            password_hash=generate_password_hash("pass1234"),
            role="teacher",
            is_verified=True,
            is_approved=True,
            has_completed_profile_onboarding=True,
            plan_type="pro_lite",  # Individual plan, not center or institute
            primary_institute_id=None,
        )
        db.session.add(teacher)
        db.session.commit()

    with client.session_transaction() as sess:
        sess["_user_id"] = str(teacher.id)

    # Direct GET to /institute/create
    resp = client.get("/institute/create", follow_redirects=False)
    assert resp.status_code == 302
    assert "/app/pricing?plan=center" in resp.headers["Location"]


@pytest.mark.usefixtures("institutes_on")
def test_institute_create_accessible_by_coaching_center_plan(client, db):
    """Verify that a user with 'center' plan can access /institute/create."""
    center_user = User.query.filter_by(username="center_owner@test.com").first()
    if not center_user:
        center_user = User(
            username="center_owner@test.com",
            password_hash=generate_password_hash("pass1234"),
            role="teacher",
            is_verified=True,
            is_approved=True,
            has_completed_profile_onboarding=True,
            plan_type="center",  # Authorized tier
            primary_institute_id=None,
        )
        db.session.add(center_user)
        db.session.commit()

    with client.session_transaction() as sess:
        sess["_user_id"] = str(center_user.id)

    resp = client.get("/institute/create")
    assert resp.status_code == 200
    assert "Create Institute" in resp.get_data(as_text=True)


def test_institute_role_dashboard_dispatch(client, db):
    """Verify that a user with role='institute' is redirected to institute.dashboard from /dashboard."""
    inst_user = User.query.filter_by(username="inst_admin@test.com").first()
    if not inst_user:
        inst_user = User(
            username="inst_admin@test.com",
            password_hash=generate_password_hash("pass1234"),
            role="institute",
            is_verified=True,
            is_approved=True,
            has_completed_profile_onboarding=True,
            plan_type="institute",
        )
        db.session.add(inst_user)
        db.session.commit()

    with client.session_transaction() as sess:
        sess["_user_id"] = str(inst_user.id)

    resp = client.get("/dashboard", follow_redirects=False)
    assert resp.status_code == 302
    assert "/institute/dashboard" in resp.headers["Location"]


def test_favicon_route_returns_logo_image(client):
    """Verify that GET /favicon.ico returns HTTP 200 with image mimetype."""
    resp = client.get("/favicon.ico")
    assert resp.status_code == 200
    assert "image/" in resp.content_type


def test_session_lifetime_configured(app):
    """Verify PERMANENT_SESSION_LIFETIME is configured for 30 days."""
    assert app.config["PERMANENT_SESSION_LIFETIME"] == datetime.timedelta(days=30)


def test_new_teacher_is_auto_approved_on_signup_and_otp(client, db):
    """Verify new teachers are auto-approved without requiring manual admin approval."""
    signup_data = {
        "username": "instant_teacher@gmail.com",
        "password": "ValidPassword123!",
        "role": "teacher",
        "display_name": "Instant Teacher",
    }
    resp = client.post("/signup", data=signup_data, follow_redirects=False)
    assert resp.status_code == 302
    assert "/verify/" in resp.headers["Location"]

    teacher = User.query.filter_by(username="instant_teacher@gmail.com").first()
    assert teacher is not None
    assert teacher.role == "teacher"
    # Teacher should already be marked approved from the moment of registration
    assert teacher.is_approved is True

    # Complete OTP verification
    otp_resp = client.post(
        f"/verify/{teacher.id}",
        data={"otp": teacher.otp_code},
        follow_redirects=False,
    )
    assert otp_resp.status_code == 302

    db.session.refresh(teacher)
    assert teacher.is_verified is True
    assert teacher.is_approved is True

    # Log in as the verified teacher
    login_resp = client.post(
        "/login",
        data={"username": "instant_teacher@gmail.com", "password": "ValidPassword123!"},
        follow_redirects=False,
    )
    assert login_resp.status_code == 302

    dash_resp = client.get("/teacher/dashboard")
    assert dash_resp.status_code == 200, f"Redirected to: {dash_resp.headers.get('Location')}"
    assert b"Account Pending" not in dash_resp.data
    assert b"Your teacher account is under review" not in dash_resp.data


def test_admin_approvals_clear_for_auto_approved_teachers(client, db):
    """Teachers need no approval: the admin page has no approvals queue."""
    admin_user = User(
        username="superadmin@thetutortrack.com",
        password_hash=generate_password_hash("AdminPass123!"),
        role="admin",
        is_superadmin=True,
        is_verified=True,
        is_approved=True,
    )
    teacher = User(
        username="self_served_teacher@gmail.com",
        password_hash=generate_password_hash("Pass123!"),
        role="teacher",
        is_verified=True,
        is_approved=True,
    )
    db.session.add_all([admin_user, teacher])
    db.session.commit()

    with client.session_transaction() as sess:
        sess["_user_id"] = str(admin_user.id)

    resp = client.get("/admin/dashboard")
    assert resp.status_code == 200
    # Jan 2027: there is no approval queue any more, only the teacher list.
    assert b"tab-approvals" not in resp.data
    assert b"self_served_teacher@gmail.com" in resp.data


