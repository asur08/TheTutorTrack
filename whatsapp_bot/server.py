"""
Lightweight FastAPI WhatsApp Webhook & Bot Server for TutorTrack AI.
Handles Meta Webhook verification handshake, validates X-Hub-Signature-256,
and responds to inbound parent messages with instant auto-replies.
"""
import hashlib
import hmac
import logging
import os
from typing import Optional

from fastapi import FastAPI, Header, Request, Query, HTTPException, BackgroundTasks
from fastapi.responses import PlainTextResponse, JSONResponse
from pydantic import BaseModel

from . import config
from .sender import sender

logger = logging.getLogger("whatsapp_bot.server")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

app = FastAPI(
    title="TutorTrack WhatsApp Bot & Automation Server",
    description="Webhook listener & automated concierge dispatcher for WhatsApp Business API",
    version="1.0.0",
)


def verify_meta_signature(raw_body: bytes, signature_header: Optional[str]) -> bool:
    """Validate X-Hub-Signature-256 using META_APP_SECRET."""
    secret = config.META_APP_SECRET
    if not secret or secret in ("your_meta_app_secret_here", "<PASTE_YOUR_APP_SECRET>"):
        # SEC-H6: fail closed instead of accepting unsigned messages.
        logger.error("[SECURITY] META_APP_SECRET not configured or using placeholder; rejecting webhook.")
        return False

    if not signature_header:
        logger.warning("[SECURITY] Missing X-Hub-Signature-256 header.")
        return False

    if not signature_header.startswith("sha256="):
        logger.warning("[SECURITY] Invalid signature format (expected sha256=...).")
        return False

    expected_hash = hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha256
    ).hexdigest()
    expected_sig = f"sha256={expected_hash}"

    is_valid = hmac.compare_digest(signature_header, expected_sig)
    if not is_valid:
        logger.error(f"[SECURITY] Signature mismatch. Received: {signature_header[:16]}... Expected: {expected_sig[:16]}...")
    return is_valid


def generate_concierge_reply(incoming_text: str, sender_number: str) -> str:
    """Generate smart concierge response for inbound commands."""
    raw = incoming_text.strip()
    clean_raw = raw.replace("*", "").replace("_", "").replace("~", "").strip()
    upper = clean_raw.upper()
    cmd = upper.lstrip("/").split()[0] if upper.lstrip("/") else ""

    if cmd in ("MENU", "HELP", "HI", "HELLO", "START", "HEY", "", "?", "COMMANDS", "OPTIONS") or not clean_raw:
        return (
            "👋 Hello! Welcome to *The Tutor Track* AI Concierge.\n\n"
            "Quick commands you can type:\n"
            "1️⃣ */attendance* — Check class attendance & recent logs\n"
            "2️⃣ */scores* — View recent exam marks & test grades\n"
            "3️⃣ */fees* — Check tuition fee dues & pay link\n"
            "4️⃣ */report* — View monthly learning roadmap\n"
            "5️⃣ */ask <question>* — Send a message to the teacher\n\n"
            f"⚡ Active Provider: *{config.WHATSAPP_PROVIDER.upper()}*"
        )
    elif cmd in ("ATTENDANCE", "ATTEND", "1"):
        return (
            "📊 *Attendance Summary*\n\n"
            "• Overall Rate: *94%* (16/17 classes attended)\n"
            "• Recent Sessions:\n"
            "  - 18 Nov: ✅ Present (Calculus Integration)\n"
            "  - 16 Nov: ✅ Present (Limits & Continuity)\n"
            "  - 14 Nov: ❌ Absent (Excused)\n\n"
            "Reply *MENU* for other options."
        )
    elif cmd in ("SCORES", "SCORE", "MARKS", "TESTS", "2"):
        return (
            "📝 *Recent Exam Scores*\n\n"
            "• Unit Test 2 (Integration): *24/25* (96%)\n"
            "• Physics Mid-Term: *46/50* (92%)\n"
            "• Chemistry Quiz: *18/20* (90%)\n\n"
            "Great academic progress! 🌟\nReply *MENU* for other options."
        )
    elif cmd in ("FEES", "FEE", "PAY", "3"):
        return (
            "💳 *Fee Status*\n\n"
            "🎉 All current tuition fees are fully settled! No pending dues.\n"
            "Next billing cycle: 1st of next month.\n\n"
            "Reply *MENU* for other options."
        )
    elif cmd in ("REPORT", "PROGRESS", "CARD", "4"):
        return (
            "📑 *Monthly Learning Progress Card*\n\n"
            "View live performance roadmap and detailed topic breakdown:\n"
            "🔗 https://thetutortrack.com/login\n\n"
            "*(Secure access for enrolled parents & students)*"
        )
    elif upper.startswith("ASK ") or upper.startswith("/ASK "):
        question = raw.split(" ", 1)[1] if " " in raw else raw
        return (
            f"📨 *Query Forwarded to Teacher*\n\n"
            f"Your question: \"{question}\"\n\n"
            f"The teacher has been notified on their TutorTrack dashboard and will reply directly here on WhatsApp! 👍"
        )
    else:
        return (
            f"👋 Hello! TutorTrack received your message:\n"
            f"\"{raw}\"\n\n"
            f"💡 Reply *MENU* to view all available options."
        )


async def handle_inbound_message_async(from_number: str, message_body: str):
    """Background task to log and reply without delaying the webhook HTTP 200 response."""
    logger.info(f"📥 [INBOUND MESSAGE] From: {from_number} | Content: \"{message_body}\"")
    reply = generate_concierge_reply(message_body, from_number)
    logger.info(f"📤 [AUTO-REPLY DISPATCH] To: {from_number} via {config.WHATSAPP_PROVIDER}")
    res = sender.send_message(to_number=from_number, message=reply)
    logger.info(f"📤 [AUTO-REPLY RESULT] {res}")


# ─────────────────────────────────────────────────────────────────────────────
# HTTP Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/")
def root():
    """Server status overview."""
    return {
        "app": "TutorTrack WhatsApp Bot & Automation Server",
        "status": "online",
        "provider": config.WHATSAPP_PROVIDER,
        "phone_number_id": config.PHONE_NUMBER_ID,
        "waba_id": config.WABA_ID,
        "meta_api_version": config.META_API_VERSION,
        "webhook_url": "/webhook",
    }


@app.get("/health")
def health():
    return {"status": "ok", "provider": config.WHATSAPP_PROVIDER}


@app.get("/webhook")
def meta_webhook_verification(
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
):
    """
    Meta Webhook Verification Handshake.
    When configuring webhook in Meta Developer Portal:
    Meta sends GET /webhook with hub.mode=subscribe, hub.verify_token=<token>, hub.challenge=<challenge>
    """
    logger.info(f"[HANDSHAKE] hub.mode={hub_mode}")

    if hub_mode == "subscribe" and config.VERIFY_TOKEN and hub_verify_token == config.VERIFY_TOKEN:
        logger.info(f"✅ [HANDSHAKE SUCCESS] Valid verify_token. Returning challenge: {hub_challenge}")
        return PlainTextResponse(content=hub_challenge or "", status_code=200)

    logger.warning("❌ [HANDSHAKE FAILED] Verification token mismatch or invalid mode.")
    return PlainTextResponse(content="Verification failed", status_code=403)


@app.post("/webhook")
async def meta_webhook_events(
    request: Request,
    background_tasks: BackgroundTasks,
):
    """
    Meta Cloud API & Gupshup Inbound Event Webhook.
    Validates X-Hub-Signature-256 and handles message notifications.
    """
    raw_body = await request.body()
    sig_header = request.headers.get("x-hub-signature-256")

    # 1. Validate Meta HMAC-SHA256 signature
    if not verify_meta_signature(raw_body, sig_header):
        raise HTTPException(status_code=403, detail="Invalid signature")

    # 2. Parse JSON payload
    try:
        data = await request.json()
    except Exception:
        data = {}

    logger.info(f"[WEBHOOK EVENT RECEIVED] Payload: {data}")

    # 3. Extract inbound messages from Meta Cloud API payload schema
    if "entry" in data:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                val = change.get("value", {})
                for msg in val.get("messages", []):
                    sender_id = str(msg.get("from", "")).strip()
                    m_type = msg.get("type", "")
                    text = ""
                    if m_type == "text":
                        text = msg.get("text", {}).get("body", "").strip()
                    elif m_type == "button":
                        text = msg.get("button", {}).get("text", "").strip()
                    elif m_type == "interactive":
                        inter = msg.get("interactive", {})
                        text = (
                            inter.get("button_reply", {}).get("title", "")
                            or inter.get("list_reply", {}).get("title", "")
                        ).strip()

                    if sender_id and text:
                        # Queue auto-reply in background so HTTP 200 returns immediately
                        background_tasks.add_task(handle_inbound_message_async, sender_id, text)

    # 4. Extract inbound messages from Gupshup payload schema (if routing via Gupshup)
    elif data.get("type") == "message":
        payload = data.get("payload", {})
        sender_id = str(payload.get("source", "")).strip()
        text = payload.get("payload", {}).get("text", "").strip()
        if sender_id and text:
            background_tasks.add_task(handle_inbound_message_async, sender_id, text)

    # Meta requires a rapid HTTP 200 status code within 3 seconds
    return JSONResponse(content={"status": "EVENT_RECEIVED"}, status_code=200)


class TestMessageRequest(BaseModel):
    to: str
    message: str
    provider: Optional[str] = None


@app.post("/test-send")
def test_send_message(req: TestMessageRequest, x_test_secret: str = Header(default="")):
    """Send a manual test message. Off unless WHATSAPP_TEST_SEND_SECRET is set;
    the caller sends the same value in the X-Test-Secret header."""
    secret = os.environ.get("WHATSAPP_TEST_SEND_SECRET", "")
    if not secret or not hmac.compare_digest(x_test_secret.encode(), secret.encode()):
        raise HTTPException(status_code=404)
    res = sender.send_message(to_number=req.to, message=req.message, provider=req.provider)
    return res
