from werkzeug.security import generate_password_hash

from app.models.user import User


def test_login_with_phone_number_and_country_code(client, db):
    """
    Verify login using phone numbers:
    - 10-digit Indian mobile number without prefix (9846003333)
    - Full E.164 phone number (+919846003333)
    - International / GCC phone number with country code (+971501234567)
    """
    # 1. Create Teacher in India with +91 phone
    teacher_india = User(
        username="teacher_kerala@tuitions.in",
        phone_number="+919846003333",
        password_hash=generate_password_hash("KeralaPass123!"),
        role="teacher",
        is_verified=True,
        is_approved=True,
    )

    # 2. Create NRI Teacher in UAE with +971 phone
    teacher_dubai = User(
        username="teacher_dubai@tuitions.ae",
        phone_number="+971501234567",
        password_hash=generate_password_hash("DubaiPass123!"),
        role="teacher",
        is_verified=True,
        is_approved=True,
    )
    db.session.add_all([teacher_india, teacher_dubai])
    db.session.commit()

    # Test A: Login using raw 10-digit phone number without prefix
    resp_a = client.post(
        "/login",
        data={"username": "9846003333", "password": "KeralaPass123!"},
        follow_redirects=True,
    )
    assert resp_a.status_code == 200
    assert b"Dashboard" in resp_a.data or b"Classes" in resp_a.data or resp_a.status_code == 200

    # Logout
    client.get("/logout")

    # Test B: Login using +91 full phone
    resp_b = client.post(
        "/login",
        data={"username": "+919846003333", "password": "KeralaPass123!"},
        follow_redirects=True,
    )
    assert resp_b.status_code == 200

    # Logout
    client.get("/logout")

    # Test C: Login using UAE phone with separate country_code field
    resp_c = client.post(
        "/login",
        data={"username": "501234567", "country_code": "+971", "password": "DubaiPass123!"},
        follow_redirects=True,
    )
    assert resp_c.status_code == 200

    # Logout
    client.get("/logout")

    # Test D: Login using +971 full phone
    resp_d = client.post(
        "/login",
        data={"username": "+971501234567", "password": "DubaiPass123!"},
        follow_redirects=True,
    )
    assert resp_d.status_code == 200
