import pytest
from unittest.mock import MagicMock
from app.models.user import User

def _make_teacher(db, *, username="teacher_assistant_stream@test.com"):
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

def test_assistant_query_streaming(client, db, monkeypatch):
    # Setup mock Gemini client that returns a stream
    mock_gemini = MagicMock()
    mock_chunk1 = MagicMock()
    mock_chunk1.text = "Hello "
    mock_chunk2 = MagicMock()
    mock_chunk2.text = "World!"
    
    mock_gemini.models.generate_content_stream.return_value = [mock_chunk1, mock_chunk2]
    
    # Patch the app's gemini_client
    import app
    monkeypatch.setattr(app, "gemini_client", mock_gemini)
    
    # Create test teacher
    teacher = _make_teacher(db)
    db.session.commit()
    
    # Login and query assistant
    _login_as(client, teacher)
    
    resp = client.post(
        "/api/platform-assistant/query",
        json={"query": "test query", "preferred_language": "en"}
    )
    
    assert resp.status_code == 200
    assert resp.mimetype == "text/plain"
    
    # Read streamed response
    data = resp.data.decode("utf-8")
    assert data == "Hello World!"
