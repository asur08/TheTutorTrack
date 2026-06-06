from app.services.user_verification_service import UserVerificationService

def test_trusted_partner_verification():
    payload = {
        "user_id": "google_123",
        "email": "teacher@angle-tuition.com",
        "email_verified": True,
        "phone_number": "+919876543210",
        "name": "Trusted Tutor",
        "signup_source": "Google OAuth"
    }
    result = UserVerificationService.evaluate_registration(payload)
    assert result["assigned_status"] == "Verified"
    assert result["risk_assessment"] == "Low"
    assert "trusted partner" in result["reasoning"]
    assert result["admin_action_required"] is False

def test_custom_domain_oauth_verification():
    payload = {
        "user_id": "google_456",
        "email": "principal@k12school.edu",
        "email_verified": True,
        "phone_number": "+919876543211",
        "name": "School Principal",
        "signup_source": "Google OAuth"
    }
    result = UserVerificationService.evaluate_registration(payload)
    assert result["assigned_status"] == "Verified"
    assert result["risk_assessment"] == "Low"
    assert "Verified custom domain" in result["reasoning"]

def test_generic_email_oauth_sandbox():
    payload = {
        "user_id": "google_789",
        "email": "tutor@gmail.com",
        "email_verified": True,
        "phone_number": "+919876543212",
        "name": "Generic Tutor",
        "signup_source": "Google OAuth"
    }
    result = UserVerificationService.evaluate_registration(payload)
    assert result["assigned_status"] == "Sandbox"
    assert result["risk_assessment"] == "Low"
    assert "generic email provider" in result["reasoning"]

def test_incomplete_profile_sandbox():
    payload = {
        "user_id": "email_111",
        "email": "teacher@k12school.edu",
        "email_verified": True,
        "phone_number": "",
        "name": "Tardy Teacher",
        "signup_source": "Email/Password"
    }
    result = UserVerificationService.evaluate_registration(payload)
    assert result["assigned_status"] == "Sandbox"
    assert result["risk_assessment"] == "Medium"
    assert "Incomplete profile" in result["reasoning"]

def test_unverified_email_sandbox():
    payload = {
        "user_id": "email_222",
        "email": "teacher@angle-tuition.com",
        "email_verified": False,
        "phone_number": "+919876543213",
        "name": "Unverified Teacher",
        "signup_source": "Email/Password"
    }
    result = UserVerificationService.evaluate_registration(payload)
    assert result["assigned_status"] == "Sandbox"
    assert result["risk_assessment"] == "High"
    assert "not been verified" in result["reasoning"]

def test_invalid_email_sandbox():
    payload = {
        "user_id": "email_333",
        "email": "not-an-email",
        "email_verified": True,
        "phone_number": "+919876543214",
        "name": "Fake Teacher",
        "signup_source": "Email/Password"
    }
    result = UserVerificationService.evaluate_registration(payload)
    assert result["assigned_status"] == "Sandbox"
    assert result["risk_assessment"] == "High"
    assert "Invalid or malicious" in result["reasoning"]
