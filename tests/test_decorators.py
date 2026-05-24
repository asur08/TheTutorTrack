"""Tests for app.decorators — admin_required and require_ai_credits."""

import pytest
from werkzeug.security import generate_password_hash


@pytest.fixture()
def app_with_routes(app, db):
    """Register temporary test routes that exercise each decorator.

    Routes are added *before* the first request to avoid Flask's
    "setup method can no longer be called" assertion.
    """
    from app.decorators import admin_required, require_ai_credits
    from flask_login import login_required

    if "test_admin" not in app.view_functions:
        original_got_first_request = app._got_first_request
        app._got_first_request = False
        try:
            @app.route("/test-admin-only")
            @login_required
            @admin_required
            def test_admin():
                return "admin-ok"

            @app.route("/test-ai-credits")
            @login_required
            @require_ai_credits
            def test_credits():
                return "credits-ok"

            @app.route("/test-ai-credits-cost3")
            @login_required
            @require_ai_credits(cost=3)
            def test_credits_3():
                return "credits3-ok"

            @app.route("/test-ai-credits-error")
            @login_required
            @require_ai_credits
            def test_credits_error():
                from flask import abort

                abort(500)
        finally:
            app._got_first_request = original_got_first_request

    return app


def _make_user(db, *, username, is_superadmin=False, ai_credits=10):
    """Create and persist a User with the given attributes."""
    from app.models.user import User

    user = User(
        username=username,
        password_hash=generate_password_hash("test-pass"),
        role="teacher",
        is_superadmin=is_superadmin,
        ai_credits=ai_credits,
        is_verified=True,
        is_approved=True,
    )
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, user):
    """Log *user* in by injecting the session cookie."""
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)


# ── admin_required ──────────────────────────────────────────────────


class TestAdminRequired:
    def test_blocks_unauthenticated(self, app_with_routes, db):
        """Unauthenticated requests should redirect to the login page."""
        client = app_with_routes.test_client()
        resp = client.get("/test-admin-only")
        assert resp.status_code == 302
        assert "login" in resp.headers["Location"]

    def test_blocks_non_admin(self, app_with_routes, db):
        """A regular teacher (is_superadmin=False) should be redirected."""
        user = _make_user(db, username="teacher1", is_superadmin=False)
        client = app_with_routes.test_client()
        _login(client, user)
        resp = client.get("/test-admin-only")
        assert resp.status_code == 302
        assert "dashboard" in resp.headers["Location"]

    def test_allows_superadmin(self, app_with_routes, db):
        """A superadmin should reach the route and get 200."""
        user = _make_user(db, username="admin1", is_superadmin=True)
        client = app_with_routes.test_client()
        _login(client, user)
        resp = client.get("/test-admin-only")
        assert resp.status_code == 200
        assert resp.data == b"admin-ok"


# ── require_ai_credits ──────────────────────────────────────────────


class TestRequireAiCredits:
    def test_blocks_zero_credits(self, app_with_routes, db):
        """ai_credits=0 should redirect to the upgrade page."""
        user = _make_user(db, username="zero_credits", ai_credits=0)
        client = app_with_routes.test_client()
        _login(client, user)
        resp = client.get("/test-ai-credits")
        assert resp.status_code == 302
        assert "upgrade" in resp.headers["Location"]

    def test_blocks_null_credits(self, app_with_routes, db):
        """ai_credits=None should redirect to the upgrade page."""
        user = _make_user(db, username="null_credits", ai_credits=None)
        user.ai_credits = None
        db.session.commit()
        client = app_with_routes.test_client()
        _login(client, user)
        resp = client.get("/test-ai-credits")
        assert resp.status_code == 302
        assert "upgrade" in resp.headers["Location"]

    def test_deducts_on_success(self, app_with_routes, db):
        """A 200 response should deduct 1 credit (default cost)."""
        user = _make_user(db, username="has_credits", ai_credits=5)
        client = app_with_routes.test_client()
        _login(client, user)
        resp = client.get("/test-ai-credits")
        assert resp.status_code == 200
        assert resp.data == b"credits-ok"
        db.session.refresh(user)
        assert user.ai_credits == 4

    def test_no_deduct_on_error(self, app_with_routes, db):
        """A 500 response should leave credits unchanged."""
        user = _make_user(db, username="error_user", ai_credits=5)
        client = app_with_routes.test_client()
        _login(client, user)
        resp = client.get("/test-ai-credits-error")
        assert resp.status_code == 500
        db.session.refresh(user)
        assert user.ai_credits == 5

    def test_custom_cost(self, app_with_routes, db):
        """@require_ai_credits(cost=3) should deduct 3 credits."""
        user = _make_user(db, username="cost3_user", ai_credits=10)
        client = app_with_routes.test_client()
        _login(client, user)
        resp = client.get("/test-ai-credits-cost3")
        assert resp.status_code == 200
        assert resp.data == b"credits3-ok"
        db.session.refresh(user)
        assert user.ai_credits == 7

    def test_bare_decorator(self, app_with_routes, db):
        """@require_ai_credits (no parens) should work with default cost=1."""
        user = _make_user(db, username="bare_user", ai_credits=3)
        client = app_with_routes.test_client()
        _login(client, user)
        resp = client.get("/test-ai-credits")
        assert resp.status_code == 200
        db.session.refresh(user)
        assert user.ai_credits == 2
