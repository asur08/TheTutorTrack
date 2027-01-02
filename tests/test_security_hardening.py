"""Unit and integration tests for security hardening features (Group A)."""

from unittest.mock import patch
import os

import requests
from werkzeug.security import generate_password_hash
from app.services.turnstile_service import verify_turnstile
from app.services.encryption_service import encrypt_text, decrypt_text
from app.models.user import AuditLog, User
from app.extensions import db


def test_turnstile_bypass_in_testing(app):
    """Ensure Turnstile gracefully bypasses verification in testing environment."""
    with app.test_request_context():
        is_valid, err = verify_turnstile()
        assert is_valid is True
        assert err == ""


def test_turnstile_fails_when_token_missing_and_configured(app):
    """Ensure Turnstile blocks requests when configured and token is missing."""
    with app.test_request_context():
        # Temporarily enable Turnstile keys and set production APP_ENV
        with patch.dict(os.environ, {"APP_ENV": "production"}):
            with patch.dict(app.config, {
                "TESTING": False,
                "CF_TURNSTILE_SITE_KEY": "0x4AAAAAAABBBBBBBB",
                "CF_TURNSTILE_SECRET_KEY": "0x4AAAAAAABBBBBBBB_SECRET",
            }):
                is_valid, err = verify_turnstile()
                assert is_valid is False
                assert "Bot verification required" in err


def test_turnstile_fail_open_on_network_error(app):
    """Ensure Turnstile fails open during third-party network timeouts."""
    with app.test_request_context(data={"cf-turnstile-response": "fake-token"}):
        with patch.dict(os.environ, {"APP_ENV": "production"}):
            with patch.dict(app.config, {
                "TESTING": False,
                "CF_TURNSTILE_SITE_KEY": "0x4AAAAAAABBBBBBBB",
                "CF_TURNSTILE_SECRET_KEY": "0x4AAAAAAABBBBBBBB_SECRET",
            }):
                with patch("requests.post", side_effect=requests.exceptions.Timeout()):
                    is_valid, err = verify_turnstile()
                    assert is_valid is True
                    assert err == ""


def test_csp_includes_turnstile(client):
    """Verify that Content-Security-Policy whitelists challenges.cloudflare.com."""
    res = client.get("/login")
    assert res.status_code == 200
    csp = res.headers.get("Content-Security-Policy", "")
    assert "https://challenges.cloudflare.com" in csp


def test_encryption_roundtrip(app):
    """Verify encryption and decryption roundtrip for sensitive text."""
    with app.app_context():
        original = "teacher_upi_id@okicici"
        encrypted = encrypt_text(original)
        assert encrypted != original
        assert encrypted.startswith("gAAAAA")

        decrypted = decrypt_text(encrypted)
        assert decrypted == original


def test_encryption_handles_plaintext_and_none(app):
    """Verify encryption service gracefully handles None and non-token strings."""
    with app.app_context():
        assert encrypt_text(None) is None
        assert decrypt_text(None) is None
        assert decrypt_text("regular_plaintext_string") == "regular_plaintext_string"


def test_export_students_csv_logs_audit_event(client, app):
    """Verify that exporting student CSV records an AuditLog entry."""
    with app.app_context():
        # Create a test pro teacher
        teacher = User.query.filter_by(username="export_teacher@test.com").first()
        if not teacher:
            teacher = User(
                username="export_teacher@test.com",
                role="teacher",
                plan_type="pro",
                password_hash=generate_password_hash("SecurePassword123!"),
                is_approved=True,
                is_verified=True,
            )
            db.session.add(teacher)
            db.session.commit()

        # Login as teacher
        with client.session_transaction() as sess:
            sess["_user_id"] = str(teacher.id)
            sess["_fresh"] = True

        res = client.get("/export/students.csv")
        assert res.status_code == 200
        assert res.headers.get("Content-Type", "").startswith("text/csv")

        # Verify audit log was recorded
        log = AuditLog.query.filter_by(
            user_id=teacher.id,
            action="EXPORT_STUDENTS_CSV"
        ).order_by(AuditLog.id.desc()).first()
        assert log is not None
        assert log.status == "success"
        assert "Exported roster" in log.details
