"""Email must work with providers whose login is not an address (Resend: "resend")."""

from unittest.mock import patch

import pytest

from tests.test_security_main_problems import _user


@pytest.mark.parametrize("env,expected", [
    ({"MAIL_USERNAME": "resend"}, "support@thetutortrack.com"),
    ({"MAIL_USERNAME": "resend", "MAIL_DEFAULT_SENDER": "hello@thetutortrack.com"}, "hello@thetutortrack.com"),
    ({"MAIL_USERNAME": "someone@gmail.com"}, "someone@gmail.com"),
    ({}, "support@thetutortrack.com"),
])
def test_the_from_address_is_always_an_address(monkeypatch, env, expected):
    from app.config import _mail_sender
    for key in ("MAIL_USERNAME", "MAIL_DEFAULT_SENDER"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)

    assert _mail_sender() == expected


def test_password_reset_comes_from_the_configured_address(client, db, app):
    _user(db, "forgot@example.com")
    with patch.dict(app.config, {"MAIL_DEFAULT_SENDER": "hello@thetutortrack.com"}), \
         patch("app.helpers.send_email_async") as send:
        client.post("/forgot-password", data={"email": "forgot@example.com", "username": "forgot@example.com"})

    assert send.call_args.args[0].sender == "hello@thetutortrack.com"


def test_contact_messages_go_to_support(client, app):
    with patch.dict(app.config, {"MAIL_USERNAME": "resend"}), \
         patch("app.send_email_async", return_value=True) as send:
        resp = client.post("/api/contact", json={"name": "Asha", "email": "asha@example.com",
                                                 "role": "Teacher", "message": "Hello"})

    assert resp.status_code == 200
    assert send.call_args.args[0].recipients == ["support@thetutortrack.com"]
