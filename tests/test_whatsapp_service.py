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
    # In mock mode, should log and return True safely
    assert svc.send_parent_auth_otp("9846000000", "123456") is True
    assert svc.send_parent_class_invite(
        "9846000000", "Anand", "Sharma Sir", "Rohan", "https://thetutortrack.com/login"
    ) is True
    assert svc.send_student_family_code_welcome(
        "9846000000", "Anand", "Rohan", "XYZ123", "https://thetutortrack.com/login"
    ) is True
    assert svc.send_fee_payment_reminder(
        "9846000000", "Anand", "Rohan", "1500", "November 2026", "upi://pay?pa=test@upi"
    ) is True
    assert svc.send_fee_payment_confirmed(
        "9846000000", "Anand", "Rohan", "1500", "November 2026", "PAY123"
    ) is True
    assert svc.send_homework_due_alert(
        "9846000000", "Anand", "Rohan", "Calculus Worksheet 4", "Tomorrow 5 PM", "Math"
    ) is True
    assert svc.send_upcoming_exam_reminder(
        "9846000000", "Anand", "Rohan", "Mid-term Physics", "12 Nov 2026 10 AM", "Physics"
    ) is True
    assert svc.send_monthly_progress_report(
        "9846000000", "Anand", "Rohan", "November 2026", "https://thetutortrack.com/portal/p/token"
    ) is True
    assert svc.send_attendance_absent_alert(
        "9846000000", "Anand", "Rohan", "16 Nov 2026", "Grade 10 Mathematics", "Sharma Sir"
    ) is True
    assert svc.send_exam_result_published(
        "9846000000", "Anand", "Rohan", "Physics Unit 2", "23", "25", "92.0", "Great progress!"
    ) is True
    assert svc.send_teacher_interaction_reply(
        "9846000000", "Anand", "Rohan", "Sharma Sir", "Yes, extra class is scheduled for Saturday at 10 AM."
    ) is True
    assert svc.send_urgent_class_notice(
        "9846000000", "Anand", "Rohan", "Physics Morning", "Class delayed by 30 mins due to rain.", "Tomorrow 10:30 AM"
    ) is True
    assert svc.send_quick_reply_buttons(
        "9846000000", "Choose an option:", ["Attendance", "Scores", "Fees"]
    ) is True
    assert svc.send_document(
        "9846000000", "https://thetutortrack.com/reports/report_1.pdf", "Report_Rohan.pdf", "Monthly report"
    ) is True
