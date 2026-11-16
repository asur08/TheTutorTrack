"""
WhatsApp Service for TutorTrack AI.
Handles template-based notifications and conversational messages via Gupshup WhatsApp Enterprise API.

Templates configured for Meta WhatsApp Business:
  1. parent_auth_otp              — Authentication OTP for parent portal login
  2. parent_class_invite          — Initial invitation sent when teacher enrolls a student
  3. student_family_code_welcome  — Confirmation with Family Access Code once setup is done
  4. fee_payment_reminder         — Proactive tuition fee due / overdue reminder
  5. fee_payment_confirmed        — Instant receipt / payment confirmation acknowledgment
  6. homework_due_alert           — Proactive alert for homework due in next 24 hours
  7. upcoming_exam_reminder       — Reminder 24 hours before a scheduled exam
  8. monthly_student_progress_report — Link/alert for the monthly academic progress card
  9. attendance_absent_alert      — Immediate alert when a student is marked absent
  10. exam_result_published       — Instant score, grade, and feedback update upon exam grading
  11. teacher_interaction_reply   — Teacher reply to a parent inquiry submitted via WhatsApp
  12. urgent_class_notice         — Urgent class notice, cancellation, or schedule change
"""
import json
import logging
import os
import urllib.parse
import urllib.request
from typing import List

logger = logging.getLogger(__name__)

GUPSHUP_BASE_URL = "https://api.gupshup.io/wa/api/v1"
BASE_APP_URL = "https://thetutortrack.com"


class WhatsAppService:
    def __init__(self):
        self.api_key = os.environ.get("GUPSHUP_API_KEY")
        self.app_name = os.environ.get("GUPSHUP_APP_NAME")
        self.source_number = os.environ.get("GUPSHUP_SOURCE_NUMBER", "")

    @property
    def is_configured(self) -> bool:
        return bool(
            self.api_key
            and self.app_name
            and self.api_key != "sk_rotated_gupshup_api_key"
            and self.source_number
        )

    def clean_phone(self, phone_number: str) -> str:
        """Strip whatsapp: prefix, plus signs, spaces and hyphens."""
        cleaned = phone_number.replace("whatsapp:", "").lstrip("+").strip()
        cleaned = "".join(filter(str.isdigit, cleaned))
        # If 10 digits given without country code, default to Indian country code 91
        if len(cleaned) == 10 and cleaned[0] in "6789":
            cleaned = "91" + cleaned
        return cleaned

    def send_text(self, to_number: str, message: str) -> bool:
        """
        Send a free-form session message (only valid within a 24-hour customer window).
        """
        clean_dest = self.clean_phone(to_number)
        if not self.is_configured:
            logger.info(f"[MOCK WHATSAPP TEXT] To: {clean_dest} | Message: {message}")
            return True

        url = f"{GUPSHUP_BASE_URL}/msg"
        payload = urllib.parse.urlencode({
            "channel": "whatsapp",
            "source": self.source_number,
            "destination": clean_dest,
            "message": message,
            "src.name": self.app_name,
        }).encode("utf-8")

        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "apikey": self.api_key,
        }

        try:
            req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp_data = resp.read().decode("utf-8")
                logger.info(f"Gupshup text message sent to {clean_dest}: {resp_data}")
                return True
        except Exception as e:
            logger.error(f"Failed to send Gupshup text message to {clean_dest}: {e}")
            return False

    def send_document(
        self, to_number: str, document_url: str, filename: str, caption: str = ""
    ) -> bool:
        """
        Send a WhatsApp media document message (e.g., PDF report card) via Gupshup.
        """
        clean_dest = self.clean_phone(to_number)
        if not self.is_configured:
            logger.info(
                f"[MOCK WHATSAPP DOCUMENT] To: {clean_dest} | URL: {document_url} | File: {filename} | Caption: {caption}"
            )
            return True

        url = f"{GUPSHUP_BASE_URL}/msg"
        message_payload = {
            "type": "file",
            "url": document_url,
            "filename": filename,
        }
        if caption:
            message_payload["caption"] = caption

        payload = urllib.parse.urlencode({
            "channel": "whatsapp",
            "source": self.source_number,
            "destination": clean_dest,
            "message": json.dumps(message_payload),
            "src.name": self.app_name,
        }).encode("utf-8")

        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "apikey": self.api_key,
        }

        try:
            req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp_data = resp.read().decode("utf-8")
                logger.info(f"Gupshup document sent to {clean_dest}: {resp_data}")
                return True
        except Exception as e:
            logger.error(f"Failed to send Gupshup document to {clean_dest}: {e}")
            return False

    def send_quick_reply_buttons(
        self, to_number: str, text: str, button_titles: List[str]
    ) -> bool:
        """
        Send an interactive quick reply button message within a 24-hour customer window.
        WhatsApp supports up to 3 buttons, each max 20 characters.
        """
        clean_dest = self.clean_phone(to_number)
        if not self.is_configured:
            logger.info(
                f"[MOCK WHATSAPP QUICK REPLIES] To: {clean_dest} | Text: {text} | Buttons: {button_titles}"
            )
            return True

        url = f"{GUPSHUP_BASE_URL}/msg"
        options = [
            {"type": "text", "title": str(btn)[:20]}
            for btn in button_titles[:3]
        ]
        message_payload = {
            "type": "quick_reply",
            "content": {
                "type": "text",
                "text": text,
                "options": options,
            },
        }

        payload = urllib.parse.urlencode({
            "channel": "whatsapp",
            "source": self.source_number,
            "destination": clean_dest,
            "message": json.dumps(message_payload),
            "src.name": self.app_name,
        }).encode("utf-8")

        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "apikey": self.api_key,
        }

        try:
            req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp_data = resp.read().decode("utf-8")
                logger.info(f"Gupshup quick replies sent to {clean_dest}: {resp_data}")
                return True
        except Exception as e:
            logger.error(f"Failed to send Gupshup quick replies to {clean_dest}: {e}")
            return False

    def send_template(self, to_number: str, template_id: str, params: List[str]) -> bool:
        """
        Send a pre-approved Meta Template Message outside the 24-hour service window.
        """
        clean_dest = self.clean_phone(to_number)
        if not self.is_configured:
            logger.info(
                f"[MOCK WHATSAPP TEMPLATE] To: {clean_dest} | Template: {template_id} | Params: {params}"
            )
            return True

        url = f"{GUPSHUP_BASE_URL}/template/msg"
        template_payload = {
            "id": template_id,
            "params": [str(p) for p in params],
        }

        payload = urllib.parse.urlencode({
            "channel": "whatsapp",
            "source": self.source_number,
            "destination": clean_dest,
            "template": json.dumps(template_payload),
            "src.name": self.app_name,
        }).encode("utf-8")

        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "apikey": self.api_key,
        }

        try:
            req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp_data = resp.read().decode("utf-8")
                logger.info(
                    f"Gupshup template '{template_id}' sent to {clean_dest}: {resp_data}"
                )
                return True
        except Exception as e:
            logger.error(
                f"Failed to send Gupshup template '{template_id}' to {clean_dest}: {e}"
            )
            return False

    # ---------------------------------------------------------------------------
    # Specialized Helpers for the 8 Core TutorTrack AI Meta Templates
    # ---------------------------------------------------------------------------

    def send_parent_auth_otp(self, to_number: str, otp_code: str) -> bool:
        """Template 1: parent_auth_otp (Authentication)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_AUTH_OTP", "parent_auth_otp"),
            params=[otp_code],
        )

    def send_parent_class_invite(
        self,
        to_number: str,
        parent_name: str,
        teacher_name: str,
        student_name: str,
        invite_code_or_link: str = f"{BASE_APP_URL}/login",
    ) -> bool:
        """Template 2: parent_class_invite (Utility)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_CLASS_INVITE", "parent_class_invite"),
            params=[parent_name or "Parent", teacher_name, student_name, invite_code_or_link],
        )

    def send_student_family_code_welcome(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        family_code: str,
        login_url: str = f"{BASE_APP_URL}/login",
    ) -> bool:
        """Template 3: student_family_code_welcome (Utility)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_FAMILY_WELCOME", "student_family_code_welcome"),
            params=[parent_name or "Parent", student_name, family_code, login_url],
        )

    def send_fee_payment_reminder(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        amount: str,
        month_year: str,
        upi_pay_link: str,
    ) -> bool:
        """Template 4: fee_payment_reminder (Utility)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_FEE_REMINDER", "fee_payment_reminder"),
            params=[parent_name or "Parent", student_name, str(amount), month_year, upi_pay_link],
        )

    def send_fee_payment_confirmed(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        amount: str,
        month_year: str,
        receipt_id: str,
    ) -> bool:
        """Template 5: fee_payment_confirmed (Utility)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_FEE_CONFIRMED", "fee_payment_confirmed"),
            params=[parent_name or "Parent", student_name, str(amount), month_year, receipt_id],
        )

    def send_homework_due_alert(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        homework_title: str,
        due_date: str,
        subject: str,
    ) -> bool:
        """Template 6: homework_due_alert (Utility)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_HOMEWORK_DUE", "homework_due_alert"),
            params=[parent_name or "Parent", student_name, homework_title, due_date, subject],
        )

    def send_upcoming_exam_reminder(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        exam_title: str,
        exam_date: str,
        subject: str,
    ) -> bool:
        """Template 7: upcoming_exam_reminder (Utility)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_EXAM_REMINDER", "upcoming_exam_reminder"),
            params=[parent_name or "Parent", student_name, exam_title, exam_date, subject],
        )

    def send_monthly_progress_report(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        month_year: str,
        report_url: str,
    ) -> bool:
        """Template 8: monthly_student_progress_report (Utility)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_MONTHLY_REPORT", "monthly_student_progress_report"),
            params=[parent_name or "Parent", student_name, month_year, report_url],
        )

    def send_attendance_absent_alert(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        date_str: str,
        class_name: str,
        teacher_or_institute: str,
    ) -> bool:
        """Template 9: attendance_absent_alert (Utility)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_ABSENT_ALERT", "attendance_absent_alert"),
            params=[
                parent_name or "Parent",
                student_name,
                date_str,
                class_name,
                teacher_or_institute or "TutorTrack",
            ],
        )

    def send_exam_result_published(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        exam_title: str,
        marks_obtained: str,
        total_marks: str,
        percentage: str,
        remark_or_link: str = "",
    ) -> bool:
        """Template 10: exam_result_published (Utility)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_EXAM_RESULT", "exam_result_published"),
            params=[
                parent_name or "Parent",
                student_name,
                exam_title,
                str(marks_obtained),
                str(total_marks),
                str(percentage),
                remark_or_link or "Great effort!",
            ],
        )

    def send_teacher_interaction_reply(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        teacher_name: str,
        reply_text: str,
    ) -> bool:
        """Template 11: teacher_interaction_reply (Utility)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_TEACHER_REPLY", "teacher_interaction_reply"),
            params=[
                parent_name or "Parent",
                student_name,
                teacher_name or "Instructor",
                reply_text[:160],
            ],
        )

    def send_urgent_class_notice(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        class_name: str,
        notice_text: str,
        next_session_str: str = "TBD",
    ) -> bool:
        """Template 12: urgent_class_notice (Utility)"""
        return self.send_template(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_CLASS_NOTICE", "urgent_class_notice"),
            params=[
                parent_name or "Parent",
                student_name,
                class_name,
                notice_text,
                next_session_str,
            ],
        )


whatsapp_service = WhatsAppService()
