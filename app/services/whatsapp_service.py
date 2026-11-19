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

# Mapping of Meta Template elementName to Gupshup Template UUID
GUPSHUP_TEMPLATE_MAP = {
    "parent_class_invite": "b72ff148-6485-4177-8152-c221b521211b",
    "student_family_code_welcome": "18768616-14ca-46cd-9465-dfd0203ffb12",
    "parent_auth_otp": "9f13c467-3c81-4b90-99d3-49f59a2962e2",
    "fee_payment_reminder": "2d80b2bb-6a42-4087-bd1d-3585c93a6e09",
    "fee_payment_confirmed": "02ed1bb1-c3ab-4054-8a3c-e1c655ef9379",
    "homework_due_alert": "1507780d-2745-458d-9a8c-5c1792fe5ce8",
    "homework_reminder": "1507780d-2745-458d-9a8c-5c1792fe5ce8",
    "upcoming_exam_reminder": "1757de0f-4211-41ed-ba80-d249a793dc9a",
    "monthly_student_progress_report": "dae60dc3-6abf-41dd-a36f-0a54e0cb0662",
    "monthly_learning_progress": "dae60dc3-6abf-41dd-a36f-0a54e0cb0662",
    "attendance_absent_alert": "7527e4f7-7628-4b10-b3bb-42f151291867",
    "exam_result_published": "fbbd6d00-4693-40e4-a0c0-6a88034ded2a",
}

DEFAULT_WHATSAPP_COMMANDS = [
    {
        "command_name": "attendance",
        "command_description": "Check attendance percentage and recent class records",
    },
    {
        "command_name": "scores",
        "command_description": "View recent test marks, exams, and grades",
    },
    {
        "command_name": "fees",
        "command_description": "Check pending fee dues and get 1-click UPI pay link",
    },
    {
        "command_name": "report",
        "command_description": "View monthly academic progress card and roadmap",
    },
    {
        "command_name": "ask",
        "command_description": "Send a question or inquiry directly to your teacher",
    },
    {
        "command_name": "menu",
        "command_description": "Display the main concierge navigation menu and options",
    },
    {
        "command_name": "help",
        "command_description": "Show assistance on using TutorTrack WhatsApp features",
    },
]

DEFAULT_WHATSAPP_ICE_BREAKERS = [
    "Check Attendance",
    "View Exam Scores",
    "Check Fee Dues",
    "Academic Progress & Menu",
]


def validate_conversational_components(commands: list = None, prompts: list = None) -> None:
    """Validate WhatsApp Conversational Automation constraints according to Meta documentation."""
    if prompts is not None:
        if len(prompts) > 4:
            raise ValueError(f"WhatsApp allows a maximum of 4 ice breakers/prompts, got {len(prompts)}.")
        for p in prompts:
            if not isinstance(p, str):
                raise ValueError("Each prompt must be a string.")
            if len(p) > 80:
                raise ValueError(f"Prompt '{p[:20]}...' exceeds maximum 80 characters ({len(p)}).")

    if commands is not None:
        if len(commands) > 30:
            raise ValueError(f"WhatsApp allows a maximum of 30 commands, got {len(commands)}.")
        for c in commands:
            if not isinstance(c, dict):
                raise ValueError("Each command must be a dict with 'command_name' and 'command_description'.")
            name = c.get("command_name", "").strip()
            desc = c.get("command_description", "").strip()
            if not name or len(name) > 32:
                raise ValueError(f"Command name '{name}' must be between 1 and 32 characters.")
            if not desc or len(desc) > 256:
                raise ValueError(f"Command description for '{name}' must be between 1 and 256 characters.")



class WhatsAppService:
    def __init__(self):
        self.api_key = (os.environ.get("GUPSHUP_API_KEY") or "").strip()
        self.app_name = (os.environ.get("GUPSHUP_APP_NAME") or "").strip()
        self.source_number = (os.environ.get("GUPSHUP_SOURCE_NUMBER") or "").strip()
        sandbox_env = os.environ.get("GUPSHUP_SANDBOX_MODE")
        if sandbox_env is not None:
            self.sandbox_mode = sandbox_env.lower() in ("true", "1", "yes")
        else:
            # Auto-enable sandbox mode when using known Gupshup sandbox numbers
            self.sandbox_mode = self.source_number in (
                "15559947694", "917834811114", "+15559947694", "+917834811114"
            )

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
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else ""
            logger.error(f"Gupshup text message error HTTP {e.code} for {clean_dest}: {err_body}")
            return False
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
        Resolves elementName to Gupshup template UUID if known.
        """
        clean_dest = self.clean_phone(to_number)
        if not self.is_configured:
            logger.info(
                f"[MOCK WHATSAPP TEMPLATE] To: {clean_dest} | Template: {template_id} | Params: {params}"
            )
            return True

        resolved_template_id = GUPSHUP_TEMPLATE_MAP.get(template_id, template_id)
        url = f"{GUPSHUP_BASE_URL}/template/msg"
        template_payload = {
            "id": resolved_template_id,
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
                    f"Gupshup template '{template_id}' ({resolved_template_id}) sent to {clean_dest}: {resp_data}"
                )
                return True
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else ""
            logger.error(
                f"Failed to send Gupshup template '{template_id}' ({resolved_template_id}) to {clean_dest}: HTTP {e.code} - {err_body}"
            )
            return False
        except Exception as e:
            logger.error(
                f"Failed to send Gupshup template '{template_id}' ({resolved_template_id}) to {clean_dest}: {e}"
            )
            return False

    def _dispatch_template_or_sandbox_text(
        self,
        to_number: str,
        template_id: str,
        params: List[str],
        fallback_text: str,
    ) -> bool:
        """
        Dispatches a pre-approved Meta Template in production.
        In sandbox mode or when direct session text is needed, tries template first
        then falls back to direct session text so testing succeeds.
        """
        # Always try sending the pre-approved template first if configured
        if self.is_configured:
            success = self.send_template(to_number=to_number, template_id=template_id, params=params)
            if success:
                return True
            logger.warning(
                f"Template '{template_id}' dispatch failed; falling back to direct session text for {to_number}"
            )

        return self.send_text(to_number=to_number, message=fallback_text)

    # ---------------------------------------------------------------------------
    # Specialized Helpers for the 8 Core TutorTrack AI Meta Templates
    # ---------------------------------------------------------------------------

    def send_parent_auth_otp(self, to_number: str, otp_code: str) -> bool:
        """Template 1: parent_auth_otp (Authentication)"""
        fallback_text = (
            f"🔐 *TutorTrack AI — Parent Verification Code*\n\n"
            f"Your verification code is: *{otp_code}*\n\n"
            f"This code is valid for 10 minutes. Please do not share it with anyone."
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_AUTH_OTP", "parent_auth_otp"),
            params=[otp_code],
            fallback_text=fallback_text,
        )

    def send_parent_class_invite(
        self,
        to_number: str,
        parent_name: str = "Parent",
        teacher_name: str = "Your teacher",
        student_name: str = "your child",
        invite_code_or_link: str = f"{BASE_APP_URL}/login",
        class_name: str = "tuition",
    ) -> bool:
        """Template 2: parent_class_invite (Utility)
        Template variables on Gupshup/Meta:
          {{1}} -> Teacher Name
          {{2}} -> Class/Subject Name
        """
        t_name = teacher_name or "Your teacher"
        c_name = class_name or "tuition"
        fallback_text = (
            f"👋 *Welcome to The Tutor Track!*\n\n"
            f"Your child's teacher, *{t_name}*, is using TheTutorTrack this year and wants to invite your child to their *{c_name}* class.\n\n"
            f"To get started and link your child's progress dashboard, please reply with your child's full name."
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_CLASS_INVITE", "parent_class_invite"),
            params=[t_name, c_name],
            fallback_text=fallback_text,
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
        p_name = parent_name or "Parent"
        fallback_text = (
            f"🎉 *Welcome to TutorTrack AI!*\n\n"
            f"Dear {p_name},\n"
            f"Your child *{student_name}* is successfully registered.\n\n"
            f"🔑 *Family Access Code:* *{family_code}*\n\n"
            f"🔗 *Log in here:*\n{login_url}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_FAMILY_WELCOME", "student_family_code_welcome"),
            params=[p_name, student_name, family_code, login_url],
            fallback_text=fallback_text,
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
        p_name = parent_name or "Parent"
        fallback_text = (
            f"💳 *TutorTrack AI — Fee Payment Reminder*\n\n"
            f"Dear {p_name},\n"
            f"A tuition fee payment of *₹{amount}* for *{student_name}* ({month_year}) is currently due.\n\n"
            f"📲 *Pay via UPI:*\n{upi_pay_link}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_FEE_REMINDER", "fee_payment_reminder"),
            params=[p_name, student_name, str(amount), month_year, upi_pay_link],
            fallback_text=fallback_text,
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
        p_name = parent_name or "Parent"
        fallback_text = (
            f"✅ *TutorTrack AI — Fee Payment Received*\n\n"
            f"Dear {p_name},\n"
            f"We have received payment of *₹{amount}* for *{student_name}* ({month_year}).\n\n"
            f"🧾 *Receipt ID:* {receipt_id}\n"
            f"Thank you!"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_FEE_CONFIRMED", "fee_payment_confirmed"),
            params=[p_name, student_name, str(amount), month_year, receipt_id],
            fallback_text=fallback_text,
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
        p_name = parent_name or "Parent"
        fallback_text = (
            f"📚 *TutorTrack AI — Homework Due Reminder*\n\n"
            f"Dear {p_name},\n"
            f"*{student_name}* has homework due soon in *{subject}*.\n\n"
            f"📝 *Assignment:* {homework_title}\n"
            f"⏰ *Due Date:* {due_date}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_HOMEWORK_DUE", "homework_due_alert"),
            params=[p_name, student_name, homework_title, due_date, subject],
            fallback_text=fallback_text,
        )

    def send_homework_extended_alert(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        homework_title: str,
        new_due_date: str,
        subject: str,
    ) -> bool:
        """Alert parents/students when a homework due date is extended."""
        p_name = parent_name or "Parent"
        fallback_text = (
            f"📅 *TutorTrack AI — Homework Deadline Extended*\n\n"
            f"Dear {p_name},\n"
            f"The deadline for *{student_name}*'s homework in *{subject}* has been extended.\n\n"
            f"📝 *Assignment:* {homework_title}\n"
            f"⏰ *New Due Date:* {new_due_date}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_HOMEWORK_EXTENDED", "homework_due_alert"),
            params=[p_name, student_name, homework_title, new_due_date, subject],
            fallback_text=fallback_text,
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
        p_name = parent_name or "Parent"
        fallback_text = (
            f"🎯 *TutorTrack AI — Exam Reminder*\n\n"
            f"Dear {p_name},\n"
            f"*{student_name}* has an upcoming exam in *{subject}*.\n\n"
            f"📋 *Exam:* {exam_title}\n"
            f"📅 *Date & Time:* {exam_date}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_EXAM_REMINDER", "upcoming_exam_reminder"),
            params=[p_name, student_name, exam_title, exam_date, subject],
            fallback_text=fallback_text,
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
        p_name = parent_name or "Parent"
        fallback_text = (
            f"📈 *TutorTrack AI — Monthly Progress Report*\n\n"
            f"Dear {p_name},\n"
            f"The academic progress report for *{student_name}* ({month_year}) is now available.\n\n"
            f"🔗 *View Report Card:*\n{report_url}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_MONTHLY_REPORT", "monthly_student_progress_report"),
            params=[p_name, student_name, month_year, report_url],
            fallback_text=fallback_text,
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
        p_name = parent_name or "Parent"
        t_name = teacher_or_institute or "TutorTrack"
        fallback_text = (
            f"⚠️ *TutorTrack AI — Absence Alert*\n\n"
            f"Dear {p_name},\n"
            f"*{student_name}* was marked absent for class *{class_name}* on *{date_str}* by {t_name}."
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_ABSENT_ALERT", "attendance_absent_alert"),
            params=[p_name, student_name, date_str, class_name, t_name],
            fallback_text=fallback_text,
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
        p_name = parent_name or "Parent"
        rem = remark_or_link or "Great effort!"
        fallback_text = (
            f"🏆 *TutorTrack AI — Exam Result Published*\n\n"
            f"Dear {p_name},\n"
            f"Results for *{student_name}* in *{exam_title}* have been announced.\n\n"
            f"📊 *Score:* {marks_obtained}/{total_marks} ({percentage}%)\n"
            f"📝 *Remarks/Details:* {rem}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_EXAM_RESULT", "exam_result_published"),
            params=[p_name, student_name, exam_title, str(marks_obtained), str(total_marks), str(percentage), rem],
            fallback_text=fallback_text,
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
        p_name = parent_name or "Parent"
        t_name = teacher_name or "Instructor"
        fallback_text = (
            f"💬 *TutorTrack AI — Teacher Message*\n\n"
            f"Dear {p_name},\n"
            f"Message from *{t_name}* regarding *{student_name}*:\n\n"
            f"{reply_text}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_TEACHER_REPLY", "teacher_interaction_reply"),
            params=[p_name, student_name, t_name, reply_text[:160]],
            fallback_text=fallback_text,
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
        p_name = parent_name or "Parent"
        fallback_text = (
            f"📢 *TutorTrack AI — Class Notice*\n\n"
            f"Dear {p_name},\n"
            f"Notice regarding *{student_name}* in *{class_name}*:\n\n"
            f"{notice_text}\n\n"
            f"🗓️ *Next Session:* {next_session_str}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_CLASS_NOTICE", "urgent_class_notice"),
            params=[p_name, student_name, class_name, notice_text, next_session_str],
            fallback_text=fallback_text,
        )

    def send_referral_reward_alert(
        self,
        to_number: str,
        teacher_name: str,
        colleague_name: str,
        free_months_banked: int,
        max_cap: int = 6,
    ) -> bool:
        """Send WhatsApp alert when a teacher earns a free month credit from a referred colleague."""
        t_name = teacher_name or "Teacher"
        c_name = colleague_name or "A colleague"
        fallback_text = (
            f"🎁 *TutorTrack AI — Referral Reward Earned!*\n\n"
            f"Dear {t_name},\n"
            f"Great news! Your referred colleague *{c_name}* has subscribed to TutorTrack AI.\n\n"
            f"🌟 *Reward:* 1 Free Month added to your subscription!\n"
            f"📊 *Total Free Months Banked:* {free_months_banked}/{max_cap}\n\n"
            f"Thank you for sharing TutorTrack AI with fellow educators!"
        )
        return self.send_text(to_number=to_number, message=fallback_text)

    def get_conversational_automation(
        self,
        phone_number_id: str = None,
        access_token: str = None,
    ) -> dict:
        """
        Fetch configured Conversational Components (commands & ice breakers)
        from Meta Graph API.
        """
        pid = (
            phone_number_id
            or os.environ.get("META_PHONE_NUMBER_ID")
            or os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
            or ""
        ).strip()
        token = (
            access_token
            or os.environ.get("META_WHATSAPP_ACCESS_TOKEN")
            or os.environ.get("WHATSAPP_ACCESS_TOKEN")
            or os.environ.get("META_ACCESS_TOKEN")
            or ""
        ).strip()

        if not pid or not token:
            logger.info("[MOCK CONVERSATIONAL COMPONENTS] Credentials missing; returning default specification.")
            return {
                "mock": True,
                "conversational_automation": {
                    "commands": DEFAULT_WHATSAPP_COMMANDS,
                    "prompts": DEFAULT_WHATSAPP_ICE_BREAKERS,
                },
                "id": pid or "mock_phone_number_id",
            }

        url = f"https://graph.facebook.com/v22.0/{pid}?fields=conversational_automation"
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data
        except Exception as e:
            logger.error(f"Failed to fetch conversational automation from Meta: {e}")
            return {"error": str(e), "success": False}

    def configure_conversational_automation(
        self,
        phone_number_id: str = None,
        access_token: str = None,
        commands: list = None,
        prompts: list = None,
    ) -> dict:
        """
        Configure Conversational Components (commands & ice breakers) on a Meta phone number
        via Meta Graph API.
        """
        pid = (
            phone_number_id
            or os.environ.get("META_PHONE_NUMBER_ID")
            or os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
            or ""
        ).strip()
        token = (
            access_token
            or os.environ.get("META_WHATSAPP_ACCESS_TOKEN")
            or os.environ.get("WHATSAPP_ACCESS_TOKEN")
            or os.environ.get("META_ACCESS_TOKEN")
            or ""
        ).strip()

        cmds = DEFAULT_WHATSAPP_COMMANDS if commands is None else commands
        pts = DEFAULT_WHATSAPP_ICE_BREAKERS if prompts is None else prompts

        validate_conversational_components(cmds, pts)

        if not pid or not token:
            logger.info(
                f"[MOCK CONVERSATIONAL CONFIGURATION] Configured {len(cmds)} commands and {len(pts)} prompts."
            )
            return {"mock": True, "success": True, "commands": cmds, "prompts": pts}

        url = f"https://graph.facebook.com/v22.0/{pid}/conversational_automation"
        body = json.dumps({"commands": cmds, "prompts": pts}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data
        except Exception as e:
            logger.error(f"Failed to configure conversational automation with Meta: {e}")
            return {"error": str(e), "success": False}


whatsapp_service = WhatsAppService()
