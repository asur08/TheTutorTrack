import datetime
import pytest
from werkzeug.security import generate_password_hash
from app import db, User, StudentProfile, ConsentAuditLog, CourseClass, Batch, FeeLedger

def _make_teacher(db, username="cto_teacher"):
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

def _make_parent(db, username="cto_parent"):
    parent = User(
        username=username,
        password_hash=generate_password_hash("pass1234"),
        role="parent",
        is_verified=True,
        is_approved=True,
        consent_granted=False
    )
    db.session.add(parent)
    db.session.flush()
    return parent

def _make_student_profile(db, name, dob, parent_phone, batch_id, parent_id=None):
    profile = StudentProfile(
        name=name,
        age=14,
        batch_id=batch_id,
        parent_id=parent_id,
        parent_phone=parent_phone,
        family_access_code=f"FAM_{name.replace(' ', '')}",
        date_of_birth=datetime.datetime.strptime(dob, "%Y-%m-%d").date(),
        account_status="active"
    )
    db.session.add(profile)
    db.session.flush()
    return profile

def _login_as(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = str(user.id)

def test_blueprint_student_role_gate(client, db):
    """Enforce that non-student accounts are strictly rejected with 403 on student portal pages."""
    teacher = _make_teacher(db)
    
    # Authenticate as a teacher and try to hit student dashboard pages
    _login_as(client, teacher)
    resp = client.get("/student/fees")
    assert resp.status_code == 403

def test_dpdp_parent_consent_log_generation(client, db):
    """Granting consent must log an immutable ConsentAuditLog record with IP and user agent."""
    parent = _make_parent(db)
    _login_as(client, parent)
    
    # Post consent grant
    resp = client.post("/api/parent/grant-consent", headers={"User-Agent": "TestCTOAgent"})
    assert resp.status_code == 200
    
    # Reload parent and check state
    db.session.refresh(parent)
    assert parent.consent_granted is True
    assert parent.consent_timestamp is not None
    
    # Assert immutable log entry exists
    log = ConsentAuditLog.query.filter_by(parent_id=parent.id).first()
    assert log is not None
    assert log.consent_type == "DPDP_2023_PARENTAL_CONSENT"
    assert log.policy_version == "v2026.1"
    assert log.user_agent == "TestCTOAgent"

def test_sibling_resolving_avatar_payload(client, db):
    """Sibling selection cards payload must contain the avatar_emoji parameter."""
    teacher = _make_teacher(db)
    course = CourseClass(grade_level=9, subject="Science", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()
    
    batch = Batch(name="Physics Class", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()
    
    # Create two students with identical DOB and parent phone (siblings/twins)
    s1 = _make_student_profile(db, "Tommy Twin", "2012-05-10", "9876543210", batch.id)
    s2 = _make_student_profile(db, "Timmy Twin", "2012-05-10", "9876543210", batch.id)
    s1.avatar_emoji = "🐯"
    db.session.commit()
    
    # Call student login with twin parameters to trigger selection payload
    payload = {
        "parent_phone": "9876543210",
        "date_of_birth": "2012-05-10"
    }
    resp = client.post("/api/auth/student/login", json=payload)
    assert resp.status_code == 200
    data = resp.get_json()
    
    assert data["requires_name_selection"] is True
    assert len(data["students"]) == 2
    
    # Confirm emojis are passed down
    student_map = {s["name"]: s["avatar_emoji"] for s in data["students"]}
    assert student_map["Tommy Twin"] == "🐯"
    assert student_map["Timmy Twin"] == "🎓"  # Fallback emoji

def test_parent_update_child_avatar(client, db):
    """Parents can update a student profile's avatar emoji."""
    parent = _make_parent(db)
    teacher = _make_teacher(db)
    course = CourseClass(grade_level=9, subject="Science", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()
    
    batch = Batch(name="Class A", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()
    
    # Link child to parent
    child = _make_student_profile(db, "Child Profile", "2012-05-10", "9876543210", batch.id, parent_id=parent.id)
    db.session.commit()
    
    _login_as(client, parent)
    
    # Post custom avatar emoji
    payload = {"avatar_emoji": "🦁"}
    resp = client.post(f"/api/parent/student/{child.id}/avatar", json=payload)
    assert resp.status_code == 200
    
    db.session.refresh(child)
    assert child.avatar_emoji == "🦁"
