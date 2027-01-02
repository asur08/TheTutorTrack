"""
WhatsApp Service for The Tutor Track.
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
import functools
import inspect
import logging
import re
import os
import threading
import time
import urllib.parse
import urllib.request
from typing import Dict, List, Optional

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
        "command_description": "Show assistance on using The Tutor Track WhatsApp features",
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


def validate_interactive_list_constraints(
    sections: list,
    button_text: str,
    header_text: str = "",
    footer_text: str = "",
) -> None:
    """Validate Meta WhatsApp Cloud API constraints for Interactive List Messages:
    - CTA button: <= 20 chars
    - Header text: <= 60 chars
    - Footer text: <= 60 chars
    - Section titles: <= 24 chars
    - Row titles: <= 24 chars
    - Row descriptions: <= 72 chars
    - Max 10 rows total across all sections
    """
    if len(button_text) > 20:
        raise ValueError(f"Action button text '{button_text}' exceeds 20 characters ({len(button_text)}).")
    if header_text and len(header_text) > 60:
        raise ValueError(f"Header text '{header_text}' exceeds 60 characters ({len(header_text)}).")
    if footer_text and len(footer_text) > 60:
        raise ValueError(f"Footer text '{footer_text}' exceeds 60 characters ({len(footer_text)}).")

    total_rows = 0
    for s_idx, sec in enumerate(sections):
        title = sec.get("title", "")
        if len(title) > 24:
            raise ValueError(f"Section {s_idx + 1} title '{title}' exceeds 24 characters ({len(title)}).")
        rows = sec.get("rows", [])
        total_rows += len(rows)
        for r_idx, row in enumerate(rows):
            r_title = row.get("title", "")
            r_desc = row.get("description", "")
            if len(r_title) > 24:
                raise ValueError(
                    f"Row '{r_title}' in section '{title}' exceeds 24 characters ({len(r_title)})."
                )
            if r_desc and len(r_desc) > 72:
                raise ValueError(
                    f"Row description '{r_desc[:25]}...' in row '{r_title}' exceeds 72 characters ({len(r_desc)})."
                )
    if total_rows > 10:
        raise ValueError(f"Interactive List allows a maximum of 10 rows total, got {total_rows}.")


def validate_interactive_reply_button_constraints(buttons: list, body_text: str = "") -> None:
    """Validate Meta WhatsApp Cloud API constraints for Interactive Reply Button Messages:
    - Up to 3 buttons
    - Button title: <= 20 chars
    - Button ID: <= 256 chars
    - Body text: <= 1024 chars
    """
    if len(buttons) > 3:
        raise ValueError(f"Reply button message allows maximum 3 buttons, got {len(buttons)}.")
    if body_text and len(body_text) > 1024:
        raise ValueError(f"Body text exceeds 1024 characters ({len(body_text)}).")
    for btn in buttons:
        reply = btn.get("reply", {})
        title = reply.get("title", "")
        b_id = reply.get("id", "")
        if len(title) > 20:
            raise ValueError(f"Button title '{title}' exceeds 20 characters ({len(title)}).")
        if len(b_id) > 256:
            raise ValueError(f"Button id '{b_id}' exceeds 256 characters ({len(b_id)}).")



def _clean_name(value, limit: int = 60):
    """A name as it may appear in our official messages: one line, no text
    formatting, no links."""
    if not isinstance(value, str):
        return value
    value = re.sub(r"(?i)\b(?:https?://|www\.)\S*|\b[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}/\S*", "", value)
    value = re.sub(r"[*_~`\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", " ", value)
    return " ".join(value.split())[:limit]


def _clean_names(method):
    """People choose their own names, so clean every ``…_name`` a message uses."""
    signature = inspect.signature(method)

    @functools.wraps(method)
    def wrapper(*args, **kwargs):
        call = signature.bind(*args, **kwargs)
        for key in call.arguments:
            if key.endswith("_name") or key == "teacher_or_institute":
                call.arguments[key] = _clean_name(call.arguments[key])
        return method(*call.args, **call.kwargs)

    return wrapper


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

    def _get_meta_config(self) -> tuple[str, str, str]:
        """Fetch and return Meta WhatsApp Cloud API credentials (phone_number_id, access_token, api_version)."""
        pid = (
            os.environ.get("PHONE_NUMBER_ID")
            or os.environ.get("META_PHONE_NUMBER_ID")
            or os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
            or ""
        ).strip()
        token = (
            os.environ.get("META_ACCESS_TOKEN")
            or os.environ.get("META_WHATSAPP_ACCESS_TOKEN")
            or os.environ.get("WHATSAPP_ACCESS_TOKEN")
            or ""
        ).strip()
        api_version = (os.environ.get("META_API_VERSION") or "v22.0").strip()
        return pid, token, api_version

    @property
    def is_meta_configured(self) -> bool:
        """Returns True if Meta WhatsApp Cloud API credentials are provided."""
        pid, token, _ = self._get_meta_config()
        return bool(pid and token)

    @property
    def can_send(self) -> bool:
        """True if at least one way of sending WhatsApp messages is set up.
        When False every send_* method returns False: nothing was sent, and
        the page must say so (tests stub the send_* method they need)."""
        return self.is_configured or self.is_meta_configured

    def clean_phone(self, phone_number: str) -> str:
        """Strip whatsapp: prefix, plus signs, spaces and hyphens."""
        raw = phone_number.replace("whatsapp:", "").strip()
        cleaned = "".join(filter(str.isdigit, raw))
        # Ten digits with no country code are an Indian number. With a "+" the
        # country code is already there (+65 9123 4567 also has ten digits).
        if not raw.startswith("+") and len(cleaned) == 10 and cleaned[0] in "6789":
            cleaned = "91" + cleaned
        return cleaned

    def send_meta_text(self, to_number: str, message: str) -> bool:
        """Send free-form text message directly via Meta WhatsApp Cloud API."""
        clean_dest = self.clean_phone(to_number)
        pid, token, api_version = self._get_meta_config()

        if not pid or not token:
            return False

        url = f"https://graph.facebook.com/{api_version}/{pid}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_dest,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": message,
            },
        }
        body = json.dumps(payload).encode("utf-8")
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
                resp_data = resp.read().decode("utf-8")
                logger.info(f"Meta text message sent to {clean_dest}: {resp_data}")
                return True
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else ""
            logger.error(f"Failed to send Meta text message to {clean_dest}: HTTP {e.code} - {err_body}")
            return False
        except Exception as e:
            logger.error(f"Failed to send Meta text message to {clean_dest}: {e}")
            return False

    @staticmethod
    def clean_template_param(value) -> str:
        """Meta rejects template values with line breaks, tabs or 5+ spaces in a row."""
        text = str(value if value is not None else "")
        text = re.sub(r"[\r\n\t]+", " ", text)
        text = re.sub(r" {4,}", "   ", text)
        return text.strip() or "-"

    def send_meta_template(
        self,
        to_number: str,
        template_name: str,
        params: List[str],
        language_code: str = "en",
        url_button_param: Optional[str] = None,
    ) -> bool:
        """Send an approved Meta WhatsApp Cloud API template message.

        url_button_param fills the first button's {{1}} (used by the
        Authentication OTP template, whose Copy code button needs the code).
        """
        clean_dest = self.clean_phone(to_number)
        pid, token, api_version = self._get_meta_config()

        if not pid or not token:
            return False

        url = f"https://graph.facebook.com/{api_version}/{pid}/messages"

        components = []
        if params:
            components.append({
                "type": "body",
                "parameters": [
                    {"type": "text", "text": self.clean_template_param(p)} for p in params
                ],
            })
        if url_button_param:
            components.append({
                "type": "button",
                "sub_type": "url",
                "index": "0",
                "parameters": [{"type": "text", "text": self.clean_template_param(url_button_param)}],
            })

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_dest,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {
                    "code": language_code,
                },
                "components": components,
            },
        }

        body = json.dumps(payload).encode("utf-8")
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
                resp_data = resp.read().decode("utf-8")
                logger.info(f"Meta template '{template_name}' sent to {clean_dest}: {resp_data}")
                return True
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else ""
            logger.error(
                f"Failed to send Meta template '{template_name}' to {clean_dest}: HTTP {e.code} - {err_body}"
            )
            return False
        except Exception as e:
            logger.error(f"Failed to send Meta template '{template_name}' to {clean_dest}: {e}")
            return False

    def send_meta_document(
        self, to_number: str, document_url: str, filename: str, caption: str = ""
    ) -> bool:
        """Send a document message via Meta WhatsApp Cloud API using a downloadable HTTPS link."""
        clean_dest = self.clean_phone(to_number)
        pid, token, api_version = self._get_meta_config()

        if not pid or not token:
            return False

        url = f"https://graph.facebook.com/{api_version}/{pid}/messages"
        doc_obj: dict = {
            "link": document_url,
            "filename": filename,
        }
        if caption:
            doc_obj["caption"] = caption

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_dest,
            "type": "document",
            "document": doc_obj,
        }
        body = json.dumps(payload).encode("utf-8")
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
                resp_data = resp.read().decode("utf-8")
                logger.info(f"Meta document sent to {clean_dest}: {resp_data}")
                return True
        except Exception as e:
            logger.error(f"Failed to send Meta document to {clean_dest}: {e}")
            return False

    def send_meta_document_media_id(
        self, to_number: str, media_id: str, filename: str, caption: str = ""
    ) -> bool:
        """Send a document message via Meta WhatsApp Cloud API using an uploaded media ID."""
        clean_dest = self.clean_phone(to_number)
        pid, token, api_version = self._get_meta_config()

        if not pid or not token:
            return False

        url = f"https://graph.facebook.com/{api_version}/{pid}/messages"
        doc_obj: dict = {
            "id": media_id,
            "filename": filename,
        }
        if caption:
            doc_obj["caption"] = caption

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_dest,
            "type": "document",
            "document": doc_obj,
        }
        body = json.dumps(payload).encode("utf-8")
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
                resp_data = resp.read().decode("utf-8")
                logger.info(f"Meta document (media_id) sent to {clean_dest}: {resp_data}")
                return True
        except Exception as e:
            logger.error(f"Failed to send Meta document (media_id) to {clean_dest}: {e}")
            return False
            return False

    def send_text(self, to_number: str, message: str) -> bool:
        """
        Send a free-form session message via Meta Cloud API or Gupshup fallback.
        """
        clean_dest = self.clean_phone(to_number)
        provider = os.environ.get("WHATSAPP_PROVIDER", "meta").lower().strip()

        # If Meta is the primary provider or Meta credentials exist, attempt Meta first
        if provider == "meta" or os.environ.get("META_ACCESS_TOKEN"):
            if self.send_meta_text(clean_dest, message):
                return True

        # Fallback to Gupshup
        if not self.is_configured:
            logger.info(f"[WHATSAPP NOT SET UP, NOT SENT: TEXT] To: {clean_dest} | Message: {message}")
            return False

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
        Send a WhatsApp media document message (e.g., PDF report card, tax invoice) via Meta Cloud API or Gupshup fallback.
        """
        clean_dest = self.clean_phone(to_number)
        provider = os.environ.get("WHATSAPP_PROVIDER", "meta").lower().strip()

        # If Meta is the primary provider or Meta credentials exist, attempt Meta first
        if provider == "meta" or self.is_meta_configured:
            if self.send_meta_document(clean_dest, document_url, filename, caption):
                return True

        if not self.is_configured:
            logger.info(
                f"[WHATSAPP NOT SET UP, NOT SENT: DOCUMENT] To: {clean_dest} | URL: {document_url} | File: {filename} | Caption: {caption}"
            )
            return False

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

    def send_invoice_document(
        self,
        to_number: str,
        document_url: str,
        invoice_number: str,
        teacher_name: str,
        plan_title: str,
        amount_inr: float,
        payment_id: str = "",
    ) -> bool:
        """
        Send a subscription tax invoice document to a teacher's WhatsApp number.
        """
        if not to_number:
            logger.warning("send_invoice_document: missing to_number")
            return False

        caption = (
            f"🧾 *The Tutor Track — Subscription Invoice*\n\n"
            f"Hi {teacher_name or 'Teacher'}, thank you for your payment!\n\n"
            f"• Plan: {plan_title}\n"
            f"• Invoice No: {invoice_number}\n"
            f"• Amount Paid: ₹{amount_inr:.2f}\n"
        )
        if payment_id:
            caption += f"• Payment ID: {payment_id}\n"
        caption += "\nYour official tax invoice PDF from Odoo is attached above."

        safe_invoice_name = (invoice_number or "invoice").replace("/", "_").replace(" ", "_")
        filename = f"Invoice_{safe_invoice_name}.pdf"

        return self.send_document(
            to_number=to_number,
            document_url=document_url,
            filename=filename,
            caption=caption,
        )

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
                f"[WHATSAPP NOT SET UP, NOT SENT: QUICK REPLIES] To: {clean_dest} | Text: {text} | Buttons: {button_titles}"
            )
            return False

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
                f"[WHATSAPP NOT SET UP, NOT SENT: TEMPLATE] To: {clean_dest} | Template: {template_id} | Params: {params}"
            )
            return False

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
        url_button_param: Optional[str] = None,
    ) -> bool:
        """
        Dispatches a pre-approved Meta Template in production.
        In sandbox mode or when direct session text is needed, tries template first
        then falls back to direct session text so testing succeeds.
        """
        # When Meta Cloud API is configured, attempt sending pre-approved Meta Template first
        provider = (os.environ.get("WHATSAPP_PROVIDER") or "meta").lower().strip()
        if provider == "meta" or os.environ.get("META_ACCESS_TOKEN"):
            # Map canonical template aliases to Meta WABA registered template names
            meta_name = template_id
            if meta_name == "homework_due_alert":
                meta_name = "homework_reminder"
            elif meta_name == "homework_extended_alert":
                meta_name = "homework_deadline_extended"
            elif meta_name == "monthly_student_progress_report":
                meta_name = "monthly_learning_progress"

            for lang in ("en", "en_US"):
                if self.send_meta_template(
                    to_number=to_number,
                    template_name=meta_name,
                    params=params,
                    language_code=lang,
                    url_button_param=url_button_param,
                ):
                    return True

        # Always try sending the pre-approved template first if Gupshup is configured
        if self.is_configured:
            success = self.send_template(to_number=to_number, template_id=template_id, params=params)
            if success:
                return True
            logger.warning(
                f"Template '{template_id}' dispatch failed; falling back to direct session text for {to_number}"
            )

        return self.send_text(to_number=to_number, message=fallback_text)

    # ---------------------------------------------------------------------------
    # Specialized Helpers for the 8 Core The Tutor Track Meta Templates
    # ---------------------------------------------------------------------------

    @_clean_names
    def send_teacher_welcome(self, to_number: str, teacher_name: str = "Educator") -> bool:
        """Template: teacher_welcome (Utility)"""
        t_name = teacher_name or "Educator"
        fallback_text = (
            f"👋 *Welcome to The Tutor Track, {t_name}!* 🚀\n\n"
            f"Your teacher workspace is all set up. You can manage your classes, student attendance, fee collections, and AI worksheets directly from your dashboard.\n\n"
            f"🔗 Log in anytime at: https://thetutortrack.com/login"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id="teacher_welcome",
            params=[t_name],
            fallback_text=fallback_text,
        )

    def send_parent_auth_otp(self, to_number: str, otp_code: str) -> bool:
        """Template 1: parent_auth_otp (Authentication)"""
        fallback_text = (
            f"🔐 *The Tutor Track — Parent Verification Code*\n\n"
            f"Your verification code is: *{otp_code}*\n\n"
            f"This code is valid for 10 minutes. Please do not share it with anyone."
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_AUTH_OTP", "parent_auth_otp"),
            params=[otp_code],
            fallback_text=fallback_text,
            url_button_param=otp_code,
        )

    @_clean_names
    def send_parent_class_invite(
        self,
        to_number: str,
        parent_name: str = "Parent",
        teacher_name: str = "Your teacher",
        student_name: str = "your child",
        invite_code_or_link: str = f"{BASE_APP_URL}/login",
        class_name: str = "tuition",
    ) -> bool:
        """Template 2: parent_class_invite (Utility/Marketing)
        Template variables on Gupshup/Meta:
          {{1}} -> Teacher Name
          {{2}} -> Class/Subject Name
        """
        t_name = teacher_name or "Your teacher"
        c_name = class_name or "tuition"
        fallback_text = (
            f"👋 *Welcome to The Tutor Track!*\n\n"
            f"Your child's teacher, *{t_name}*, is using The Tutor Track this year and wants to invite your child to their *{c_name}* class.\n\n"
            f"To get started and link your child's progress dashboard, please reply with your child's full name."
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_CLASS_INVITE", "parent_class_invite"),
            params=[t_name, c_name],
            fallback_text=fallback_text,
        )

    @_clean_names
    def send_student_family_code_welcome(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        family_code: str,
        login_url: str = f"{BASE_APP_URL}/login",
        institute_name: str = "The Tutor Track",
    ) -> bool:
        """Template 3: student_family_code_welcome (Utility)
        Placeholders on Meta:
          {{1}} -> Institute/Teacher Name
          {{2}} -> Student Name
        Meta will not approve a login code inside a Utility template, so the
        template asks the parent to reply CODE; the webhook then sends the code
        as a free-form message inside the 24-hour window.
        """
        p_name = parent_name or "Parent"
        inst_name = institute_name or "The Tutor Track"
        fallback_text = (
            f"🎉 *Welcome to The Tutor Track!*\n\n"
            f"Dear {p_name},\n"
            f"Your child *{student_name}* is successfully registered.\n\n"
            f"🔑 *Family Access Code:* *{family_code}*\n\n"
            f"🔗 *Log in here:*\n{login_url}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_FAMILY_WELCOME", "student_family_code_welcome"),
            params=[inst_name, student_name],
            fallback_text=fallback_text,
        )

    @_clean_names
    def send_fee_payment_reminder(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        amount: str,
        month_year: str,
        upi_pay_link: str,
        class_name: str = "Class",
        teacher_upi: str = "our institute UPI",
    ) -> bool:
        """Template 4: fee_payment_reminder (Utility)
        Placeholders on Meta:
          {{1}} -> Student Name
          {{2}} -> Month
          {{3}} -> Class Name
          {{4}} -> Amount Due
          {{5}} -> Teacher UPI ID
        """
        p_name = parent_name or "Parent"
        fallback_text = (
            f"💳 *The Tutor Track — Fee Payment Reminder*\n\n"
            f"Dear {p_name},\n"
            f"A tuition fee payment of *₹{amount}* for *{student_name}* ({month_year}) is currently due.\n\n"
            f"*See and pay it here:*\n{upi_pay_link}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_FEE_REMINDER", "fee_payment_reminder"),
            params=[student_name, month_year, class_name, str(amount), teacher_upi],
            fallback_text=fallback_text,
        )

    @_clean_names
    def send_fee_payment_confirmed(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        amount: str,
        month_year: str,
        receipt_id: str,
        teacher_name: str = "The Tutor Track",
    ) -> bool:
        """Template 5: fee_payment_confirmed (Utility)
        Placeholders on Meta:
          {{1}} -> Amount
          {{2}} -> Student Name
          {{3}} -> Month
          {{4}} -> Teacher / Institute Name
        """
        p_name = parent_name or "Parent"
        fallback_text = (
            f"✅ *The Tutor Track — Fee Payment Received*\n\n"
            f"Dear {p_name},\n"
            f"We have received payment of *₹{amount}* for *{student_name}* ({month_year}).\n\n"
            f"🧾 *Receipt ID:* {receipt_id}\n"
            f"Thank you!"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_FEE_CONFIRMED", "fee_payment_confirmed"),
            params=[str(amount), student_name, month_year, teacher_name],
            fallback_text=fallback_text,
        )

    @_clean_names
    def send_homework_due_alert(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        homework_title: str,
        due_date: str,
        subject: str,
    ) -> bool:
        """Template 6: homework_reminder (Utility)
        Placeholders on Meta:
          {{1}} -> Student Name
          {{2}} -> Subject
          {{3}} -> Homework Title
          {{4}} -> Due Date
        """
        p_name = parent_name or "Parent"
        fallback_text = (
            f"📚 *The Tutor Track — Homework Due Reminder*\n\n"
            f"Dear {p_name},\n"
            f"*{student_name}* has homework due soon in *{subject}*.\n\n"
            f"📝 *Assignment:* {homework_title}\n"
            f"⏰ *Due Date:* {due_date}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_HOMEWORK_DUE", "homework_reminder"),
            params=[student_name, subject, homework_title, due_date],
            fallback_text=fallback_text,
        )

    @_clean_names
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
            f"📅 *The Tutor Track — Homework Deadline Extended*\n\n"
            f"Dear {p_name},\n"
            f"The deadline for *{student_name}*'s homework in *{subject}* has been extended.\n\n"
            f"📝 *Assignment:* {homework_title}\n"
            f"⏰ *New Due Date:* {new_due_date}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_HOMEWORK_EXTENDED", "homework_deadline_extended"),
            params=[student_name, subject, homework_title, new_due_date],
            fallback_text=fallback_text,
        )

    @_clean_names
    def send_upcoming_exam_reminder(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        exam_title: str,
        exam_date: str,
        subject: str,
    ) -> bool:
        """Template 7: upcoming_exam_reminder (Utility)
        Placeholders on Meta:
          {{1}} -> Student Name
          {{2}} -> Subject
          {{3}} -> Exam/Topic Title
          {{4}} -> Date
        """
        p_name = parent_name or "Parent"
        fallback_text = (
            f"🎯 *The Tutor Track — Exam Reminder*\n\n"
            f"Dear {p_name},\n"
            f"*{student_name}* has an upcoming exam in *{subject}*.\n\n"
            f"📋 *Exam:* {exam_title}\n"
            f"📅 *Date & Time:* {exam_date}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_EXAM_REMINDER", "upcoming_exam_reminder"),
            params=[student_name, subject, exam_title, exam_date],
            fallback_text=fallback_text,
        )

    @_clean_names
    def send_monthly_progress_report(
        self,
        to_number: str,
        parent_name: str,
        student_name: str,
        month_year: str,
        report_url: str,
        attendance_pct: str = "95",
        quest_milestones: str = "Mastery Achieved",
        teacher_remark: str = "Consistent performance and active class participation.",
    ) -> bool:
        """Template 8: monthly_learning_progress (Utility)
        Placeholders on Meta:
          {{1}} -> Student Name
          {{2}} -> Month
          {{3}} -> Attendance %
          {{4}} -> Quest Milestones
          {{5}} -> Teacher Remark
          {{6}} -> Report URL
        """
        p_name = parent_name or "Parent"
        fallback_text = (
            f"📈 *The Tutor Track — Monthly Progress Report*\n\n"
            f"Dear {p_name},\n"
            f"The academic progress report for *{student_name}* ({month_year}) is now available.\n\n"
            f"🔗 *View Report Card:*\n{report_url}"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_MONTHLY_REPORT", "monthly_learning_progress"),
            params=[student_name, month_year, str(attendance_pct), str(quest_milestones), str(teacher_remark), report_url],
            fallback_text=fallback_text,
        )

    @_clean_names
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
        t_name = teacher_or_institute or "The Tutor Track"
        fallback_text = (
            f"⚠️ *The Tutor Track — Absence Alert*\n\n"
            f"Dear {p_name},\n"
            f"*{student_name}* was marked absent for class *{class_name}* on *{date_str}* by {t_name}."
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id=os.environ.get("GUPSHUP_TEMPLATE_ABSENT_ALERT", "attendance_absent_alert"),
            params=[p_name, student_name, date_str, class_name, t_name],
            fallback_text=fallback_text,
        )

    @_clean_names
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
            f"🏆 *The Tutor Track — Exam Result Published*\n\n"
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

    @_clean_names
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
            f"💬 *The Tutor Track — Teacher Message*\n\n"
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

    @_clean_names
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
            f"📢 *The Tutor Track — Class Notice*\n\n"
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

    @_clean_names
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
            f"🎁 *The Tutor Track — Referral Reward Earned!*\n\n"
            f"Dear {t_name},\n"
            f"Great news! Your referred colleague *{c_name}* has subscribed to The Tutor Track.\n\n"
            f"🌟 *Reward:* 1 Free Month added to your subscription!\n"
            f"📊 *Total Free Months Banked:* {free_months_banked}/{max_cap}\n\n"
            f"Thank you for sharing The Tutor Track with fellow educators!"
        )
        return self._dispatch_template_or_sandbox_text(
            to_number=to_number,
            template_id="referral_reward_earned",
            params=[t_name, c_name, str(free_months_banked), str(max_cap)],
            fallback_text=fallback_text,
        )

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

    # ---------------------------------------------------------------------------
    # Meta WhatsApp Cloud API v25.0 Interactive List & Reply Button Helpers
    # ---------------------------------------------------------------------------

    def build_parent_concierge_menu_payload(
        self,
        to_phone: str,
        student_name: str,
        batch_name: str,
        has_multiple_students: bool = False,
    ) -> dict:
        """Build the JSON payload for Meta WhatsApp Cloud API v25.0 Interactive List Menu."""
        clean_dest = self.clean_phone(to_phone)
        header_text = "TutorTrack Parent Concierge"
        body_text = f"👋 Hello! Viewing records for *{student_name}* ({batch_name}).\n\nTap below to choose an option:"
        footer_text = "TheTutorTrack • Tracking Simplified"
        button_text = "Select an Option"

        sections = [
            {
                "title": "Academic Tracking",
                "rows": [
                    {
                        "id": "cmd_attendance",
                        "title": "Attendance",
                        "description": "Check attendance rate & recent classes",
                    },
                    {
                        "id": "cmd_scores",
                        "title": "Test Scores",
                        "description": "View recent test marks & grades",
                    },
                    {
                        "id": "cmd_report",
                        "title": "Progress Report",
                        "description": "View monthly academic progress card",
                    },
                ],
            },
            {
                "title": "Schedule & Leave",
                "rows": [
                    {
                        "id": "cmd_schedule",
                        "title": "Class Schedule",
                        "description": "Next class timing, holidays & extra sessions",
                    },
                    {
                        "id": "cmd_leave",
                        "title": "Report Absence",
                        "description": "Inform teacher in advance of a leave",
                    },
                ],
            },
            {
                "title": "Fees & Support",
                "rows": [
                    {
                        "id": "cmd_fees",
                        "title": "Fee Dues & UPI Pay",
                        "description": "Check pending dues & 1-click UPI pay link",
                    },
                    {
                        "id": "cmd_ask",
                        "title": "Ask the Teacher",
                        "description": "Send a direct message to your teacher",
                    },
                ],
            },
        ]

        if has_multiple_students:
            sections[2]["rows"].append({
                "id": "cmd_switch_student",
                "title": "Switch Student",
                "description": "Change active child or subject batch",
            })

        validate_interactive_list_constraints(
            sections=sections,
            button_text=button_text,
            header_text=header_text,
            footer_text=footer_text,
        )

        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_dest,
            "type": "interactive",
            "interactive": {
                "type": "list",
                "header": {
                    "type": "text",
                    "text": header_text,
                },
                "body": {
                    "text": body_text,
                },
                "footer": {
                    "text": footer_text,
                },
                "action": {
                    "button": button_text,
                    "sections": sections,
                },
            },
        }

    @_clean_names
    def send_parent_concierge_menu(
        self,
        to_phone: str,
        student_name: str,
        batch_name: str,
        has_multiple_students: bool = False,
        phone_number_id: str = None,
        access_token: str = None,
    ) -> bool:
        """
        Sends Meta WhatsApp Cloud API (v25.0) Interactive List Message for Parent Concierge.
        Endpoint: POST https://graph.facebook.com/v25.0/{PHONE_NUMBER_ID}/messages
        """
        clean_dest = self.clean_phone(to_phone)
        payload = self.build_parent_concierge_menu_payload(
            to_phone=to_phone,
            student_name=student_name,
            batch_name=batch_name,
            has_multiple_students=has_multiple_students,
        )

        pid = (
            phone_number_id
            or os.environ.get("PHONE_NUMBER_ID")
            or os.environ.get("META_PHONE_NUMBER_ID")
            or os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
            or ""
        ).strip()
        token = (
            access_token
            or os.environ.get("META_ACCESS_TOKEN")
            or os.environ.get("META_WHATSAPP_ACCESS_TOKEN")
            or os.environ.get("WHATSAPP_ACCESS_TOKEN")
            or ""
        ).strip()

        if not pid or not token:
            logger.warning(
                f"Meta Cloud API credentials missing (PHONE_NUMBER_ID / META_ACCESS_TOKEN); cannot send interactive list to {clean_dest}."
            )
            return False

        api_version = (os.environ.get("META_API_VERSION") or "v22.0").strip()
        url = f"https://graph.facebook.com/{api_version}/{pid}/messages"
        body = json.dumps(payload).encode("utf-8")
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
                resp_data = resp.read().decode("utf-8")
                logger.info(f"Meta interactive list sent to {clean_dest}: {resp_data}")
                return True
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else ""
            logger.error(f"Failed to send Meta interactive list to {clean_dest}: HTTP {e.code} - {err_body}")
            return False
        except Exception as e:
            logger.error(f"Failed to send Meta interactive list to {clean_dest}: {e}")
            return False

    def build_with_menu_button_payload(self, to_phone: str, body_text: str) -> dict:
        """Build the JSON payload for Meta Interactive Reply Button Message containing 'Main Menu'."""
        clean_dest = self.clean_phone(to_phone)
        buttons = [
            {
                "type": "reply",
                "reply": {
                    "id": "cmd_menu",
                    "title": "Main Menu",
                },
            }
        ]
        validate_interactive_reply_button_constraints(buttons=buttons, body_text=body_text)
        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_dest,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {
                    "text": body_text,
                },
                "action": {
                    "buttons": buttons,
                },
            },
        }

    def send_with_menu_button(
        self,
        to_phone: str,
        body_text: str,
        phone_number_id: str = None,
        access_token: str = None,
    ) -> bool:
        """
        Sends Meta WhatsApp Cloud API (v25.0) Interactive Reply Button Message with single 'Main Menu' button.
        Endpoint: POST https://graph.facebook.com/v25.0/{PHONE_NUMBER_ID}/messages
        """
        clean_dest = self.clean_phone(to_phone)
        try:
            payload = self.build_with_menu_button_payload(to_phone=to_phone, body_text=body_text)
        except ValueError as exc:  # too long for a button message; the caller sends plain text
            logger.info("Menu button left out: %s", exc)
            return False

        pid = (
            phone_number_id
            or os.environ.get("PHONE_NUMBER_ID")
            or os.environ.get("META_PHONE_NUMBER_ID")
            or os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
            or ""
        ).strip()
        token = (
            access_token
            or os.environ.get("META_ACCESS_TOKEN")
            or os.environ.get("META_WHATSAPP_ACCESS_TOKEN")
            or os.environ.get("WHATSAPP_ACCESS_TOKEN")
            or ""
        ).strip()

        if not pid or not token:
            logger.warning(
                f"Meta Cloud API credentials missing (PHONE_NUMBER_ID / META_ACCESS_TOKEN); cannot send interactive button reply to {clean_dest}."
            )
            return False

        api_version = (os.environ.get("META_API_VERSION") or "v22.0").strip()
        url = f"https://graph.facebook.com/{api_version}/{pid}/messages"
        body = json.dumps(payload).encode("utf-8")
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
                resp_data = resp.read().decode("utf-8")
                logger.info(f"Meta button reply sent to {clean_dest}: {resp_data}")
                return True
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else ""
            logger.error(f"Failed to send Meta button reply to {clean_dest}: HTTP {e.code} - {err_body}")
            return False
        except Exception as e:
            logger.error(f"Failed to send Meta button reply to {clean_dest}: {e}")
            return False

    def build_student_selection_list_payload(
        self,
        to_phone: str,
        students: list,
    ) -> dict:
        """Build the JSON payload for Meta Interactive List Message to select/switch student."""
        clean_dest = self.clean_phone(to_phone)
        rows = []
        for s in students[:10]:
            s_name = getattr(s, "name", "Student")[:24]
            batch = getattr(s, "batch", None)
            batch_name = getattr(batch, "name", "Main") if batch else "Main"
            course_class = getattr(batch, "course_class", None) if batch else None
            subject = getattr(course_class, "subject", "Class") if course_class else "Class"
            desc = f"{subject} ({batch_name})"[:72]
            rows.append({
                "id": f"select_student_{s.id}",
                "title": s_name,
                "description": desc,
            })

        sections = [
            {
                "title": "Your Children",
                "rows": rows,
            }
        ]
        button_text = "Select Student"
        header_text = "Switch Student"
        body_text = "Please choose which student or class batch you would like to view:"

        validate_interactive_list_constraints(
            sections=sections,
            button_text=button_text,
            header_text=header_text,
        )

        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_dest,
            "type": "interactive",
            "interactive": {
                "type": "list",
                "header": {
                    "type": "text",
                    "text": header_text,
                },
                "body": {
                    "text": body_text,
                },
                "action": {
                    "button": button_text,
                    "sections": sections,
                },
            },
        }

    def send_student_selection_list(
        self,
        to_phone: str,
        students: list,
        phone_number_id: str = None,
        access_token: str = None,
    ) -> bool:
        """
        Sends Meta WhatsApp Cloud API (v25.0) Interactive List Message to switch active child.
        """
        clean_dest = self.clean_phone(to_phone)
        payload = self.build_student_selection_list_payload(to_phone=to_phone, students=students)

        pid = (
            phone_number_id
            or os.environ.get("PHONE_NUMBER_ID")
            or os.environ.get("META_PHONE_NUMBER_ID")
            or os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
            or ""
        ).strip()
        token = (
            access_token
            or os.environ.get("META_ACCESS_TOKEN")
            or os.environ.get("META_WHATSAPP_ACCESS_TOKEN")
            or os.environ.get("WHATSAPP_ACCESS_TOKEN")
            or ""
        ).strip()

        if not pid or not token:
            logger.warning(
                f"Meta Cloud API credentials missing (PHONE_NUMBER_ID / META_ACCESS_TOKEN); cannot send interactive student list to {clean_dest}."
            )
            return False

        api_version = (os.environ.get("META_API_VERSION") or "v22.0").strip()
        url = f"https://graph.facebook.com/{api_version}/{pid}/messages"
        body = json.dumps(payload).encode("utf-8")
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
                resp_data = resp.read().decode("utf-8")
                logger.info(f"Meta student switch list sent to {clean_dest}: {resp_data}")
                return True
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else ""
            logger.error(f"Failed to send Meta student switch list to {clean_dest}: HTTP {e.code} - {err_body}")
            return False
        except Exception as e:
            logger.error(f"Failed to send Meta student switch list to {clean_dest}: {e}")
            return False


class ParentConversationStateManager:
    """
    Conversation state with a 15-minute TTL, keyed by parent wa_id.
    Manages states: IDLE, AWAITING_TEACHER_QUERY, AWAITING_LEAVE_REASON, and active_student_id.

    Stored in the whatsapp_parent_chat_states table, so a parent's next reply
    finds its place whichever gunicorn worker receives it (audit point 12;
    before, each of the 3 workers kept its own copy in memory). Writes use
    their own short transaction, never the request's session. Outside an app
    context, or if the table is missing, it falls back to memory.
    """

    STATE_IDLE = "IDLE"
    STATE_AWAITING_TEACHER_QUERY = "AWAITING_TEACHER_QUERY"
    STATE_AWAITING_LEAVE_REASON = "AWAITING_LEAVE_REASON"

    def __init__(self, ttl_seconds: int = 900):  # 15 minutes default
        self.ttl_seconds = ttl_seconds
        self._states: Dict[str, dict] = {}
        self._lock = threading.Lock()

    def _normalize_key(self, wa_id: str) -> str:
        clean = "".join(filter(str.isdigit, str(wa_id)))
        return (clean or str(wa_id).strip())[:32]

    # ── storage ────────────────────────────────────────────────────────
    def _table(self):
        from flask import has_app_context
        if not has_app_context():
            return None
        from app.models.student import WhatsAppParentChatState
        return WhatsAppParentChatState.__table__

    def _load(self, key: str) -> Optional[dict]:
        table = self._table()
        if table is not None:
            try:
                from app.extensions import db
                with db.engine.connect() as conn:
                    row = conn.execute(table.select().where(table.c.wa_id == key)).mappings().first()
                return dict(row) if row else None
            except Exception as e:  # noqa: BLE001
                logger.warning("Chat state read failed, using memory: %s", e)
        with self._lock:
            entry = self._states.get(key)
            return dict(entry) if entry else None

    def _save(self, key: str, data: dict) -> None:
        table = self._table()
        values = {
            "state": data["state"],
            "active_student_id": data.get("active_student_id"),
            "updated_at": data["updated_at"],
        }
        if table is not None:
            try:
                from app.extensions import db
                from sqlalchemy.exc import IntegrityError
                with db.engine.begin() as conn:
                    updated = conn.execute(
                        table.update().where(table.c.wa_id == key).values(**values)
                    ).rowcount
                    if not updated:
                        try:
                            with conn.begin_nested():
                                conn.execute(table.insert().values(wa_id=key, **values))
                        except IntegrityError:  # another worker inserted it first
                            conn.execute(table.update().where(table.c.wa_id == key).values(**values))
                return
            except Exception as e:  # noqa: BLE001
                logger.warning("Chat state write failed, using memory: %s", e)
        with self._lock:
            self._states[key] = dict(values)

    def _fresh(self) -> dict:
        return {"state": self.STATE_IDLE, "active_student_id": None, "updated_at": time.time()}

    # ── public interface (unchanged) ───────────────────────────────────
    def get_session(self, wa_id: str) -> dict:
        key = self._normalize_key(wa_id)
        session = self._load(key)
        if not session:
            return self._fresh()
        if time.time() - (session.get("updated_at") or 0) > self.ttl_seconds:
            # Expired: reset state to IDLE, keep the chosen student
            session["state"] = self.STATE_IDLE
            session["updated_at"] = time.time()
            self._save(key, session)
        return {
            "state": session["state"],
            "active_student_id": session.get("active_student_id"),
            "updated_at": session["updated_at"],
        }

    def get_state(self, wa_id: str) -> str:
        return self.get_session(wa_id).get("state", self.STATE_IDLE)

    def get_active_student_id(self, wa_id: str) -> Optional[int]:
        return self.get_session(wa_id).get("active_student_id")

    def set_state(self, wa_id: str, state: str, active_student_id: Optional[int] = None) -> None:
        key = self._normalize_key(wa_id)
        session = self._load(key) or self._fresh()
        session["state"] = state
        if active_student_id is not None:
            session["active_student_id"] = active_student_id
        session["updated_at"] = time.time()
        self._save(key, session)

    def set_active_student_id(self, wa_id: str, student_id: int) -> None:
        key = self._normalize_key(wa_id)
        session = self._load(key) or self._fresh()
        session["active_student_id"] = student_id
        session["updated_at"] = time.time()
        self._save(key, session)

    def reset(self, wa_id: str) -> None:
        key = self._normalize_key(wa_id)
        session = self._load(key)
        if session:
            session["state"] = self.STATE_IDLE
            session["updated_at"] = time.time()
            self._save(key, session)

    def clear(self) -> None:
        with self._lock:
            self._states.clear()
        table = self._table()
        if table is not None:
            try:
                from app.extensions import db
                with db.engine.begin() as conn:
                    conn.execute(table.delete())
            except Exception as e:  # noqa: BLE001
                logger.warning("Chat state clear failed: %s", e)


parent_state_manager = ParentConversationStateManager()
whatsapp_service = WhatsAppService()


def send_parent_concierge_menu(
    to_phone: str,
    student_name: str,
    batch_name: str,
    has_multiple_students: bool = False,
    **kwargs,
) -> bool:
    """Module-level helper to send Meta v25.0 Interactive List Concierge Menu."""
    return whatsapp_service.send_parent_concierge_menu(
        to_phone=to_phone,
        student_name=student_name,
        batch_name=batch_name,
        has_multiple_students=has_multiple_students,
        **kwargs,
    )


def send_with_menu_button(to_phone: str, body_text: str, **kwargs) -> bool:
    """Module-level helper to send response with quick Main Menu reply button."""
    return whatsapp_service.send_with_menu_button(to_phone=to_phone, body_text=body_text, **kwargs)


def send_student_selection_list(to_phone: str, students: list, **kwargs) -> bool:
    """Module-level helper to send interactive list of students to switch active child."""
    return whatsapp_service.send_student_selection_list(to_phone=to_phone, students=students, **kwargs)
