"""Tests for the Meta template set on the new WhatsApp account (Dec 2026)."""
import json

from app.services.whatsapp_service import WhatsAppService
from tests.test_whatsapp_concierge import (
    TEST_SECRET, _make_teacher, _make_student, _signed_webhook_post,
)
from app import CourseClass, Batch


def _capture_meta_sends(monkeypatch, svc):
    sent = []

    def fake_send(to_number, template_name, params, language_code="en", url_button_param=None):
        sent.append({
            "name": template_name, "params": params, "button": url_button_param,
        })
        return True

    monkeypatch.setenv("WHATSAPP_PROVIDER", "meta")
    monkeypatch.setattr(svc, "send_meta_template", fake_send)
    return sent


def test_family_code_welcome_leaves_code_out_of_template(monkeypatch):
    svc = WhatsAppService()
    sent = _capture_meta_sends(monkeypatch, svc)
    svc.send_student_family_code_welcome("9846000000", "Anand", "Rohan", "FAM-1234", institute_name="Angle")
    assert sent[0]["name"] == "student_family_code_welcome"
    assert sent[0]["params"] == ["Angle", "Rohan"]


def test_otp_fills_copy_code_button(monkeypatch):
    svc = WhatsAppService()
    sent = _capture_meta_sends(monkeypatch, svc)
    svc.send_parent_auth_otp("9846000000", "482913")
    assert sent[0]["params"] == ["482913"]
    assert sent[0]["button"] == "482913"


def test_extended_homework_uses_its_own_template(monkeypatch):
    svc = WhatsAppService()
    sent = _capture_meta_sends(monkeypatch, svc)
    svc.send_homework_extended_alert("9846000000", "Anand", "Rohan", "Worksheet 3", "24 Dec", "Maths")
    assert sent[0]["name"] == "homework_deadline_extended"


def test_referral_reward_uses_template(monkeypatch):
    svc = WhatsAppService()
    sent = _capture_meta_sends(monkeypatch, svc)
    svc.send_referral_reward_alert("9846000000", "Priya", "Rahul", 2, 6)
    assert sent[0]["name"] == "referral_reward_earned"
    assert sent[0]["params"] == ["Priya", "Rahul", "2", "6"]


def test_template_params_drop_line_breaks_and_long_spaces():
    clean = WhatsAppService.clean_template_param
    assert clean("Line one\nLine two\tend") == "Line one Line two end"
    assert "    " not in clean("a        b")
    assert clean("") == "-"


def test_meta_payload_includes_button_component(monkeypatch):
    svc = WhatsAppService()
    monkeypatch.setattr(svc, "_get_meta_config", lambda: ("123", "tok", "v22.0"))
    captured = {}

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"{}"

    def fake_urlopen(req, timeout=15):
        captured["body"] = json.loads(req.data.decode())
        return FakeResp()

    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert svc.send_meta_template("9846000000", "parent_auth_otp", ["111222"], url_button_param="111222")
    comps = captured["body"]["template"]["components"]
    assert comps[1] == {
        "type": "button", "sub_type": "url", "index": "0",
        "parameters": [{"type": "text", "text": "111222"}],
    }


def _setup_family(db, phone="+919812345678"):
    teacher = _make_teacher(db, "code_teacher@test.com")
    course = CourseClass(grade_level=8, subject="Maths", user_id=teacher.id)
    db.session.add(course)
    db.session.flush()
    batch = Batch(name="Evening", course_class_id=course.id)
    db.session.add(batch)
    db.session.flush()
    sp = _make_student(db, batch_id=batch.id, name="Rohan Kumar", parent_phone=phone)
    db.session.commit()
    return sp


def test_parent_reply_code_gets_family_code(client, monkeypatch, db):
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    sp = _setup_family(db)
    replies = []
    from blueprints import whatsapp_api
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: replies.append(text))

    payload = {"type": "message", "payload": {"source": "919812345678", "payload": {"text": "code"}}}
    resp = _signed_webhook_post(client, payload)
    assert resp.status_code == 200
    assert len(replies) == 1
    assert sp.family_access_code in replies[0]
    assert "Rohan Kumar" in replies[0]


def test_code_reply_from_unknown_number_reveals_nothing(client, monkeypatch, db):
    monkeypatch.setenv("GUPSHUP_WEBHOOK_SECRET", TEST_SECRET)
    sp = _setup_family(db)
    replies = []
    from blueprints import whatsapp_api
    monkeypatch.setattr(whatsapp_api, "_reply_whatsapp", lambda dest, text: replies.append(text))

    payload = {"type": "message", "payload": {"source": "919800000001", "payload": {"text": "CODE"}}}
    _signed_webhook_post(client, payload)
    assert all(sp.family_access_code not in r for r in replies)
