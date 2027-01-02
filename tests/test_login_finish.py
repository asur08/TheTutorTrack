"""Every login type finishes the same way (audit point 13)."""
import pytest
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app.models.user import User


def _user(db, username, **kw):
    u = User(username=username, password_hash=generate_password_hash("Passw0rd!x"),
             is_verified=True, is_approved=True, **kw)
    db.session.add(u)
    db.session.commit()
    return u


def _login(client, username):
    return client.post("/login", data={"username": username, "password": "Passw0rd!x"},
                       follow_redirects=False)


def test_teacher_whatsapp_welcome_only_on_first_login(client, db):
    _user(db, "lf_teacher@test.com", role="teacher", phone_number="+919811112222")
    with patch("app.services.whatsapp_service.whatsapp_service.send_teacher_welcome",
               return_value=True) as welcome:
        assert _login(client, "lf_teacher@test.com").status_code == 302
        client.get("/logout")
        assert _login(client, "lf_teacher@test.com").status_code == 302
    assert welcome.call_count == 1


def test_password_login_applies_minor_consent_gate(client, db):
    _user(db, "lf_minor@test.com", role="student", age=15, consent_granted=False)
    resp = _login(client, "lf_minor@test.com")
    assert resp.status_code == 302
    assert "/student/onboarding" in resp.headers["Location"]


def test_password_login_sets_persona_and_fresh_session(client, db):
    _user(db, "lf_t2@test.com", role="teacher")
    with client.session_transaction() as s:
        s["stale_key"] = "left over"
    _login(client, "lf_t2@test.com")
    with client.session_transaction() as s:
        assert s.get("active_persona") == "teacher"
        assert "stale_key" not in s


@pytest.mark.usefixtures("institutes_on")
def test_destination_sends_institute_admins_to_their_dashboard(app, db):
    from blueprints.auth import _login_destination
    from app.services import InstituteService

    admin = _user(db, "lf_inst@test.com", role="teacher")
    InstituteService.create_institute("LF Inst", admin.id)
    db.session.refresh(admin)
    with app.test_request_context():
        assert _login_destination(admin).endswith("/institute/dashboard")
