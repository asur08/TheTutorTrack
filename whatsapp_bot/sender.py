"""
Modular WhatsApp Message Sender.
Supports both Meta Cloud API (v22.0 / v25.0) and Gupshup Enterprise REST API.
Switchable at runtime via WHATSAPP_PROVIDER in .env.
"""
import logging
import urllib.parse
import urllib.request
import json
from typing import Optional, Dict, Any, List

from . import config

logger = logging.getLogger("whatsapp_bot.sender")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


def clean_phone(phone_number: str) -> str:
    """Normalize phone number to digits only (E.164 without plus sign)."""
    raw = str(phone_number).replace("whatsapp:", "").strip()
    digits = "".join(filter(str.isdigit, raw))
    # Ten digits with no country code are an Indian number. With a "+" the
    # country code is already there (+65 9123 4567 also has ten digits).
    if not raw.startswith("+") and len(digits) == 10 and digits[0] in "6789":
        digits = "91" + digits
    return digits


class WhatsAppSender:
    """Unified sender interface for Meta Cloud API and Gupshup."""

    def __init__(self):
        self.default_provider = config.WHATSAPP_PROVIDER

    def send_meta_text(self, to_number: str, message: str) -> Dict[str, Any]:
        """Send free-form text message via Meta Cloud API."""
        clean_to = clean_phone(to_number)
        token = config.META_ACCESS_TOKEN
        phone_id = config.PHONE_NUMBER_ID
        api_version = config.META_API_VERSION or "v22.0"

        if not token or not phone_id:
            logger.warning("[MOCK META] Missing META_ACCESS_TOKEN or PHONE_NUMBER_ID. Logging mock dispatch.")
            return {"success": True, "mock": True, "provider": "meta", "to": clean_to, "message": message}

        url = f"https://graph.facebook.com/{api_version}/{phone_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_to,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": message,
            },
        }

        body_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body_bytes,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp_json = json.loads(resp.read().decode("utf-8"))
                logger.info(f"[META CLOUD API] Message sent successfully to {clean_to}: {resp_json}")
                return {"success": True, "provider": "meta", "response": resp_json}
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            logger.error(f"[META CLOUD API ERROR] HTTP {e.code}: {err_body}")
            try:
                err_json = json.loads(err_body)
            except Exception:
                err_json = {"raw": err_body}
            return {"success": False, "provider": "meta", "status_code": e.code, "error": err_json}
        except Exception as e:
            logger.error(f"[META CLOUD API EXCEPTION] Failed to send message: {e}")
            return {"success": False, "provider": "meta", "error": str(e)}

    def send_meta_template(
        self,
        to_number: str,
        template_name: str,
        language_code: str = "en",
        components: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Send an approved WhatsApp template via Meta Cloud API."""
        clean_to = clean_phone(to_number)
        token = config.META_ACCESS_TOKEN
        phone_id = config.PHONE_NUMBER_ID
        api_version = config.META_API_VERSION or "v22.0"

        url = f"https://graph.facebook.com/{api_version}/{phone_id}/messages"
        template_payload = {
            "name": template_name,
            "language": {"code": language_code},
        }
        if components:
            template_payload["components"] = components

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_to,
            "type": "template",
            "template": template_payload,
        }

        body_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body_bytes,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp_json = json.loads(resp.read().decode("utf-8"))
                return {"success": True, "provider": "meta", "response": resp_json}
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            logger.error(f"[META TEMPLATE ERROR] HTTP {e.code}: {err_body}")
            return {"success": False, "provider": "meta", "status_code": e.code, "error": err_body}
        except Exception as e:
            return {"success": False, "provider": "meta", "error": str(e)}

    def send_gupshup_text(self, to_number: str, message: str) -> Dict[str, Any]:
        """Send message via Gupshup Enterprise REST API (burns ₹1,000 prepaid credits)."""
        clean_to = clean_phone(to_number)
        api_key = config.GUPSHUP_API_KEY
        app_name = config.GUPSHUP_APP_NAME
        source = config.GUPSHUP_SOURCE_NUMBER

        if not api_key or not app_name or not source or api_key == "your_gupshup_api_key_here":
            logger.warning("[MOCK GUPSHUP] Missing Gupshup credentials. Logging mock dispatch.")
            return {"success": True, "mock": True, "provider": "gupshup", "to": clean_to, "message": message}

        url = "https://api.gupshup.io/wa/api/v1/msg"
        params = {
            "channel": "whatsapp",
            "source": clean_phone(source),
            "destination": clean_to,
            "message": message,
            "src.name": app_name,
        }
        body_bytes = urllib.parse.urlencode(params).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body_bytes,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "apikey": api_key,
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp_text = resp.read().decode("utf-8")
                logger.info(f"[GUPSHUP API] Dispatched to {clean_to}: {resp_text}")
                return {"success": True, "provider": "gupshup", "response": resp_text}
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            logger.error(f"[GUPSHUP ERROR] HTTP {e.code}: {err_body}")
            return {"success": False, "provider": "gupshup", "status_code": e.code, "error": err_body}
        except Exception as e:
            logger.error(f"[GUPSHUP EXCEPTION] Failed to send via Gupshup: {e}")
            return {"success": False, "provider": "gupshup", "error": str(e)}

    def send_message(self, to_number: str, message: str, provider: Optional[str] = None) -> Dict[str, Any]:
        """
        Unified dispatch: routes to Meta or Gupshup based on config or runtime override.
        """
        chosen_provider = (provider or config.WHATSAPP_PROVIDER or "meta").lower().strip()
        logger.info(f"Dispatching message via provider: '{chosen_provider}' to {to_number}")

        if chosen_provider == "gupshup":
            return self.send_gupshup_text(to_number=to_number, message=message)
        else:
            return self.send_meta_text(to_number=to_number, message=message)


# Singleton sender instance
sender = WhatsAppSender()
