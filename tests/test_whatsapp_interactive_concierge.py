"""
Unit and integration tests for Meta WhatsApp Cloud API (v25.0) Interactive List Message,
Quick Main Menu Reply Button, and Stateful Parent Concierge Bot.
"""
import hashlib
import hmac
import json
import time
import pytest
from werkzeug.security import generate_password_hash

from app import (
    User, CourseClass, Batch, StudentProfile, _generate_family_code
)
from app.models.misc import ParentInteraction
from app.services.whatsapp_service import (
    WhatsAppService,
    ParentConversationStateManager,
    parent_state_manager,
    validate_interactive_list_constraints,
)
from blueprints import whatsapp_api

TEST_SECRET = "gupshup_test_secret_xyz123"


def _make_teacher(db, username="interactive_teacher@test.com"):
    teacher = User(
        username=username,
        display_name="Sharma Sir",
        password_hash=generate_password_hash("pass1234"),
        role="teacher",
        plan_type="enterprise",
        is_verified=True,
        is_approved=True,
    )
    db.session.add(teacher)
    db.session.flush()
    return teacher


def _make_student(db, batch_id, name, parent_phone, access_token=None):
    sp = StudentProfile(
        name=name,
        batch_id=batch_id,
        parent_phone=parent_phone,
        access_token=access_token or "tok_" + name.lower().replace(" ", "_"),
        family_access_code=_generate_family_code(),
        account_status="active",
    )
    db.session.add(sp)
    db.session.flush()
    return sp


def _signed_webhook_post(client, payload_dict, secret=TEST_SECRET):
    payload_bytes = json.dumps(payload_dict).encode("utf-8")
    sig = "sha256=" + hmac.new(
        secret.encode("utf-8"), payload_bytes, hashlib.sha256
    ).hexdigest()

    return client.post(
        "/api/whatsapp/webhook",
        data=payload_bytes,
        headers={"x-hub-signature-256": sig, "Content-Type": "application/json"},
    )


def test_character_limits_and_validation():
    """Validate character constraints for sections, rows, descriptions, and CTA buttons."""
    svc = WhatsAppService()

    # Default payload (single student)
    payload_single = svc.build_parent_concierge_menu_payload(
        to_phone="919876543210",
        student_name="Rohan Verma",
        batch_name="Grade 10 Math",
        has_multiple_students=False,
    )
    action = payload_single["interactive"]["action"]
    assert len(action["button"]) <= 20
    assert action["button"] == "Select an Option"

    sections = action["sections"]
    assert len(sections) == 3
    for sec in sections:
        assert len(sec["title"]) <= 24, f"Section title '{sec['title']}' exceeds 24 chars"
        for r in sec["rows"]:
            assert len(r["title"]) <= 24, f"Row title '{r['title']}' exceeds 24 chars"
            assert len(r["description"]) <= 72, f"Row description '{r['description']}' exceeds 72 chars"

    # Multi-student payload includes Switch Student row
    payload_multi = svc.build_parent_concierge_menu_payload(
        to_phone="919876543210",
        student_name="Rohan Verma",
        batch_name="Grade 10 Math",
        has_multiple_students=True,
    )
    sec3_rows = payload_multi["interactive"]["action"]["sections"][2]["rows"]
    switch_rows = [r for r in sec3_rows if r["id"] == "cmd_switch_student"]
    assert len(switch_rows) == 1
    assert switch_rows[0]["title"] == "Switch Student"
    assert switch_rows[0]["description"] == "Change active child or subject batch"

    # Button reply payload validation
    btn_payload = svc.build_with_menu_button_payload(
        to_phone="919876543210",
        body_text="Attendance Rate: 95%",
    )
    btn = btn_payload["interactive"]["action"]["buttons"][0]
    assert btn["reply"]["id"] == "cmd_menu"
    assert btn["reply"]["title"] == "Main Menu"
    assert len(btn["reply"]["title"]) <= 20

    # Test validator directly with invalid lengths
    with pytest.raises(ValueError, match="exceeds 20 characters"):
        validate_interactive_list_constraints(
            sections=sections,
            button_text="This button text is far too long for WhatsApp",
        )

    with pytest.raises(ValueError, match="exceeds 24 characters"):
        validate_interactive_list_constraints(
            sections=[{"title": "This section title is way too long for Meta", "rows": []}],
            button_text="Options",
        )


def test_parent_conversation_state_manager_ttl():
    """Test state machine TTL expiration and session transitions."""
    mgr = ParentConversationStateManager(ttl_seconds=1)  # 1 second TTL for test
    mgr.clear()

    mgr.set_state("919876543210", ParentConversationStateManager.STATE_AWAITING_TEACHER_QUERY)
    assert mgr.get_state("919876543210") == ParentConversationStateManager.STATE_AWAITING_TEACHER_QUERY

    # Wait for TTL to expire
    time.sleep(1.1)
    assert mgr.get_state("919876543210") == ParentConversationStateManager.STATE_IDLE

    # Active student ID is retained across transitions
    mgr.set_active_student_id("919876543210", 42)
    assert mgr.get_active_student_id("919876543210") == 42
    mgr.set_state("919876543210", ParentConversationStateManager.STATE_AWAITING_LEAVE_REASON)
    assert mgr.get_active_student_id("919876543210") == 42


def test_webhook_interactive_list_and_button_reply(client, monkeypatch, db):
    """Verify webhook correctly extracts list_reply and button_reply from Meta v25.0 payload."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    parent_state_manager.clear()

    teacher = _make_teacher(db, "meta_teacher@test.com")
    course = CourseClass(grade_level=10, subject="Mathematics", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Morning Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    _make_student(db, batch.id, "Aarav Sharma", "+919876543210")
    db.session.commit()

    captured_buttons = []
    captured_menus = []
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_with_menu_button",
        lambda to_phone, body_text, **kwargs: captured_buttons.append((to_phone, body_text)) or True
    )
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_parent_concierge_menu",
        lambda to_phone, student_name, batch_name, has_multiple_students=False, **kwargs: captured_menus.append(
            (to_phone, student_name, batch_name, has_multiple_students)
        ) or True
    )

    # 1. Simulate Meta Interactive List Reply for Attendance
    meta_list_payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "1363781325599149",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "messages": [{
                        "from": "919876543210",
                        "id": "wamid.LIST123",
                        "timestamp": "1794929788",
                        "type": "interactive",
                        "interactive": {
                            "type": "list_reply",
                            "list_reply": {
                                "id": "cmd_attendance",
                                "title": "Attendance",
                                "description": "Check attendance rate & recent classes",
                            },
                        },
                    }],
                },
            }],
        }],
    }
    resp = _signed_webhook_post(client, meta_list_payload)
    assert resp.status_code == 200
    assert len(captured_buttons) == 1
    to_phone, body = captured_buttons[0]
    assert "Attendance Summary for Aarav Sharma" in body

    # 2. Simulate Meta Interactive Button Reply for Main Menu
    meta_btn_payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "1363781325599149",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "messages": [{
                        "from": "919876543210",
                        "id": "wamid.BTN123",
                        "timestamp": "1794929789",
                        "type": "interactive",
                        "interactive": {
                            "type": "button_reply",
                            "button_reply": {
                                "id": "cmd_menu",
                                "title": "Main Menu",
                            },
                        },
                    }],
                },
            }],
        }],
    }
    resp2 = _signed_webhook_post(client, meta_btn_payload)
    assert resp2.status_code == 200
    assert len(captured_menus) == 1
    to_phone, s_name, b_name, has_multi = captured_menus[0]
    assert s_name == "Aarav Sharma"
    assert has_multi is False


def test_stateful_ask_teacher_transition(client, monkeypatch, db):
    """Verify stateful AWAITING_TEACHER_QUERY flow: cmd_ask -> intake prompt -> parent text -> forwarded to tutor."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    parent_state_manager.clear()

    teacher = _make_teacher(db, "ask_flow_teacher@test.com")
    course = CourseClass(grade_level=11, subject="Physics", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Mechanics", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = _make_student(db, batch.id, "Isha Nair", "+919812345678")
    db.session.commit()

    captured_replies = []
    captured_buttons = []
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: captured_replies.append((dest, text)))
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_with_menu_button",
        lambda to_phone, body_text, **kwargs: captured_buttons.append((to_phone, body_text)) or True
    )

    # Step 1: Parent taps "Ask the Teacher" (cmd_ask)
    list_reply_payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "1363781325599149",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "messages": [{
                        "from": "919812345678",
                        "id": "wamid.ASK1",
                        "timestamp": "1794929800",
                        "type": "interactive",
                        "interactive": {
                            "type": "list_reply",
                            "list_reply": {
                                "id": "cmd_ask",
                                "title": "Ask the Teacher",
                            },
                        },
                    }],
                },
            }],
        }],
    }
    resp = _signed_webhook_post(client, list_reply_payload)
    assert resp.status_code == 200
    assert parent_state_manager.get_state("919812345678") == ParentConversationStateManager.STATE_AWAITING_TEACHER_QUERY
    assert any("Type your question or message for the teacher below" in t[1] for t in captured_replies)

    # Step 2: Parent sends the actual question as a follow-up text message
    text_payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "1363781325599149",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "messages": [{
                        "from": "919812345678",
                        "id": "wamid.ASK2",
                        "timestamp": "1794929805",
                        "type": "text",
                        "text": {"body": "Will there be extra doubt clearing on Saturday?"},
                    }],
                },
            }],
        }],
    }
    resp2 = _signed_webhook_post(client, text_payload)
    assert resp2.status_code == 200

    # Verify state reset to IDLE
    assert parent_state_manager.get_state("919812345678") == ParentConversationStateManager.STATE_IDLE

    # Verify interaction saved in database
    interaction = ParentInteraction.query.filter_by(student_id=student.id).first()
    assert interaction is not None
    assert "Will there be extra doubt clearing on Saturday?" in interaction.message
    assert interaction.category == "whatsapp"

    # Verify confirmation sent via send_with_menu_button
    assert len(captured_buttons) == 1
    assert "Sharma Sir" in captured_buttons[0][1]
    assert "Will there be extra doubt clearing on Saturday?" in captured_buttons[0][1]


def test_stateful_leave_reporting_transition(client, monkeypatch, db):
    """Verify stateful AWAITING_LEAVE_REASON flow: cmd_leave -> prompt -> parent text -> leave notice logged."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    parent_state_manager.clear()

    teacher = _make_teacher(db, "leave_flow_teacher@test.com")
    course = CourseClass(grade_level=12, subject="Chemistry", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Organic Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = _make_student(db, batch.id, "Dev Patel", "+919877777777")
    db.session.commit()

    captured_replies = []
    captured_buttons = []
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: captured_replies.append((dest, text)))
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_with_menu_button",
        lambda to_phone, body_text, **kwargs: captured_buttons.append((to_phone, body_text)) or True
    )

    # Step 1: Parent taps "Report Absence" (cmd_leave)
    list_reply_payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "1363781325599149",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "messages": [{
                        "from": "919877777777",
                        "id": "wamid.LEAVE1",
                        "timestamp": "1794929810",
                        "type": "interactive",
                        "interactive": {
                            "type": "list_reply",
                            "list_reply": {
                                "id": "cmd_leave",
                                "title": "Report Absence",
                            },
                        },
                    }],
                },
            }],
        }],
    }
    resp = _signed_webhook_post(client, list_reply_payload)
    assert resp.status_code == 200
    assert parent_state_manager.get_state("919877777777") == ParentConversationStateManager.STATE_AWAITING_LEAVE_REASON
    assert any("Please reply with the date(s) and reason for absence" in t[1] for t in captured_replies)

    # Step 2: Parent sends absence reason
    text_payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "1363781325599149",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "messages": [{
                        "from": "919877777777",
                        "id": "wamid.LEAVE2",
                        "timestamp": "1794929815",
                        "type": "text",
                        "text": {"body": "Tomorrow 20 Nov - high fever"},
                    }],
                },
            }],
        }],
    }
    resp2 = _signed_webhook_post(client, text_payload)
    assert resp2.status_code == 200

    # Verify state reset to IDLE
    assert parent_state_manager.get_state("919877777777") == ParentConversationStateManager.STATE_IDLE

    # Verify absence notice logged
    interaction = ParentInteraction.query.filter_by(student_id=student.id).first()
    assert interaction is not None
    assert "Tomorrow 20 Nov - high fever" in interaction.message
    assert interaction.category == "leave"

    # Verify confirmation sent via send_with_menu_button
    assert len(captured_buttons) == 1
    assert "Absence notice for *Dev Patel*" in captured_buttons[0][1]


def test_switch_student_flow(client, monkeypatch, db):
    """Verify switching active child when parent has multiple enrolled students."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    parent_state_manager.clear()

    teacher = _make_teacher(db, "switch_teacher@test.com")
    course1 = CourseClass(grade_level=9, subject="Science", user_id=teacher.id)
    course2 = CourseClass(grade_level=11, subject="Math", user_id=teacher.id)
    db.session.add_all([course1, course2])
    db.session.flush()

    batch1 = Batch(name="Class 9 Science", course_class_id=course1.id)
    batch2 = Batch(name="Class 11 Math", course_class_id=course2.id)
    db.session.add_all([batch1, batch2])
    db.session.flush()

    phone = "+919899001122"
    _make_student(db, batch1.id, "Ananya Roy", phone)
    student2 = _make_student(db, batch2.id, "Arya Roy", phone)
    db.session.commit()

    captured_lists = []
    captured_menus = []
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_student_selection_list",
        lambda to_phone, students, **kwargs: captured_lists.append((to_phone, students)) or True
    )
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_parent_concierge_menu",
        lambda to_phone, student_name, batch_name, has_multiple_students=False, **kwargs: captured_menus.append(
            (to_phone, student_name, batch_name, has_multiple_students)
        ) or True
    )

    # 1. Tap Switch Student
    resp = _signed_webhook_post(client, {
        "type": "message",
        "payload": {
            "source": "919899001122",
            "payload": {"id": "cmd_switch_student", "text": "Switch Student"},
        },
    })
    assert resp.status_code == 200
    assert len(captured_lists) == 1
    assert len(captured_lists[0][1]) == 2

    # 2. Select Student 2 (Arya Roy)
    resp2 = _signed_webhook_post(client, {
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "1363781325599149",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "messages": [{
                        "from": "919899001122",
                        "id": "wamid.SEL1",
                        "timestamp": "1794929825",
                        "type": "interactive",
                        "interactive": {
                            "type": "list_reply",
                            "list_reply": {
                                "id": f"select_student_{student2.id}",
                                "title": "Arya Roy",
                            },
                        },
                    }],
                },
            }],
        }],
    })
    assert resp2.status_code == 200
    assert parent_state_manager.get_active_student_id("919899001122") == student2.id
    assert len(captured_menus) == 1
    assert captured_menus[0][1] == "Arya Roy"
    assert captured_menus[0][3] is True  # has_multiple_students=True


def test_slash_and_asterisks_menu_triggers(client, monkeypatch, db):
    """Verify that sending '/', '*/*', or '*MENU*' routes to interactive menu instead of unknown command."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    parent_state_manager.clear()

    teacher = _make_teacher(db, "slash_teacher@test.com")
    course = CourseClass(grade_level=10, subject="Math", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Morning Batch", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    _make_student(db, batch.id, "Kavya S", "+919800112233")
    db.session.commit()

    captured_menus = []
    captured_buttons = []
    captured_texts = []
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_parent_concierge_menu",
        lambda to_phone, student_name, batch_name, has_multiple_students=False, **kwargs: captured_menus.append(
            (to_phone, student_name)
        ) or True
    )
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_with_menu_button",
        lambda to_phone, body_text, **kwargs: captured_buttons.append((to_phone, body_text)) or True
    )
    monkeypatch.setattr(
        whatsapp_api,
        "_reply_whatsapp",
        lambda to_phone, text: captured_texts.append((to_phone, text)) or True
    )

    def _send_text(msg_text):
        return _signed_webhook_post(client, {
            "object": "whatsapp_business_account",
            "entry": [{
                "id": "1363781325599149",
                "changes": [{
                    "field": "messages",
                    "value": {
                        "messaging_product": "whatsapp",
                        "messages": [{
                            "from": "919800112233",
                            "id": f"wamid.{time.time()}",
                            "timestamp": str(int(time.time())),
                            "type": "text",
                            "text": {"body": msg_text},
                        }],
                    },
                }],
            }],
        })

    # 1. Bare slash '/' must trigger interactive menu
    resp = _send_text("/")
    assert resp.status_code == 200
    assert len(captured_menus) == 1
    assert captured_menus[-1][1] == "Kavya S"
    assert len(captured_buttons) == 0  # Not treated as unknown command!
    assert len(captured_texts) == 0  # No fallback text sent because interactive succeeded

    # 2. Formatted '*/*' must also trigger interactive menu
    resp2 = _send_text("*/*")
    assert resp2.status_code == 200
    assert len(captured_menus) == 2
    assert len(captured_buttons) == 0

    # 3. Formatted '*MENU*' must trigger interactive menu
    resp3 = _send_text("*MENU*")
    assert resp3.status_code == 200
    assert len(captured_menus) == 3

    # 4. Actual unknown slash command like '/foo' should send helpful button message
    resp4 = _send_text("/foo")
    assert resp4.status_code == 200
    assert len(captured_buttons) == 1
    assert "Unknown command: */foo*" in captured_buttons[0][1]
    assert "Tap *Main Menu* below" in captured_buttons[0][1]
    assert "Type */* in this chat" not in captured_buttons[0][1]


def test_interactive_dispatch_falls_back_only_on_failure(client, monkeypatch, db):
    """Verify that text fallbacks are ONLY sent if Meta interactive send fails."""
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    parent_state_manager.clear()

    teacher = _make_teacher(db, "fallback_test_teacher@test.com")
    course = CourseClass(grade_level=10, subject="Math", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()

    batch = Batch(name="Batch A", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()

    student = _make_student(db, batch.id, "Test Child", "+919844455566")
    db.session.commit()

    captured_replies = []
    monkeypatch.setattr(
        whatsapp_api,
        "_reply_whatsapp",
        lambda dest, text: captured_replies.append((dest, text)) or True
    )

    # Case A: send_parent_concierge_menu succeeds -> NO _reply_whatsapp call
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_parent_concierge_menu",
        lambda *args, **kwargs: True
    )
    whatsapp_api._send_concierge_menu("919844455566", student, "Math Batch", False)
    assert len(captured_replies) == 0

    # Case B: send_parent_concierge_menu fails -> fallback _reply_whatsapp call
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_parent_concierge_menu",
        lambda *args, **kwargs: False
    )
    whatsapp_api._send_concierge_menu("919844455566", student, "Math Batch", False)
    assert len(captured_replies) == 1
    assert "The Tutor Track Parent Concierge for *Test Child*" in captured_replies[0][1]

    # Case C: send_with_menu_button succeeds -> NO _reply_whatsapp call
    captured_replies.clear()
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_with_menu_button",
        lambda *args, **kwargs: True
    )
    whatsapp_api._send_with_menu_button("919844455566", "Attendance is 98%")
    assert len(captured_replies) == 0

    # Case D: send_with_menu_button fails -> fallback _reply_whatsapp call
    monkeypatch.setattr(
        whatsapp_api.whatsapp_service,
        "send_with_menu_button",
        lambda *args, **kwargs: False
    )
    whatsapp_api._send_with_menu_button("919844455566", "Attendance is 98%")
    assert len(captured_replies) == 1
    assert captured_replies[0][1] == "Attendance is 98%"


def test_interactive_methods_return_false_without_meta_credentials(monkeypatch):
    """Ensure Meta interactive senders return False (never mock True) when credentials are missing."""
    monkeypatch.delenv("PHONE_NUMBER_ID", raising=False)
    monkeypatch.delenv("META_PHONE_NUMBER_ID", raising=False)
    monkeypatch.delenv("WHATSAPP_PHONE_NUMBER_ID", raising=False)
    monkeypatch.delenv("META_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("META_WHATSAPP_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("WHATSAPP_ACCESS_TOKEN", raising=False)

    svc = WhatsAppService()
    # 1. send_parent_concierge_menu must return False
    assert svc.send_parent_concierge_menu("+919876543210", "Aarav", "Class 10") is False

    # 2. send_with_menu_button must return False
    assert svc.send_with_menu_button("+919876543210", "Test text") is False

    # 3. send_student_selection_list must return False
    assert svc.send_student_selection_list("+919876543210", []) is False

