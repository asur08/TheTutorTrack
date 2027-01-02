"""
OTP verification flow tests.

Covers the /verify/<user_id> route (GET + POST) in blueprints/auth.py:
  1. GET renders the OTP form
  2. Correct OTP with valid expiry marks user verified + redirects
  3. Wrong OTP flashes error
  4. Expired OTP flashes error
  5. Already-verified user redirects immediately
  6. OTP fields cleared after successful verification
  7. Non-existent user returns 404
  8. User with no otp_code set flashes error
"""
import datetime

from werkzeug.security import generate_password_hash


def _make_user(db, **overrides):
    """Create a User row with sensible defaults; override any field via kwargs."""
    import app as application

    defaults = {
        'username': 'otp-test@example.com',
        'password_hash': generate_password_hash('TestPass123', method='pbkdf2:sha256'),
        'role': 'student',
        'is_verified': False,
        'otp_code': '123456',
        'otp_expiry': datetime.datetime.now(datetime.UTC).replace(tzinfo=None) + datetime.timedelta(minutes=10),
        'display_name': 'Test Student',
        'parent_guardian_email': None,
    }
    defaults.update(overrides)
    user = application.User(**defaults)
    db.session.add(user)
    db.session.commit()
    return user


# ---------------------------------------------------------------------------
# 1. GET /verify/<id> renders the OTP form
# ---------------------------------------------------------------------------

def _signed_up_here(client, user):
    """Only the browser that signed up, or gave the password, may try codes."""
    with client.session_transaction() as s:
        s['verify_user_id'] = user.id


def test_verify_get_renders_form(client, db):
    user = _make_user(db)
    resp = client.get(f'/verify/{user.id}')
    assert resp.status_code == 200
    assert b'verify' in resp.data.lower() or b'otp' in resp.data.lower()


# ---------------------------------------------------------------------------
# 2. Correct OTP + valid expiry -> verified + redirect to login
# ---------------------------------------------------------------------------

def test_verify_correct_otp_marks_verified(client, db):
    user = _make_user(db, otp_code='654321',
                      otp_expiry=datetime.datetime.now(datetime.UTC).replace(tzinfo=None) + datetime.timedelta(minutes=10))
    _signed_up_here(client, user)
    resp = client.post(f'/verify/{user.id}',
                       data={'otp': '654321'},
                       follow_redirects=False)
    assert resp.status_code in (302, 303)
    assert '/login' in resp.headers.get('Location', '')

    import app as application
    refreshed = application.db.session.get(application.User, user.id)
    assert refreshed.is_verified is True


# ---------------------------------------------------------------------------
# 3. Wrong OTP -> flash error, stay on page
# ---------------------------------------------------------------------------

def test_verify_wrong_otp_flashes_error(client, db):
    user = _make_user(db, otp_code='111111',
                      otp_expiry=datetime.datetime.now(datetime.UTC).replace(tzinfo=None) + datetime.timedelta(minutes=10))
    _signed_up_here(client, user)
    resp = client.post(f'/verify/{user.id}',
                       data={'otp': '999999'},
                       follow_redirects=True)
    assert b'Invalid or expired OTP' in resp.data

    import app as application
    refreshed = application.db.session.get(application.User, user.id)
    assert refreshed.is_verified is False


# ---------------------------------------------------------------------------
# 4. Correct OTP but expired -> flash error
# ---------------------------------------------------------------------------

def test_verify_expired_otp_flashes_error(client, db):
    user = _make_user(db, otp_code='222222',
                      otp_expiry=datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(minutes=1))
    _signed_up_here(client, user)
    resp = client.post(f'/verify/{user.id}',
                       data={'otp': '222222'},
                       follow_redirects=True)
    assert b'Invalid or expired OTP' in resp.data

    import app as application
    refreshed = application.db.session.get(application.User, user.id)
    assert refreshed.is_verified is False


# ---------------------------------------------------------------------------
# 5. Already-verified user -> redirect to login immediately (GET)
# ---------------------------------------------------------------------------

def test_verify_already_verified_redirects(client, db):
    user = _make_user(db, is_verified=True, otp_code=None, otp_expiry=None)
    resp = client.get(f'/verify/{user.id}', follow_redirects=False)
    assert resp.status_code in (302, 303)
    assert '/login' in resp.headers.get('Location', '')


# ---------------------------------------------------------------------------
# 6. OTP fields cleared after successful verification
# ---------------------------------------------------------------------------

def test_verify_otp_cleared_after_success(client, db):
    user = _make_user(db, otp_code='333333',
                      otp_expiry=datetime.datetime.now(datetime.UTC).replace(tzinfo=None) + datetime.timedelta(minutes=10))
    _signed_up_here(client, user)
    client.post(f'/verify/{user.id}',
                data={'otp': '333333'},
                follow_redirects=False)

    import app as application
    refreshed = application.db.session.get(application.User, user.id)
    assert refreshed.is_verified is True
    assert refreshed.otp_code is None
    assert refreshed.otp_expiry is None


# ---------------------------------------------------------------------------
# 7. Non-existent user -> 404
# ---------------------------------------------------------------------------

def test_verify_nonexistent_user_returns_404(client, db):
    resp = client.get('/verify/99999')
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 8. User with otp_code=None -> cannot pass hmac.compare_digest -> flash error
# ---------------------------------------------------------------------------

def test_verify_no_otp_code_on_user(client, db):
    user = _make_user(db, otp_code=None,
                      otp_expiry=datetime.datetime.now(datetime.UTC).replace(tzinfo=None) + datetime.timedelta(minutes=10))
    _signed_up_here(client, user)
    resp = client.post(f'/verify/{user.id}',
                       data={'otp': '123456'},
                       follow_redirects=True)
    assert b'Invalid or expired OTP' in resp.data

    import app as application
    refreshed = application.db.session.get(application.User, user.id)
    assert refreshed.is_verified is False
