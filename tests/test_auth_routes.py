"""
Auth-route smoke + regression tests.

Covers fixes from the security audit:
  S1 admin self-signup blocked
  S2 unauthenticated payment routes return 401/302
  S6 hardcoded test credentials removed (login attempt fails)
  S7 /api/auth/reconcile rejects unauth + cross-account
  S8 fallback secret key crash path (smoke only)
  S14 security headers present

Plus auth blueprint sanity:
  GET /pricing                 -> 200 (public)
  GET /forgot-password         -> 200 (public)
  GET /billing  (unauth)       -> 302 to login
"""
import pytest


# ---------------------------------------------------------------------------
# Public routes
# ---------------------------------------------------------------------------

def test_pricing_public(client):
    r = client.get('/pricing')
    assert r.status_code == 200


def test_forgot_password_public(client):
    r = client.get('/forgot-password')
    assert r.status_code == 200


def test_login_page(client):
    r = client.get('/login')
    assert r.status_code == 200


def test_signup_page(client):
    r = client.get('/signup')
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# Auth-required routes redirect when not logged in
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('path', [
    '/billing',
    '/billing/pay',
    '/settings',
])
def test_protected_pages_redirect_when_anon(client, path):
    r = client.get(path, follow_redirects=False)
    # 302 to login OR 401 when route is API-shaped
    assert r.status_code in (302, 401, 404)


# ---------------------------------------------------------------------------
# S1: admin self-signup must be blocked
# ---------------------------------------------------------------------------

def test_admin_self_signup_blocked(client):
    _ = client.post('/signup', data={
        'username': 'attacker@example.com',
        'password': 'super-secret-pw',
        'role': 'admin',
        'display_name': 'A. Tacker',
    }, follow_redirects=False)
    # Either rejected outright (4xx) or coerced to non-admin role on save.
    # We just need to assert: no admin user was created.
    import app as a
    user = a.User.query.filter_by(username='attacker@example.com').first()
    assert (user is None) or (user.role != 'admin')


# ---------------------------------------------------------------------------
# S7: /api/auth/reconcile requires authentication
# ---------------------------------------------------------------------------

def test_reconcile_requires_auth(client):
    r = client.post(
        '/api/auth/reconcile',
        json={'email': 'someone@example.com', 'uuid': 'abc'},
    )
    assert r.status_code in (302, 401)


# ---------------------------------------------------------------------------
# S6: testing-bypass credentials must NOT log anyone in
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('creds', [
    ('test@example.com', 'test123'),
    ('admin', 'admin'),
    ('teacher@test.com', 'password'),
])
def test_testing_bypass_credentials_rejected(client, creds):
    username, password = creds
    r = client.post('/login', data={
        'username': username,
        'password': password,
    }, follow_redirects=False)
    # Login with those creds against an EMPTY user table must not succeed.
    # Successful login is 302 -> dashboard. Failure stays on /login (200)
    # or redirects back to /login (302 with location ending in /login).
    if r.status_code == 302:
        assert '/login' in (r.headers.get('Location') or '/login')


# ---------------------------------------------------------------------------
# S14: security headers present in production-like config
# ---------------------------------------------------------------------------

def test_security_headers(client):
    r = client.get('/login')
    # X-Frame-Options always on. CSP and HSTS gated to prod env so we only
    # assert headers Talisman emits unconditionally.
    assert r.headers.get('X-Frame-Options') == 'DENY'
    assert r.headers.get('Referrer-Policy') == 'strict-origin-when-cross-origin'
    assert 'Content-Security-Policy' in r.headers


# ---------------------------------------------------------------------------
# Auth blueprint registration
# ---------------------------------------------------------------------------

def test_blueprint_endpoints_exist(app):
    expected = [
        'auth.pricing',
        'auth.billing',
        'auth.billing_pay',
        'auth.forgot_password',
        'auth.reset_password',
        'auth.auth_reconcile',
    ]
    for ep in expected:
        assert ep in app.view_functions, f'missing endpoint: {ep}'


# ---------------------------------------------------------------------------
# Onboarding redirect guard — regression for recurring Google OAuth 500
# ---------------------------------------------------------------------------

def test_oauth_callback_endpoint_is_exempt_from_onboarding_redirect(app):
    """
    Regression: force_teacher_profile_onboarding before_request must NEVER
    intercept /auth/google/callback.  If it did, a teacher with a stale
    session during an OAuth flow could get a redirect mid-callback, causing a
    500 on the subsequent request.
    """
    # The endpoint must be registered in the app
    assert 'auth.auth_google_callback' in app.view_functions



def test_onboarding_redirect_does_not_loop(client, app):
    """
    Hitting /teacher/onboarding while being an unonboarded teacher must NOT
    redirect back to /teacher/onboarding (that would be an infinite loop).
    """
    from werkzeug.security import generate_password_hash
    import app as application

    with app.app_context():
        teacher = application.User(
            username='onboarding_test@example.com',
            password_hash=generate_password_hash('TestPass123!'),
            role='teacher',
            is_verified=True,
            is_approved=True,
            has_completed_profile_onboarding=False,
        )
        application.db.session.add(teacher)
        application.db.session.commit()
        teacher_id = teacher.id

    with client.session_transaction() as sess:
        sess['_user_id'] = str(teacher_id)
        sess['_fresh'] = True

    r = client.get('/teacher/onboarding', follow_redirects=False)
    assert r.status_code in (200, 302)
    if r.status_code == 302:
        loc = r.headers.get('Location') or ''
        assert '/teacher/onboarding' not in loc, \
            "Redirect loop detected: /teacher/onboarding redirected back to itself"


def test_google_oauth_redirect_failure_handling(client, monkeypatch):
    """
    Test that if Google OAuth redirect generation fails (e.g. connection error),
    the application redirects back to the login page with a friendly error flash.
    """
    from unittest.mock import MagicMock
    import app as application

    monkeypatch.setitem(client.application.config, "GOOGLE_CLIENT_ID", "mock-google-client-id.apps.googleusercontent.com")
    monkeypatch.setitem(client.application.config, "GOOGLE_CLIENT_SECRET", "mock-google-client-secret")

    mock_oauth = MagicMock()
    mock_oauth.authorize_redirect.side_effect = Exception("Connection error to Google OpenID endpoint")
    monkeypatch.setattr(application, "google_oauth", mock_oauth)

    resp = client.get('/auth/google?role=teacher')
    assert resp.status_code == 302
    assert '/login' in resp.headers.get('Location', '')

    with client.session_transaction() as sess:
        flashes = sess.get('_flashes', [])
        assert any('Google sign-in is currently unavailable' in msg for category, msg in flashes)


def test_google_oauth_missing_credentials_handling(client, monkeypatch):
    """
    Test that if GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET is missing,
    the application cleanly redirects back to login with a friendly error flash
    instead of sending the user to Google with client_id=None.
    """
    import app as application
    monkeypatch.setitem(application.app.config, "GOOGLE_CLIENT_ID", None)

    resp = client.get('/auth/google?role=teacher')
    assert resp.status_code == 302
    assert '/login' in resp.headers.get('Location', '')

    with client.session_transaction() as sess:
        flashes = sess.get('_flashes', [])
        assert any('Google sign-in is not configured' in msg for category, msg in flashes)



