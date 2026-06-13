"""
Unit and integration tests for WhatsApp-based teacher phone OTP verification.
"""
import datetime
import pytest
from werkzeug.security import generate_password_hash
import app as application

def create_teacher(db, **overrides):
    """Helper function to create a teacher user."""
    defaults = {
        'username': 'teacher@example.com',
        'password_hash': generate_password_hash('Password123!', method='pbkdf2:sha256'),
        'role': 'teacher',
        'is_verified': True,
        'is_approved': True,
        'has_completed_profile_onboarding': False,
        'phone_verified': False,
    }
    defaults.update(overrides)
    user = application.User(**defaults)
    db.session.add(user)
    db.session.commit()
    return user

def login_user(client, user_id):
    """Helper to log in a user by ID using session."""
    with client.session_transaction() as sess:
        sess['_user_id'] = str(user_id)
        sess['_fresh'] = True

# ---------------------------------------------------------------------------
# OTP Requests
# ---------------------------------------------------------------------------

def test_request_otp_success(client, db):
    teacher = create_teacher(db)
    login_user(client, teacher.id)

    response = client.post(
        '/api/auth/teacher/request-otp',
        json={'phone': '+919876543210'}
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data['success'] is True
    assert data['message'] == 'OTP sent via WhatsApp.'

    # Check database state
    refreshed = db.session.get(application.User, teacher.id)
    assert refreshed.temp_phone == '+919876543210'
    assert refreshed.otp_code is not None
    assert len(refreshed.otp_code) == 6
    assert refreshed.otp_expiry > datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    assert refreshed.otp_attempts == 0
    assert refreshed.otp_cooldown_ends_at is not None


def test_request_otp_missing_phone(client, db):
    teacher = create_teacher(db)
    login_user(client, teacher.id)

    response = client.post(
        '/api/auth/teacher/request-otp',
        json={}
    )
    assert response.status_code == 400
    assert 'Phone number is required.' in response.get_json()['error']


def test_request_otp_invalid_format(client, db):
    teacher = create_teacher(db)
    login_user(client, teacher.id)

    response = client.post(
        '/api/auth/teacher/request-otp',
        json={'phone': '123'}
    )
    assert response.status_code == 400
    assert 'Invalid phone number format.' in response.get_json()['error']


def test_request_otp_duplicate_phone(client, db):
    # Create another teacher who is already verified with this phone
    create_teacher(db, username='other@example.com', phone_number='+919876543210', phone_verified=True)
    
    teacher = create_teacher(db)
    login_user(client, teacher.id)

    response = client.post(
        '/api/auth/teacher/request-otp',
        json={'phone': '+91 98765 43210'}  # Should normalize to +919876543210
    )
    assert response.status_code == 409
    assert 'already registered to another account' in response.get_json()['error']


# ---------------------------------------------------------------------------
# Rate Limiting & Cooldowns
# ---------------------------------------------------------------------------

def test_request_otp_throttling(client, db):
    teacher = create_teacher(db)
    login_user(client, teacher.id)

    # First request
    response1 = client.post(
        '/api/auth/teacher/request-otp',
        json={'phone': '+919876543210'}
    )
    assert response1.status_code == 200

    # Second request immediately after
    response2 = client.post(
        '/api/auth/teacher/request-otp',
        json={'phone': '+919876543210'}
    )
    assert response2.status_code == 429
    assert 'Please wait' in response2.get_json()['error']


def test_request_otp_after_cooldown_ends(client, db):
    teacher = create_teacher(db)
    login_user(client, teacher.id)

    # First request
    response1 = client.post(
        '/api/auth/teacher/request-otp',
        json={'phone': '+919876543210'}
    )
    assert response1.status_code == 200

    # Manually expire cooldown in the DB
    refreshed = db.session.get(application.User, teacher.id)
    refreshed.otp_cooldown_ends_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(seconds=1)
    db.session.commit()

    # Second request should work now
    response2 = client.post(
        '/api/auth/teacher/request-otp',
        json={'phone': '+919876543210'}
    )
    assert response2.status_code == 200


# ---------------------------------------------------------------------------
# OTP Verification
# ---------------------------------------------------------------------------

def test_verify_otp_success(client, db):
    teacher = create_teacher(db)
    login_user(client, teacher.id)

    # Trigger request first to get a code
    client.post('/api/auth/teacher/request-otp', json={'phone': '+919876543210'})
    
    # Get the code from the DB
    refreshed = db.session.get(application.User, teacher.id)
    otp_code = refreshed.otp_code

    # Verify
    response = client.post(
        '/api/auth/teacher/verify-otp',
        json={'otp': otp_code}
    )
    assert response.status_code == 200
    assert response.get_json()['success'] is True

    # Database check
    refreshed_after = db.session.get(application.User, teacher.id)
    assert refreshed_after.phone_number == '+919876543210'
    assert refreshed_after.phone_verified is True
    assert refreshed_after.otp_code is None
    assert refreshed_after.temp_phone is None
    assert refreshed_after.otp_attempts == 0
    assert refreshed_after.otp_expiry is None
    assert refreshed_after.otp_cooldown_ends_at is None


def test_verify_otp_incorrect(client, db):
    teacher = create_teacher(db)
    login_user(client, teacher.id)

    client.post('/api/auth/teacher/request-otp', json={'phone': '+919876543210'})

    response = client.post(
        '/api/auth/teacher/verify-otp',
        json={'otp': '000000'}  # Wrong code
    )
    assert response.status_code == 401
    assert 'Invalid OTP code' in response.get_json()['error']

    # Attempts should be 1
    refreshed = db.session.get(application.User, teacher.id)
    assert refreshed.otp_attempts == 1
    assert refreshed.phone_verified is False


def test_verify_otp_max_attempts_block(client, db):
    teacher = create_teacher(db)
    login_user(client, teacher.id)

    client.post('/api/auth/teacher/request-otp', json={'phone': '+919876543210'})

    # Try 3 wrong attempts
    for _ in range(3):
        response = client.post(
            '/api/auth/teacher/verify-otp',
            json={'otp': '000000'}
        )
        assert response.status_code == 401

    # 4th attempt should return 429
    response_blocked = client.post(
        '/api/auth/teacher/verify-otp',
        json={'otp': '000000'}
    )
    assert response_blocked.status_code == 429
    assert 'Too many failed attempts' in response_blocked.get_json()['error']


def test_verify_otp_expired(client, db):
    teacher = create_teacher(db)
    login_user(client, teacher.id)

    client.post('/api/auth/teacher/request-otp', json={'phone': '+919876543210'})

    # Manually expire OTP in the DB
    refreshed = db.session.get(application.User, teacher.id)
    refreshed.otp_expiry = datetime.datetime.now(datetime.UTC).replace(tzinfo=None) - datetime.timedelta(seconds=1)
    db.session.commit()

    response = client.post(
        '/api/auth/teacher/verify-otp',
        json={'otp': refreshed.otp_code}
    )
    assert response.status_code == 400
    assert 'OTP has expired' in response.get_json()['error']


def test_verify_otp_no_request(client, db):
    teacher = create_teacher(db)
    login_user(client, teacher.id)

    response = client.post(
        '/api/auth/teacher/verify-otp',
        json={'otp': '123456'}
    )
    assert response.status_code == 400
    assert 'No pending OTP verification request found.' in response.get_json()['error']


# ---------------------------------------------------------------------------
# Onboarding Validation Guard
# ---------------------------------------------------------------------------

def test_onboarding_requires_phone_verification(client, db):
    teacher = create_teacher(db, phone_verified=False)
    login_user(client, teacher.id)

    # 1. Unverified teacher tries to complete onboarding
    response = client.post(
        '/teacher/onboarding',
        data={
            'display_name': 'Teacher Name',
            'institute_name': 'My Institute',
            'upi_id': 'teacher@upi'
        },
        follow_redirects=True
    )
    # It should render onboarding.html again and display the flash error
    assert response.status_code == 200
    assert b'Please verify your phone number via WhatsApp OTP' in response.data

    # User profile status should remain incomplete
    refreshed = db.session.get(application.User, teacher.id)
    assert refreshed.has_completed_profile_onboarding is False

    # 2. Verified teacher tries to complete onboarding
    refreshed.phone_verified = True
    db.session.commit()

    response2 = client.post(
        '/teacher/onboarding',
        data={
            'display_name': 'Teacher Name',
            'institute_name': 'My Institute',
            'upi_id': 'teacher@upi'
        },
        follow_redirects=False
    )
    # It should redirect to dashboard (302)
    assert response2.status_code == 302
    assert '/dashboard' in response2.headers.get('Location', '')

    # User profile status should be completed
    refreshed = db.session.get(application.User, teacher.id)
    assert refreshed.has_completed_profile_onboarding is True
