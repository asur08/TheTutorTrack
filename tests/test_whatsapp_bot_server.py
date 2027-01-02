"""
Unit and integration tests for WhatsApp Bot Server (FastAPI).
Verifies Meta handshake, HMAC-SHA256 signature check, and inbound message handling.
"""
import hashlib
import hmac
import json
import pytest
from httpx import ASGITransport, AsyncClient

from whatsapp_bot.server import app
from whatsapp_bot import config


@pytest.mark.asyncio
async def test_root_and_health():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "online"
        assert "provider" in data

        resp_h = await ac.get("/health")
        assert resp_h.status_code == 200
        assert resp_h.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_meta_webhook_verification_handshake_success(monkeypatch):
    """Valid hub.mode and hub.verify_token must return the challenge integer/string directly."""
    monkeypatch.setattr(config, "VERIFY_TOKEN", "test-verify-token")
    challenge = "1158201244"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get(
            "/webhook",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": config.VERIFY_TOKEN,
                "hub.challenge": challenge,
            },
        )
        assert resp.status_code == 200
        assert resp.text == challenge


@pytest.mark.asyncio
async def test_meta_webhook_verification_handshake_invalid():
    """Invalid token or mode must return 403."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get(
            "/webhook",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "wrong_token",
                "hub.challenge": "123",
            },
        )
        assert resp.status_code == 403


@pytest.mark.asyncio
async def test_inbound_meta_message_webhook(monkeypatch):
    """Incoming Meta Cloud API text message must return 200 and trigger concierge auto-reply."""
    dispatched = []
    from whatsapp_bot.sender import sender
    monkeypatch.setattr(
        sender,
        "send_message",
        lambda to_number, message, provider=None: dispatched.append((to_number, message)) or {"success": True},
    )

    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": config.WABA_ID,
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "messages": [
                                {
                                    "from": "917736471270",
                                    "id": "wamid.TEST1234",
                                    "timestamp": "1732000000",
                                    "text": {"body": "/attendance"},
                                    "type": "text",
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }

    raw_bytes = json.dumps(payload).encode("utf-8")
    sig = "sha256=" + hmac.new(b"test_secret", raw_bytes, hashlib.sha256).hexdigest()
    monkeypatch.setattr(config, "META_APP_SECRET", "test_secret")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/webhook",
            content=raw_bytes,
            headers={"x-hub-signature-256": sig, "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "EVENT_RECEIVED"}

    # Verify background task fired auto-reply
    assert len(dispatched) == 1
    to_num, reply_body = dispatched[0]
    assert to_num == "917736471270"
    assert "Attendance Summary" in reply_body


@pytest.mark.asyncio
async def test_inbound_signature_rejection(monkeypatch):
    """Invalid signature must be rejected with 403."""
    monkeypatch.setattr(config, "META_APP_SECRET", "secret_key_123")
    raw_bytes = json.dumps({"test": "data"}).encode("utf-8")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/webhook",
            content=raw_bytes,
            headers={"x-hub-signature-256": "sha256=invalid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 403


@pytest.mark.asyncio
async def test_test_send_endpoint(monkeypatch):
    """POST /test-send should dispatch through sender."""
    dispatched = []
    from whatsapp_bot.sender import sender
    monkeypatch.setattr(
        sender,
        "send_message",
        lambda to_number, message, provider=None: dispatched.append((to_number, message)) or {"success": True, "mock": True},
    )

    monkeypatch.setenv("WHATSAPP_TEST_SEND_SECRET", "s3cret")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/test-send", json={"to": "917736471270", "message": "Manual test"},
                             headers={"X-Test-Secret": "s3cret"})
        assert resp.status_code == 200
        assert len(dispatched) == 1
