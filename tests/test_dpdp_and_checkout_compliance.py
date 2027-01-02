"""Regression tests for India DPDP child-tracking, checkout disclosure, and student OAuth consent."""

from unittest.mock import MagicMock

from werkzeug.security import generate_password_hash

import app as application
from app.extensions import db
from app.models.user import AuditLog, User


def _login_as(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)
        sess["_fresh"] = True


# ---------------------------------------------------------------------------
# 1. Sentry Session Replay & PostHog disabled for student accounts
# ---------------------------------------------------------------------------

def test_student_pages_disable_sentry_replay_and_posthog(client, app):
    """Student templates extending base.html must NOT load Sentry replay or PostHog autocapture."""
    from flask import g
    from app.models.course import Batch, CourseClass
    from app.models.student import StudentProfile

    app.config["SENTRY_DSN"] = "https://public@sentry.example.com/1"
    app.config["POSTHOG_KEY"] = "phc_test_key_12345"
    try:
        # Anonymous student signup page (?role=student) must suppress PostHog init
        signup_student = client.get("/signup?role=student")
        assert signup_student.status_code == 200
        assert "posthog.init(" not in signup_student.data.decode("utf-8")

        with app.app_context():
            student = User(
                username="dpdp_base_student@example.com",
                password_hash=generate_password_hash("StrongPass123!"),
                role="student",
                is_verified=True,
                is_approved=True,
                has_completed_profile_onboarding=True,
            )
            teacher = User(
                username="dpdp_base_teacher@example.com",
                password_hash=generate_password_hash("StrongPass123!"),
                role="teacher",
                is_verified=True,
                is_approved=True,
                has_completed_profile_onboarding=True,
            )
            db.session.add_all([student, teacher])
            db.session.flush()
            course = CourseClass(grade_level=10, subject="Math", user_id=teacher.id)
            db.session.add(course)
            db.session.flush()
            batch = Batch(name="DPDP Batch", course_class_id=course.id)
            db.session.add(batch)
            db.session.flush()
            sp = StudentProfile(
                name="DPDP Student",
                batch_id=batch.id,
                student_user_id=student.id,
                family_access_code="DPDP01",
                account_status="active",
            )
            db.session.add(sp)
            db.session.commit()
            sid, tid, sp_id = student.id, teacher.id, sp.id

        # Student accessing a base.html-derived route (/student/lessons)
        g.pop("_login_user", None)
        student_client = app.test_client()
        with student_client.session_transaction() as sess:
            sess["_user_id"] = str(sid)
            sess["_fresh"] = True
            sess["student_profile_id"] = sp_id

        s_resp = student_client.get("/student/lessons", follow_redirects=True)
        assert s_resp.status_code == 200
        s_html = s_resp.data.decode("utf-8")
        assert "Sentry.replayIntegration()" not in s_html
        assert "replaysSessionSampleRate: 0" in s_html
        assert "posthog.init(" not in s_html

        # Teacher keeps Sentry replay + PostHog enabled
        g.pop("_login_user", None)
        teacher_client = app.test_client()
        with teacher_client.session_transaction() as sess:
            sess["_user_id"] = str(tid)
            sess["_fresh"] = True
        t_resp = teacher_client.get("/teacher/dashboard", follow_redirects=True)
        assert t_resp.status_code == 200
        t_html = t_resp.data.decode("utf-8")
        assert "Sentry.replayIntegration()" in t_html
        assert "posthog.init(" in t_html
    finally:
        app.config["SENTRY_DSN"] = ""
        app.config["POSTHOG_KEY"] = None


# ---------------------------------------------------------------------------
# 2. Explicit billing/renewal/cancellation disclosure in app_pricing.html
# ---------------------------------------------------------------------------

def test_app_pricing_shows_renewal_and_cancellation_disclosures(client, app):
    """Razorpay upgrade cards in /app/pricing must display renewal, cancel, and refund disclosures."""
    with app.app_context():
        teacher = User(
            username="pricing_disclosure_teacher@example.com",
            password_hash=generate_password_hash("StrongPass123!"),
            role="teacher",
            is_verified=True,
            is_approved=True,
            has_completed_profile_onboarding=True,
            plan_type="starter",
            is_trial=False,  # the free time is over
        )
        db.session.add(teacher)
        db.session.commit()
        tid = teacher.id

    _login_as(client, type("U", (), {"id": tid})())
    resp = client.get("/app/pricing")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")

    assert html.count("renewal-disclosure") >= 3
    assert "cancel anytime from Billing" in html
    assert "7-day refund" in html
    assert "/refund" in html
    assert "/terms" in html


# ---------------------------------------------------------------------------
# 3. Student Google OAuth age + parental consent gate
# ---------------------------------------------------------------------------

def test_student_google_oauth_requires_age_and_parental_consent(client, app, monkeypatch):
    """Student signing up via Google OAuth is routed to age + parental consent gate until parent approves."""
    mock_oauth = MagicMock()
    mock_oauth.authorize_access_token.return_value = {
        "userinfo": {
            "sub": "g-1",
            "email": "oauth_minor_student@example.com",
            "name": "Aarav Student",
            "picture": "https://example.com/pic.png",
        }
    }
    monkeypatch.setattr(application, "google_oauth", mock_oauth)

    with client.session_transaction() as sess:
        sess["oauth_role"] = "student"

    cb_resp = client.get("/auth/google/callback", follow_redirects=False)
    assert cb_resp.status_code == 302
    assert "/student/onboarding" in cb_resp.headers["Location"]

    # Student cannot bypass onboarding to enter /student-dashboard
    dash_blocked = client.get("/student-dashboard", follow_redirects=False)
    assert dash_blocked.status_code == 302
    assert "/student/onboarding" in dash_blocked.headers["Location"]

    # Student cannot submit self-email as parent email
    self_parent = client.post(
        "/student/onboarding",
        data={
            "age": "14",
            "parent_guardian_email": "oauth_minor_student@example.com",
        },
    )
    assert self_parent.status_code == 200
    assert b"must be different from your own student email" in self_parent.data

    # Student cannot mass-assign consent_granted=true
    mass_assign = client.post(
        "/student/onboarding",
        data={
            "age": "14",
            "parent_guardian_email": "parent_aarav@example.com",
            "consent_granted": "true",
        },
    )
    assert mass_assign.status_code == 403

    # Valid minor submission sends consent email & stays blocked until parent clicks link
    captured_emails = []
    monkeypatch.setattr(application, "send_email_async", lambda msg: captured_emails.append(msg) or True)

    minor_submit = client.post(
        "/student/onboarding",
        data={
            "age": "14",
            "parent_guardian_email": "parent_aarav@example.com",
        },
    )
    assert minor_submit.status_code == 200
    assert b"Waiting for parent/guardian approval" in minor_submit.data
    assert len(captured_emails) == 1
    assert "parent_aarav@example.com" in captured_emails[0].recipients

    # Still blocked from /student-dashboard before parent clicks approval link
    still_blocked = client.get("/student-dashboard", follow_redirects=False)
    assert still_blocked.status_code == 302
    assert "/student/onboarding" in still_blocked.headers["Location"]

    # Extract consent link from email body and have parent click it
    body = captured_emails[0].body
    token_part = body.split("/auth/parent-consent/")[1].split()[0]
    consent_resp = client.get(f"/auth/parent-consent/{token_part}", follow_redirects=False)
    assert consent_resp.status_code == 302

    with app.app_context():
        student = User.query.filter_by(username="oauth_minor_student@example.com").first()
        assert student.age == 14
        assert student.consent_granted is True
        assert student.consent_timestamp is not None
        audit = AuditLog.query.filter_by(
            user_id=student.id,
            action="dpdp_parental_consent_granted",
        ).first()
        assert audit is not None

    # Now student can enter /student-dashboard!
    allowed_resp = client.get("/student-dashboard", follow_redirects=False)
    assert allowed_resp.status_code == 200
    assert b"posthog.init(" not in allowed_resp.data


def test_student_google_oauth_adult_passes_after_age_check(client, app, monkeypatch):
    """A student aged 18+ via Google OAuth completes age verification without minor hold."""
    mock_oauth = MagicMock()
    mock_oauth.authorize_access_token.return_value = {
        "userinfo": {
            "sub": "g-1",
            "email": "oauth_adult_student@example.com",
            "name": "Riya College",
        }
    }
    monkeypatch.setattr(application, "google_oauth", mock_oauth)

    with client.session_transaction() as sess:
        sess["oauth_role"] = "student"

    cb_resp = client.get("/auth/google/callback", follow_redirects=False)
    assert cb_resp.status_code == 302
    assert "/student/onboarding" in cb_resp.headers["Location"]

    submit_resp = client.post(
        "/student/onboarding",
        data={"age": "19", "parent_guardian_email": ""},
        follow_redirects=False,
    )
    assert submit_resp.status_code == 302
    assert "/student-dashboard" in submit_resp.headers["Location"]
