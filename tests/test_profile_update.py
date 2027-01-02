from werkzeug.security import generate_password_hash
import app as application

def test_update_profile_success(client, app):
    # Setup test user
    with app.app_context():
        user = application.User(
            username='profile_test@example.com',
            password_hash=generate_password_hash('Password123!'),
            role='teacher',
            is_verified=True,
            is_approved=True,
            phone_number='+919876543210',
            phone_verified=True
        )
        application.db.session.add(user)
        application.db.session.commit()
        user_id = user.id

    with client.session_transaction() as sess:
        sess['_user_id'] = str(user_id)
        sess['_fresh'] = True

    # Post to update-profile route (JSON)
    r = client.post('/settings/update-profile', json={
        'display_name': 'Priya Menon',
        'email': 'profile_new@example.com',
        'current_password': 'Password123!',
        'upi_id': 'priya@okaxis',
        'phone_number': '+919876543211'
    })

    assert r.status_code == 200
    data = r.get_json()
    assert data['success'] is True
    assert data['user']['display_name'] == 'Priya Menon'
    # SEC-C3: the email only changes after the new address confirms it.
    assert data['user']['username'] == 'profile_test@example.com'
    assert 'confirmation link' in data['message']
    assert data['user']['upi_id'] == 'priya@okaxis'
    assert data['user']['phone_number'] == '+919876543211'
    assert data['user']['phone_verified'] is False # should reset verified status on change

def test_update_profile_uniqueness_checks(client, app):
    # Setup two users
    with app.app_context():
        user1 = application.User(
            username='user1@example.com',
            password_hash=generate_password_hash('Password123!'),
            role='teacher',
            is_verified=True,
            is_approved=True,
            phone_number='+911111111111',
            phone_verified=True
        )
        user2 = application.User(
            username='user2@example.com',
            password_hash=generate_password_hash('Password123!'),
            role='teacher',
            is_verified=True,
            is_approved=True,
            phone_number='+912222222222',
            phone_verified=True
        )
        application.db.session.add(user1)
        application.db.session.add(user2)
        application.db.session.commit()
        user1_id = user1.id

    with client.session_transaction() as sess:
        sess['_user_id'] = str(user1_id)
        sess['_fresh'] = True

    # Test Email duplication
    r = client.post('/settings/update-profile', json={
        'email': 'user2@example.com',
        'current_password': 'Password123!',
    })
    assert r.status_code == 409
    assert b'already in use' in r.data

    # Test Phone duplication
    r = client.post('/settings/update-profile', json={
        'phone_number': '+912222222222'
    })
    assert r.status_code == 409
    assert b'already registered to another account' in r.data

def test_change_password_route(client, app):
    with app.app_context():
        user = application.User(
            username='password_test@example.com',
            password_hash=generate_password_hash('OldPassword123!'),
            role='teacher',
            is_verified=True,
            is_approved=True
        )
        application.db.session.add(user)
        application.db.session.commit()
        user_id = user.id

    with client.session_transaction() as sess:
        sess['_user_id'] = str(user_id)
        sess['_fresh'] = True

    # Incorrect current password
    r = client.post('/settings/change-password', json={
        'current_password': 'WrongPassword!',
        'new_password': 'NewPassword123!',
        'confirm_password': 'NewPassword123!'
    })
    assert r.status_code == 400
    assert b'Incorrect current password' in r.data

    # Weak password
    r = client.post('/settings/change-password', json={
        'current_password': 'OldPassword123!',
        'new_password': 'weak',
        'confirm_password': 'weak'
    })
    assert r.status_code == 400
    assert b'at least 10 characters' in r.data

    # Match failure
    r = client.post('/settings/change-password', json={
        'current_password': 'OldPassword123!',
        'new_password': 'NewPassword123!',
        'confirm_password': 'DifferentPass1!'
    })
    assert r.status_code == 400
    assert b'do not match' in r.data

    # Success
    r = client.post('/settings/change-password', json={
        'current_password': 'OldPassword123!',
        'new_password': 'NewPassword123!',
        'confirm_password': 'NewPassword123!'
    })
    assert r.status_code == 200
    assert r.get_json()['success'] is True


def test_onboarding_modal_fields_update(client, app):
    """Test saving Name, Institute Name, UPI, and Offer Code via /settings/update-profile."""
    with app.app_context():
        user = application.User(
            username='onboarding_modal@example.com',
            password_hash=generate_password_hash('Password123!'),
            role='teacher',
            is_verified=True,
            is_approved=True,
            has_completed_profile_onboarding=False
        )
        application.db.session.add(user)
        application.db.session.commit()
        user_id = user.id

    with client.session_transaction() as sess:
        sess['_user_id'] = str(user_id)
        sess['_fresh'] = True

    # Submit the exact fields presented in the post-login onboarding pop-up box
    r = client.post('/settings/update-profile', json={
        'display_name': 'Dr. Ramesh Sharma',
        'institute_name': 'Angle Academy',
        'upi_id': 'ramesh@okhdfcbank',
        'referral_code': 'WELCOME2027'
    })

    assert r.status_code == 200
    data = r.get_json()
    assert data['success'] is True
    assert data['user']['display_name'] == 'Dr. Ramesh Sharma'
    assert data['user']['institute_name'] == 'Angle Academy'
    assert data['user']['upi_id'] == 'ramesh@okhdfcbank'
    assert data['user']['has_completed_profile_onboarding'] is True

    # Verify database state
    with app.app_context():
        u = application.db.session.get(application.User, user_id)
        assert u.display_name == 'Dr. Ramesh Sharma'
        assert u.institute_name == 'Angle Academy'
        assert u.upi_id == 'ramesh@okhdfcbank'
        assert u.has_completed_profile_onboarding is True
        assert u.referred_by == 'WELCOME2027'
        assert u.plan_type == 'pro'


def test_email_change_needs_confirmation_link(client, app):
    """SEC-C3: the new email applies only through the emailed link."""
    from blueprints.pages import _email_change_mark, _email_serializer, _EMAIL_CHANGE_SALT
    with app.app_context():
        user = application.User(username='confirm_me@example.com',
                                password_hash=generate_password_hash('Password123!'),
                                role='teacher', is_verified=True, is_approved=True)
        application.db.session.add(user)
        application.db.session.commit()
        uid = user.id
        token = _email_serializer().dumps(
            {'uid': uid, 'email': 'new_home@example.com', 'mark': _email_change_mark(user)}, salt=_EMAIL_CHANGE_SALT)
    with client.session_transaction() as sess:
        sess['_user_id'] = str(uid)
    r = client.get(f'/settings/confirm-email/{token}')
    assert r.status_code == 302
    with app.app_context():
        assert application.db.session.get(application.User, uid).username == 'new_home@example.com'


def test_email_case_trick_is_blocked(client, app):
    """SEC-C3: 'ADMIN@x' counts as taken when 'admin@x' exists."""
    with app.app_context():
        admin = application.User(username='boss@example.com', password_hash='x', role='admin',
                                 is_superadmin=True, is_verified=True)
        user = application.User(username='sneaky@example.com',
                                password_hash=generate_password_hash('Password123!'),
                                role='teacher', is_verified=True, is_approved=True)
        application.db.session.add_all([admin, user])
        application.db.session.commit()
        uid = user.id
    with client.session_transaction() as sess:
        sess['_user_id'] = str(uid)
    r = client.post('/settings/update-profile', json={'email': 'BOSS@example.com', 'current_password': 'Password123!'})
    assert r.status_code == 409
    with app.app_context():
        u = application.db.session.get(application.User, uid)
        assert u.username == 'sneaky@example.com'
        assert not u.is_superadmin
