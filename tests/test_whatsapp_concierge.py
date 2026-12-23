"""
Integration tests for TutorTrack AI WhatsApp-First Parent Concierge.
Verifies Gupshup webhook signature validation, interactive chatbot commands,
and automated dispatches for attendance, exam scores, and teacher replies.
"""
import datetime
import hashlib
import hmac
import json
import uuid
from werkzeug.security import generate_password_hash

from app import (
    User, CourseClass, Batch, StudentProfile, ClassSession,
    Attendance, Exam, Score, FeeLedger, _generate_family_code
)
from app.models.misc import ParentInteraction
from app.services.whatsapp_service import whatsapp_service


TEST_SECRET = "gupshup_test_secret_xyz123"


def _make_teacher(db, username="teacher_wa@test.com"):
    teacher = User(
        username=username,
        display_name="Sharma Sir",
        password_hash=generate_password_hash("pass1234"),
        role="teacher",
        plan_type="enterprise",
        is_verified=True,
        is_approved=True,
        ai_credits=20,
    )
    db.session.add(teacher)
    db.session.flush()
    return teacher


def _make_student(db, batch_id, name, parent_phone, access_token=None):
    sp = StudentProfile(
        name=name,
        batch_id=batch_id,
        parent_phone=parent_phone,
        access_token=access_token or uuid.uuid4().hex,
        family_access_code=_generate_family_code(),
        account_status="active",
    )
    db.session.add(sp)
    db.session.flush()
    return sp


def _login_as(client, user):
    from flask import g
    g.pop('_login_user', None)
    with client.session_transaction() as sess:
        sess.clear()
        sess["_user_id"] = str(user.id)
        sess["_fresh"] = True


def _signed_webhook_post(client, payload_dict, secret=TEST_SECRET, invalid_sig=False):
    payload_bytes = json.dumps(payload_dict).encode("utf-8")
    if invalid_sig:
        sig = "sha256=invalid_signature_hash_value"
    else:
        sig = "sha256=" + hmac.new(
            secret.encode("utf-8"), payload_bytes, hashlib.sha256
        ).hexdigest()

    return client.post(
        "/api/whatsapp/webhook",
        data=payload_bytes,
        headers={"x-hub-signature-256": sig, "Content-Type": "application/json"},
    )


def test_gupshup_webhook_signature_rejection(client, monkeypatch):
    """Requests with invalid HMAC signature must be rejected with 403."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    payload = {
        "type": "message",
        "payload": {"source": "919876543210", "payload": {"text": "hi"}},
    }
    resp = _signed_webhook_post(client, payload, invalid_sig=True)
    assert resp.status_code == 403


def test_gupshup_webhook_unknown_number(client, monkeypatch, db):
    """Inbound messages from unlinked numbers receive invite guidance."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    payload = {
        "type": "message",
        "payload": {"source": "919999999999", "payload": {"text": "Hello"}},
    }
    resp = _signed_webhook_post(client, payload)
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}


def test_gupshup_webhook_concierge_menu(client, monkeypatch, db):
    """Linked parent sending MENU or HI receives the 5-point concierge menu."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    teacher = _make_teacher(db, "menu_teacher@test.com")
    course = CourseClass(grade_level=10, subject="Mathematics", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Morning Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    _make_student(
        db,
        batch_id=batch.id,
        name="Rohan Verma",
        parent_phone="+919876543210",
        access_token="tok_rohan_123",
    )
    db.session.commit()

    captured_replies = []
    from blueprints import whatsapp_api
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: captured_replies.append((dest, text)))

    payload = {
        "type": "message",
        "payload": {"source": "919876543210", "payload": {"text": "MENU"}},
    }
    resp = _signed_webhook_post(client, payload)
    assert resp.status_code == 200
    assert len(captured_replies) == 1
    dest, text = captured_replies[0]
    assert dest == "919876543210"
    assert "Rohan Verma" in text
    assert "ATTENDANCE" in text
    assert "SCORES" in text
    assert "FEES" in text
    assert "REPORT" in text
    assert "ASK" in text

    # Also verify modern Meta WhatsApp Cloud API payload format sends interactive concierge menu
    captured_menus = []
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_parent_concierge_menu",
        lambda to_phone, student_name, batch_name, has_multiple_students=False, **kwargs: captured_menus.append(
            (to_phone, student_name)
        ) or True
    )
    meta_payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "1363781325599149",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "messages": [{
                        "from": "919876543210",
                        "id": "wamid.HBgMOTE...",
                        "timestamp": "1794929788",
                        "text": {"body": "MENU"},
                        "type": "text",
                    }]
                },
            }],
        }],
    }
    resp2 = _signed_webhook_post(client, meta_payload)
    assert resp2.status_code == 200
    assert len(captured_menus) == 1
    dest2, name2 = captured_menus[0]
    assert "9876543210" in dest2
    assert name2 == "Rohan Verma"


def test_gupshup_webhook_attendance_query(client, monkeypatch, db):
    """Parent sending '1' or 'ATTENDANCE' receives attendance summary."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    teacher = _make_teacher(db, "att_teacher@test.com")
    course = CourseClass(grade_level=10, subject="Physics", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Physics Batch A", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = _make_student(
        db,
        batch_id=batch.id,
        name="Ananya Sen",
        parent_phone="+919846001122",
        access_token="tok_ananya_456",
    )

    # Create 2 sessions: 1 present, 1 absent
    s1 = ClassSession(batch_id=batch.id, date=datetime.date(2026, 11, 10), label="Optics 1")
    s2 = ClassSession(batch_id=batch.id, date=datetime.date(2026, 11, 12), label="Optics 2")
    db.session.add_all([s1, s2])
    db.session.flush()

    att1 = Attendance(session_id=s1.id, student_id=student.id, is_present=True)
    att2 = Attendance(session_id=s2.id, student_id=student.id, is_present=False)
    db.session.add_all([att1, att2])
    db.session.commit()

    captured_replies = []
    from blueprints import whatsapp_api
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: captured_replies.append((dest, text)))

    payload = {
        "type": "message",
        "payload": {"source": "919846001122", "payload": {"text": "1"}},
    }
    resp = _signed_webhook_post(client, payload)
    assert resp.status_code == 200
    assert len(captured_replies) == 1
    _, text = captured_replies[0]
    assert "Attendance Summary for Ananya Sen" in text
    assert "50%" in text
    assert "1/2 classes attended" in text


def test_gupshup_webhook_scores_query(client, monkeypatch, db):
    """Parent sending '2' or 'SCORES' receives exam marks breakdown."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    teacher = _make_teacher(db, "score_teacher@test.com")
    course = CourseClass(grade_level=12, subject="Chemistry", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Organic Chem", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = _make_student(
        db,
        batch_id=batch.id,
        name="Kabir Das",
        parent_phone="+919811223344",
        access_token="tok_kabir_789",
    )

    exam = Exam(batch_id=batch.id, name="Unit Test 1: Aldehydes", total_marks=25, date=datetime.date(2026, 11, 14))
    db.session.add(exam)
    db.session.flush()

    sc = Score(exam_id=exam.id, student_id=student.id, marks_obtained=23)
    db.session.add(sc)
    db.session.commit()

    captured_replies = []
    from blueprints import whatsapp_api
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: captured_replies.append((dest, text)))

    payload = {
        "type": "message",
        "payload": {"source": "919811223344", "payload": {"text": "SCORES"}},
    }
    resp = _signed_webhook_post(client, payload)
    assert resp.status_code == 200
    assert len(captured_replies) == 1
    _, text = captured_replies[0]
    assert "Unit Test 1: Aldehydes" in text
    assert "23/25" in text
    assert "92.0%" in text


def test_gupshup_webhook_fees_query(client, monkeypatch, db):
    """Parent sending '3' or 'FEES' receives pending balance and UPI pay link."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    teacher = _make_teacher(db, "fees_teacher@test.com")
    course = CourseClass(grade_level=9, subject="Biology", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Bio Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = _make_student(
        db,
        batch_id=batch.id,
        name="Dia Mirza",
        parent_phone="+919876540001",
        access_token="tok_dia_001",
    )

    teacher.upi_id = "biotutor@okaxis"
    # Create unpaid fee: tied to the child's profile, amount in whole rupees
    # (plan A1 + A2; the old test stored the profile id in student_id and
    # paise in amount_due, which hid both bugs).
    fee = FeeLedger(
        student_profile_id=student.id,
        class_id=course.id,
        amount_due=1500,
        month_year="November 2026",
        status="unpaid",
    )
    db.session.add(fee)
    db.session.commit()

    captured_replies = []
    from blueprints import whatsapp_api
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: captured_replies.append((dest, text)))

    payload = {
        "type": "message",
        "payload": {"source": "919876540001", "payload": {"text": "FEES"}},
    }
    resp = _signed_webhook_post(client, payload)
    assert resp.status_code == 200
    assert len(captured_replies) == 1
    _, text = captured_replies[0]
    assert "₹1,500" in text
    assert "November 2026" in text
    assert "upi://pay?pa=biotutor@okaxis" in text
    assert "payments@tutortrack" not in text
    assert "portal/p/tok_dia_001" in text


def test_gupshup_webhook_ask_teacher(client, monkeypatch, db):
    """Parent sending a query creates ParentInteraction and confirms to parent."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    teacher = _make_teacher(db, "ask_teacher@test.com")
    course = CourseClass(grade_level=8, subject="Science", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Science Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = _make_student(
        db,
        batch_id=batch.id,
        name="Vikram Seth",
        parent_phone="+919876540002",
        access_token="tok_vikram_002",
    )
    db.session.commit()

    captured_replies = []
    from blueprints import whatsapp_api
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: captured_replies.append((dest, text)))

    payload = {
        "type": "message",
        "payload": {
            "source": "919876540002",
            "payload": {"text": "5 Will there be test preparation class this weekend?"},
        },
    }
    resp = _signed_webhook_post(client, payload)
    assert resp.status_code == 200

    # Verify ParentInteraction was created
    interaction = ParentInteraction.query.filter_by(student_id=student.id).first()
    assert interaction is not None
    assert "Will there be test preparation class this weekend?" in interaction.message
    assert interaction.category == "whatsapp"
    assert interaction.is_resolved is False

    assert len(captured_replies) == 1
    _, text = captured_replies[0]
    assert "Sharma Sir" in text
    assert "Will there be test preparation class this weekend?" in text


def test_attendance_dispatches_whatsapp_absent_alert(client, monkeypatch, db):
    """When a student is marked absent, whatsapp absent alert is dispatched."""
    teacher = _make_teacher(db, "att_dispatch_teacher@test.com")
    course = CourseClass(grade_level=10, subject="Math", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Math Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student_present = _make_student(
        db, batch_id=batch.id, name="Aarav Present", parent_phone="+919800000001"
    )
    _make_student(
        db, batch_id=batch.id, name="Ishaan Absent", parent_phone="+919800000002"
    )

    session = ClassSession(batch_id=batch.id, date=datetime.date(2026, 11, 16), label="Trig")
    db.session.add(session)
    db.session.commit()

    dispatched_alerts = []
    monkeypatch.setattr(
        whatsapp_service,
        "send_attendance_absent_alert",
        lambda to_number, parent_name, student_name, date_str, class_name, teacher_or_institute: (
            dispatched_alerts.append((to_number, student_name, date_str, class_name)) or True
        ),
    )

    _login_as(client, teacher)
    # Post attendance: only Aarav is present, Ishaan is absent
    resp = client.post(
        f"/session/{session.id}/attendance",
        data={"present": [str(student_present.id)]},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert len(dispatched_alerts) == 1
    to_num, s_name, d_str, c_name = dispatched_alerts[0]
    assert to_num == "+919800000002"
    assert s_name == "Ishaan Absent"
    assert c_name == "Math"


def test_exam_dispatches_whatsapp_result(client, monkeypatch, db):
    """When teacher saves exam marks, exam result published alert is dispatched."""
    teacher = _make_teacher(db, "exam_dispatch_teacher@test.com")
    course = CourseClass(grade_level=11, subject="History", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="History Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = _make_student(
        db, batch_id=batch.id, name="Maya Patel", parent_phone="+919800000003"
    )

    exam = Exam(batch_id=batch.id, name="Mughal Empire Test", total_marks=50, date=datetime.date(2026, 11, 16))
    db.session.add(exam)
    db.session.commit()

    dispatched_scores = []
    monkeypatch.setattr(
        whatsapp_service,
        "send_exam_result_published",
        lambda to_number, parent_name, student_name, exam_title, marks_obtained, total_marks, percentage, remark_or_link: (
            dispatched_scores.append((to_number, student_name, marks_obtained, total_marks, percentage)) or True
        ),
    )

    _login_as(client, teacher)
    resp = client.post(
        f"/batch/{batch.id}/grade/{exam.id}",
        data={f"marks_{student.id}": "45"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert len(dispatched_scores) == 1
    to_num, s_name, marks, total, pct = dispatched_scores[0]
    assert to_num == "+919800000003"
    assert s_name == "Maya Patel"
    assert marks == "45.0"
    assert total == "50"
    assert pct == "90.0"


def test_teacher_reply_dispatches_whatsapp(client, monkeypatch, db):
    """When teacher replies to a parent interaction, reply is sent via WhatsApp."""
    teacher = _make_teacher(db, "reply_teacher@test.com")
    course = CourseClass(grade_level=7, subject="English", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="English Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = _make_student(
        db, batch_id=batch.id, name="Tara Rao", parent_phone="+919800000004"
    )

    interaction = ParentInteraction(
        student_id=student.id,
        parent_id=teacher.id,
        teacher_id=teacher.id,
        category="whatsapp",
        message="Can Tara get extra grammar worksheets?",
        is_resolved=False,
    )
    db.session.add(interaction)
    db.session.commit()

    dispatched_replies = []
    monkeypatch.setattr(
        whatsapp_service,
        "send_teacher_interaction_reply",
        lambda to_number, parent_name, student_name, teacher_name, reply_text: (
            dispatched_replies.append((to_number, student_name, teacher_name, reply_text)) or True
        ),
    )

    _login_as(client, teacher)
    resp = client.post(
        f"/teacher/interaction/{interaction.id}/reply",
        data={"reply": "Yes, I will hand them to Tara in tomorrow's class!"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert len(dispatched_replies) == 1
    to_num, s_name, t_name, r_text = dispatched_replies[0]
    assert to_num == "+919800000004"
    assert s_name == "Tara Rao"
    assert "Sharma Sir" in t_name
    assert "Yes, I will hand them to Tara" in r_text


def test_send_student_access_link_endpoint(client, monkeypatch, db):
    """Teacher can trigger send_student_access_link and get back WhatsApp URL and status."""
    teacher = _make_teacher(db, "link_teacher@test.com")
    course = CourseClass(grade_level=9, subject="Science", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Science Batch 1", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    # Create student without access token to test auto-generation
    student = _make_student(
        db, batch_id=batch.id, name="Karan Mehra", parent_phone="9876543210", access_token=""
    )
    student.access_token = None
    db.session.commit()

    dispatched = []
    monkeypatch.setattr(
        whatsapp_service,
        "send_parent_class_invite",
        lambda to_number, parent_name, teacher_name, student_name, invite_code_or_link: (
            dispatched.append((to_number, student_name, invite_code_or_link)) or True
        ),
    )

    _login_as(client, teacher)
    resp = client.post(
        "/api/whatsapp/send_access_link",
        json={"student_id": student.id, "phone_number": "9876543210"},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["phone"] == "919876543210"
    assert "wa.me/919876543210" in data["wa_url"]
    assert data["access_token"] is not None
    assert len(data["access_token"]) > 10

    # Ensure DB access token was saved
    updated_student = db.session.get(StudentProfile, student.id)
    assert updated_student.access_token == data["access_token"]
    assert len(dispatched) == 1
    to_num, s_name, link = dispatched[0]
    assert to_num == "919876543210"
    assert s_name == "Karan Mehra"
    assert data["access_token"] in link


def test_send_student_access_link_unauthorized(client, monkeypatch, db):
    """A teacher cannot send access link for a student belonging to another teacher."""
    teacher_a = _make_teacher(db, "teacher_a@test.com")
    teacher_b = _make_teacher(db, "teacher_b@test.com")

    course = CourseClass(grade_level=10, subject="Math", user_id=teacher_a.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Batch A", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = _make_student(
        db, batch_id=batch.id, name="Student A", parent_phone="+919800000099"
    )
    db.session.commit()

    _login_as(client, teacher_b)
    resp = client.post(
        "/api/whatsapp/send_access_link",
        json={"student_id": student.id, "phone_number": "+919800000099"},
    )
    assert resp.status_code == 403


def test_conversational_components_slash_commands(client, monkeypatch, db):
    """WhatsApp slash commands (/attendance, /scores, /fees, /report, /menu) work smoothly."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    teacher = _make_teacher(db, "slash_teacher@test.com")
    course = CourseClass(grade_level=10, subject="Biology", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Bio Batch 1", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = _make_student(
        db,
        batch_id=batch.id,
        name="Pooja Hegde",
        parent_phone="+919988776655",
        access_token="tok_pooja_999",
    )
    s1 = ClassSession(batch_id=batch.id, date=datetime.date(2026, 11, 15), label="Genetics")
    db.session.add(s1)
    db.session.flush()
    att = Attendance(session_id=s1.id, student_id=student.id, is_present=True)
    db.session.add(att)
    db.session.commit()

    captured_replies = []
    from blueprints import whatsapp_api
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: captured_replies.append((dest, text)))

    # 1. /attendance
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919988776655", "payload": {"text": "/attendance"}},
    })
    assert resp.status_code == 200
    assert any("Attendance Summary for Pooja Hegde" in t[1] for t in captured_replies)

    # 2. /scores
    captured_replies.clear()
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919988776655", "payload": {"text": "/scores"}},
    })
    assert resp.status_code == 200
    assert any("Recent Exam Scores" in t[1] or "No exam scores recorded" in t[1] for t in captured_replies)

    # 3. /fees
    captured_replies.clear()
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919988776655", "payload": {"text": "/fees"}},
    })
    assert resp.status_code == 200
    assert any("Fee Status" in t[1] or "fully paid" in t[1] for t in captured_replies)

    # 4. /report
    captured_replies.clear()
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919988776655", "payload": {"text": "/report"}},
    })
    assert resp.status_code == 200
    assert any("Monthly Academic Progress" in t[1] for t in captured_replies)

    # 5. /menu
    captured_replies.clear()
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919988776655", "payload": {"text": "/menu"}},
    })
    assert resp.status_code == 200
    assert any("The Tutor Track Parent Concierge" in t[1] for t in captured_replies)


def test_conversational_components_ice_breakers(client, monkeypatch, db):
    """WhatsApp ice breakers (Check Attendance, View Exam Scores, Check Fee Dues) trigger correct flows."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    teacher = _make_teacher(db, "ice_teacher@test.com")
    course = CourseClass(grade_level=11, subject="Economics", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Econ Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    _make_student(
        db,
        batch_id=batch.id,
        name="Arjun Kapoor",
        parent_phone="+919123456780",
        access_token="tok_arjun_888",
    )
    db.session.commit()

    captured_replies = []
    from blueprints import whatsapp_api
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: captured_replies.append((dest, text)))

    # Ice Breaker 1: "Check Attendance"
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919123456780", "payload": {"text": "Check Attendance"}},
    })
    assert resp.status_code == 200
    assert any("Attendance Summary for Arjun Kapoor" in t[1] for t in captured_replies)

    # Ice Breaker 2: "View Exam Scores"
    captured_replies.clear()
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919123456780", "payload": {"text": "View Exam Scores"}},
    })
    assert resp.status_code == 200
    assert any("exam scores" in t[1].lower() for t in captured_replies)

    # Ice Breaker 3: "Check Fee Dues"
    captured_replies.clear()
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919123456780", "payload": {"text": "Check Fee Dues"}},
    })
    assert resp.status_code == 200
    assert any("Fee Status" in t[1] or "fully paid" in t[1] for t in captured_replies)

    # Ice Breaker 4: "Academic Progress & Menu"
    captured_replies.clear()
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919123456780", "payload": {"text": "Academic Progress & Menu"}},
    })
    assert resp.status_code == 200
    assert any("Monthly Academic Progress" in t[1] for t in captured_replies)


def test_conversational_components_ask_and_unknown(client, monkeypatch, db):
    """Bare /ask explains syntax, /ask <query> forwards to teacher, and unknown /command guides user."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    teacher = _make_teacher(db, "ask_teacher@test.com")
    course = CourseClass(grade_level=9, subject="Science", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Sci Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    _make_student(
        db,
        batch_id=batch.id,
        name="Tara Sutaria",
        parent_phone="+919555444333",
        access_token="tok_tara_777",
    )
    db.session.commit()

    captured_replies = []
    from blueprints import whatsapp_api
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: captured_replies.append((dest, text)))

    # Bare /ask
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919555444333", "payload": {"text": "/ask"}},
    })
    assert resp.status_code == 200
    assert any("To send a question to your instructor" in t[1] for t in captured_replies)

    # /ask with actual question
    captured_replies.clear()
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919555444333", "payload": {"text": "/ask When does the next term start?"}},
    })
    assert resp.status_code == 200
    assert any("When does the next term start?" in t[1] for t in captured_replies)

    # Unknown slash command
    captured_replies.clear()
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {"source": "919555444333", "payload": {"text": "/nonexistent_action"}},
    })
    assert resp.status_code == 200
    assert any("Unknown command" in t[1] for t in captured_replies)


def test_conversational_components_api(client, monkeypatch, db):
    """Admin API endpoints for getting and setting conversational components."""
    admin = User(
        username="admin_wa@test.com",
        display_name="Admin",
        password_hash=generate_password_hash("pass1234"),
        role="admin",
        is_verified=True,
        is_approved=True,
    )
    teacher = _make_teacher(db, "teacher_wa_comp@test.com")
    db.session.add(admin)
    db.session.commit()

    # Teacher can GET components
    _login_as(client, teacher)
    get_resp = client.get("/api/whatsapp/conversational_components")
    assert get_resp.status_code == 200
    assert get_resp.get_json()["success"] is True

    # Teacher cannot POST (configure) components - 403
    post_resp = client.post("/api/whatsapp/conversational_components", json={})
    assert post_resp.status_code == 403

    # Admin can POST
    _login_as(client, admin)
    post_resp2 = client.post("/api/whatsapp/conversational_components", json={})
    assert post_resp2.status_code == 200
    assert post_resp2.get_json()["success"] is True


