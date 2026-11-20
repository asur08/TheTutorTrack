from unittest.mock import MagicMock
from app.models.user import User
from app.models.misc import SupportTicket

def _make_teacher(db, *, username="teacher_support_ticket@test.com"):
    from werkzeug.security import generate_password_hash
    teacher = User(
        username=username,
        password_hash=generate_password_hash("pass1234"),
        role="teacher",
        plan_type="enterprise",
        is_verified=True,
        is_approved=True
    )
    db.session.add(teacher)
    db.session.flush()
    return teacher

def _login_as(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)

def test_support_page_renders_cleanly(client, db):
    teacher = _make_teacher(db)
    db.session.commit()
    _login_as(client, teacher)

    resp = client.get("/support")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "Support Center" in html
    assert "Quick Help &amp; FAQs" in html
    assert "Raise a Ticket" in html
    # Ensure broken assistant script/endpoint is not referenced
    assert "/api/platform-assistant/query" not in html
    assert "askPlatformAssistant" not in html

def test_submit_ticket_form_success(client, db):
    teacher = _make_teacher(db, username="teacher_ticket_submit@test.com")
    db.session.commit()
    _login_as(client, teacher)

    resp = client.post(
        "/submit_ticket",
        data={"subject": "Billing issue", "message": "Need clarification on invoice."},
        follow_redirects=True
    )
    assert resp.status_code == 200
    ticket = SupportTicket.query.filter_by(user_id=teacher.id, subject="Billing issue").first()
    assert ticket is not None
    assert ticket.message == "Need clarification on invoice."
    assert ticket.status == "open"

def test_submit_ticket_json_success(client, db):
    teacher = _make_teacher(db, username="teacher_ticket_json@test.com")
    db.session.commit()
    _login_as(client, teacher)

    resp = client.post(
        "/submit_ticket",
        json={"subject": "Attendance sync query", "message": "How do I mark late?"}
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    ticket = SupportTicket.query.filter_by(user_id=teacher.id, subject="Attendance sync query").first()
    assert ticket is not None
