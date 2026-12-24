"""Unit tests for WhatsAppService and Gupshup template dispatching."""
from app.services.whatsapp_service import WhatsAppService


def test_clean_phone():
    svc = WhatsAppService()
    assert svc.clean_phone("+91 98460-00000") == "919846000000"
    assert svc.clean_phone("whatsapp:+919846000000") == "919846000000"
    assert svc.clean_phone("9846000000") == "919846000000"
    assert svc.clean_phone("+1 (555) 123-4567") == "15551234567"


def test_mock_template_dispatch(monkeypatch):
    monkeypatch.delenv("GUPSHUP_API_KEY", raising=False)
    monkeypatch.delenv("GUPSHUP_APP_NAME", raising=False)
    monkeypatch.delenv("GUPSHUP_SOURCE_NUMBER", raising=False)
    svc = WhatsAppService()
    assert svc.is_configured is False
    # In mock mode, should log and say nothing was sent
    assert svc.send_parent_auth_otp("9846000000", "123456") is False
    assert svc.send_parent_class_invite(
        "9846000000", "Anand", "Sharma Sir", "Rohan", "https://thetutortrack.com/login"
    ) is False
    assert svc.send_student_family_code_welcome(
        "9846000000", "Anand", "Rohan", "XYZ123", "https://thetutortrack.com/login"
    ) is False
    assert svc.send_fee_payment_reminder(
        "9846000000", "Anand", "Rohan", "1500", "November 2026", "upi://pay?pa=test@upi"
    ) is False
    assert svc.send_fee_payment_confirmed(
        "9846000000", "Anand", "Rohan", "1500", "November 2026", "PAY123"
    ) is False
    assert svc.send_homework_due_alert(
        "9846000000", "Anand", "Rohan", "Calculus Worksheet 4", "Tomorrow 5 PM", "Math"
    ) is False
    assert svc.send_upcoming_exam_reminder(
        "9846000000", "Anand", "Rohan", "Mid-term Physics", "12 Nov 2026 10 AM", "Physics"
    ) is False
    assert svc.send_monthly_progress_report(
        "9846000000", "Anand", "Rohan", "November 2026", "https://thetutortrack.com/portal/p/token"
    ) is False
    assert svc.send_attendance_absent_alert(
        "9846000000", "Anand", "Rohan", "16 Nov 2026", "Grade 10 Mathematics", "Sharma Sir"
    ) is False
    assert svc.send_exam_result_published(
        "9846000000", "Anand", "Rohan", "Physics Unit 2", "23", "25", "92.0", "Great progress!"
    ) is False
    assert svc.send_teacher_interaction_reply(
        "9846000000", "Anand", "Rohan", "Sharma Sir", "Yes, extra class is scheduled for Saturday at 10 AM."
    ) is False
    assert svc.send_urgent_class_notice(
        "9846000000", "Anand", "Rohan", "Physics Morning", "Class delayed by 30 mins due to rain.", "Tomorrow 10:30 AM"
    ) is False
    assert svc.send_quick_reply_buttons(
        "9846000000", "Choose an option:", ["Attendance", "Scores", "Fees"]
    ) is False
    assert svc.send_document(
        "9846000000", "https://thetutortrack.com/reports/report_1.pdf", "Report_Rohan.pdf", "Monthly report"
    ) is False


def test_conversational_automation_service(monkeypatch):
    import pytest
    from app.services.whatsapp_service import (
        WhatsAppService,
        DEFAULT_WHATSAPP_COMMANDS,
        DEFAULT_WHATSAPP_ICE_BREAKERS,
        validate_conversational_components,
    )

    monkeypatch.delenv("META_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("WHATSAPP_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("META_PHONE_NUMBER_ID", raising=False)
    monkeypatch.delenv("WHATSAPP_PHONE_NUMBER_ID", raising=False)

    svc = WhatsAppService()

    # In mock / unconfigured mode
    res = svc.get_conversational_automation()
    assert res.get("mock") is True
    assert "conversational_automation" in res
    assert len(res["conversational_automation"]["prompts"]) == 4

    conf_res = svc.configure_conversational_automation()
    assert conf_res.get("success") is True
    assert conf_res.get("mock") is True
    assert len(conf_res["commands"]) == len(DEFAULT_WHATSAPP_COMMANDS)
    assert len(conf_res["prompts"]) == len(DEFAULT_WHATSAPP_ICE_BREAKERS)

    # Validation: prompts > 4 must raise ValueError
    with pytest.raises(ValueError, match="maximum of 4 ice breakers"):
        validate_conversational_components(prompts=["P1", "P2", "P3", "P4", "P5"])

    # Validation: prompt > 80 chars must raise ValueError
    with pytest.raises(ValueError, match="exceeds maximum 80 characters"):
        validate_conversational_components(prompts=["A" * 81])

    # Validation: command > 32 chars must raise ValueError
    with pytest.raises(ValueError, match="must be between 1 and 32 characters"):
        validate_conversational_components(
            commands=[{"command_name": "a" * 33, "command_description": "desc"}]
        )

