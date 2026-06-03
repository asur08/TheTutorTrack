import pytest
import datetime
from app import User, CourseClass, Batch, AuditLog, ClassSchedule, db
from werkzeug.security import generate_password_hash

def _make_teacher(db, username):
    teacher = User(
        username=username,
        password_hash=generate_password_hash("pass1234"),
        role="teacher",
        is_verified=True,
        is_approved=True,
    )
    db.session.add(teacher)
    db.session.flush()
    return teacher

def _login_as(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)

def test_webhook_signature_bypass_throws_value_error(client, db, monkeypatch):
    """Gupshup webhook signature check must raise ValueError if secret is missing."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", "")
    
    with pytest.raises(ValueError) as excinfo:
        from blueprints.whatsapp_api import _verify_gupshup_signature
        _verify_gupshup_signature(b"test_payload")
    
    assert "GUPSHUP_WEBHOOK_SECRET is not configured" in str(excinfo.value)

def test_setup_master_audit_logging(client, db, monkeypatch):
    """setup_master endpoint must log successful and failed privilege escalation attempts."""
    teacher = _make_teacher(db, "setup_teacher@example.com")
    _login_as(client, teacher)
    
    monkeypatch.setenv("MASTER_SETUP_TOKEN", "super-secret-token")
    
    # 1. Test failed elevation
    resp = client.post("/admin/setup-master", data={"token": "wrong-token"})
    assert resp.status_code == 403
    
    log_fail = AuditLog.query.filter_by(user_id=teacher.id, status="failed").first()
    assert log_fail is not None
    assert log_fail.action == "superadmin_privilege_escalation"
    assert "Invalid master setup token" in log_fail.details
    
    # 2. Test successful elevation
    resp = client.post("/admin/setup-master", data={"token": "super-secret-token"})
    assert resp.status_code == 302 # Redirect to dashboard
    
    db.session.refresh(teacher)
    assert teacher.is_superadmin is True
    assert teacher.role == "admin"
    
    log_success = AuditLog.query.filter_by(user_id=teacher.id, status="success").first()
    assert log_success is not None
    assert log_success.action == "superadmin_privilege_escalation"
    assert "Superadmin privileges granted" in log_success.details

def test_course_idor_schedule_create(client, db):
    """A teacher must not be able to create schedule entries for course classes they do not own."""
    t1 = _make_teacher(db, "t1@example.com")
    t2 = _make_teacher(db, "t2@example.com")
    
    # t1 creates a course and batch
    course = CourseClass(grade_level=10, subject="Maths", user_id=t1.id)
    db.session.add(course)
    db.session.flush()
    batch = Batch(name="Batch A", course_class_id=course.id)
    db.session.add(batch)
    db.session.commit()
    
    # Log in as t2 (unauthorized teacher) and try to schedule a class for t1's batch
    _login_as(client, t2)
    payload = {
        "batch_id": batch.id,
        "title": "Hacked Class",
        "start_time": "2026-06-03 14:00:00",
        "end_time": "2026-06-03 15:00:00"
    }
    resp = client.post("/api/schedule/create", json=payload)
    assert resp.status_code == 403
    
    # Check that no class was scheduled
    sched = ClassSchedule.query.filter_by(batch_id=batch.id).first()
    assert sched is None

def test_uploads_path_traversal_prevention(client, db):
    """File upload server must return 400 for path traversal requests."""
    t = _make_teacher(db, "uploader@example.com")
    _login_as(client, t)
    
    # Request path traversal
    resp = client.get("/uploads/homework/..etcpasswd")
    assert resp.status_code == 400

def test_bulk_invite_phone_validation(client, db):
    """Bulk invite must reject invalid phone numbers with 400 instead of silently skipping."""
    t = _make_teacher(db, "inviter@example.com")
    _login_as(client, t)
    
    # Paste text with one invalid number
    payload = {
        "raw_text": "Valid: +12345678901\nInvalid: 9876543210\nMalformed: +abc1234",
        "batch_id": None
    }
    resp = client.post("/api/whatsapp/bulk_invite", json=payload)
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["success"] is False
    assert "Invalid or malformed phone number entries found" in data["message"]
