"""Automated tests for trial re-eligibility policy and institute creation access control."""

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

    # 3. User currently on an active trial -> Ineligible to take another trial on another tier
    active_trial_user = User(
        username="active_trial_teacher@test.com",
        role="teacher",
        is_trial=True,
        trial_started_at=now - datetime.timedelta(days=10),
        trial_ends_at=now + datetime.timedelta(days=20),
        plan_type="pro_lite",
    )
    assert active_trial_user.is_trial_eligible is False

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


def test_app_pricing_hides_trial_and_shows_subscribe_for_existing_users(client, db):
    """Verify /app/pricing shows 'Subscribe to [Plan]' and no trial buttons for users who already had a trial."""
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
            trial_started_at=now - datetime.timedelta(days=10),
            trial_ends_at=now + datetime.timedelta(days=20),
        )
        db.session.add(user)
        db.session.commit()

    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)

    resp = client.get("/app/pricing")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    # Must NOT offer to start a 30-day free trial
    assert "Start 30-Day Free Trial" not in html

    # Must show direct subscription / upgrade buttons
    assert "Subscribe to Pro WhatsApp" in html
    assert "Subscribe to Coaching Center" in html
    assert "Current Plan" in html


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
