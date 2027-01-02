from unittest.mock import patch, MagicMock
from app.services.payment_service import payment_service
from blueprints.payment import _fire_plan_purchase_event_webhook


def test_fire_n8n_plan_event_not_configured(monkeypatch):
    """If neither N8N_PLAN_INVOICE_WEBHOOK nor N8N_FEE_WEBHOOK is set, returns False and does not raise."""
    monkeypatch.delenv("N8N_PLAN_INVOICE_WEBHOOK", raising=False)
    monkeypatch.delenv("N8N_FEE_WEBHOOK", raising=False)
    result = payment_service.fire_n8n_plan_event({"test": "data"})
    assert result is False


def test_fire_n8n_plan_event_success(monkeypatch):
    """When webhook URL is configured and server returns 200, returns True."""
    monkeypatch.setenv("N8N_PLAN_INVOICE_WEBHOOK", "https://n8n.example.com/webhook/plan-invoice")
    mock_post = MagicMock()
    mock_post.return_value.ok = True
    mock_post.return_value.status_code = 200

    with patch("requests.post", mock_post):
        result = payment_service.fire_n8n_plan_event({"event": "plan_purchased", "amount_inr": 599.0})
        assert result is True
        mock_post.assert_called_once_with(
            "https://n8n.example.com/webhook/plan-invoice",
            json={"event": "plan_purchased", "amount_inr": 599.0},
            headers={},
            timeout=5,
        )


def test_fire_n8n_plan_event_network_exception_safe(monkeypatch):
    """When POST raises an exception, fire_n8n_plan_event catches it and returns False."""
    monkeypatch.setenv("N8N_PLAN_INVOICE_WEBHOOK", "https://n8n.example.com/webhook/plan-invoice")

    def _fail(*args, **kwargs):
        raise ConnectionError("DNS resolution failed")

    with patch("requests.post", _fail):
        result = payment_service.fire_n8n_plan_event({"event": "plan_purchased"})
        assert result is False


def test_fire_plan_purchase_event_webhook_builds_payload(app):
    """Test payload construction with monthly and annual plan pricing."""
    with app.app_context():
        mock_user = MagicMock()
        mock_user.id = 99
        mock_user.username = "priya.teacher@example.com"
        mock_user.email = "priya.teacher@example.com"
        mock_user.display_name = "Ms. Priya"
        mock_user.phone_number = "+919876543210"

        with patch.object(payment_service, "fire_n8n_plan_event") as mock_fire:
            # 1. Monthly Pro Lite
            _fire_plan_purchase_event_webhook(
                user=mock_user,
                plan_type="pro_lite",
                billing_cycle="monthly",
                payment_id="pay_123",
                order_id="order_456",
            )
            mock_fire.assert_called_once()
            call_payload = mock_fire.call_args[0][0]
            assert call_payload["event"] == "plan_purchased"
            assert call_payload["user_id"] == 99
            assert call_payload["teacher_name"] == "Ms. Priya"
            assert call_payload["teacher_email"] == "priya.teacher@example.com"
            assert call_payload["teacher_phone"] == "+919876543210"
            assert call_payload["plan_type"] == "pro_lite"
            assert call_payload["plan_title"] == "Pro Lite"
            assert call_payload["billing_cycle"] == "monthly"
            assert call_payload["amount_inr"] == 599.0
            assert call_payload["payment_id"] == "pay_123"
            assert call_payload["order_id"] == "order_456"

        with patch.object(payment_service, "fire_n8n_plan_event") as mock_fire:
            # 2. Annual Pro Lite
            _fire_plan_purchase_event_webhook(
                user=mock_user,
                plan_type="pro_lite",
                billing_cycle="annual",
                payment_id="pay_789",
                order_id="order_999",
            )
            call_payload = mock_fire.call_args[0][0]
            assert call_payload["billing_cycle"] == "annual"
            assert call_payload["amount_inr"] == 5999.0


def test_send_invoice_whatsapp_unauthorized(client, monkeypatch):
    """Calling /api/n8n/send-invoice-whatsapp without valid X-N8N-Internal-Token fails with 401."""
    monkeypatch.setenv("N8N_INTERNAL_SECRET", "test-secret-123")
    res = client.post(
        "/api/n8n/send-invoice-whatsapp",
        json={"teacher_phone": "+919876543210", "pdf_url": "https://example.com/inv.pdf"},
        headers={"X-N8N-Internal-Token": "wrong-token"},
    )
    assert res.status_code == 401


def test_send_invoice_whatsapp_missing_fields(client, monkeypatch):
    """Calling /api/n8n/send-invoice-whatsapp missing phone or pdf_url/media_id returns 400."""
    monkeypatch.setenv("N8N_INTERNAL_SECRET", "test-secret-123")
    headers = {"X-N8N-Internal-Token": "test-secret-123"}

    # Missing teacher_phone
    res = client.post(
        "/api/n8n/send-invoice-whatsapp",
        json={"pdf_url": "https://example.com/inv.pdf"},
        headers=headers,
    )
    assert res.status_code == 400
    assert "teacher_phone required" in res.get_json()["message"]

    # Missing pdf_url and media_id
    res2 = client.post(
        "/api/n8n/send-invoice-whatsapp",
        json={"teacher_phone": "+919876543210"},
        headers=headers,
    )
    assert res2.status_code == 400
    assert "Either pdf_url or media_id is required" in res2.get_json()["message"]


def test_send_invoice_whatsapp_success_with_pdf_url(client, monkeypatch):
    """Successfully dispatch invoice with pdf_url via /api/n8n/send-invoice-whatsapp."""
    monkeypatch.setenv("N8N_INTERNAL_SECRET", "test-secret-123")
    headers = {"X-N8N-Internal-Token": "test-secret-123"}

    with patch("app.services.whatsapp_service.whatsapp_service.send_invoice_document", return_value=True) as mock_send:
        res = client.post(
            "/api/n8n/send-invoice-whatsapp",
            json={
                "teacher_phone": "+919876543210",
                "teacher_name": "Ms. Priya",
                "plan_title": "Pro Lite",
                "amount_inr": 599.0,
                "invoice_number": "INV/2026/00001",
                "pdf_url": "https://the-tutor-track.odoo.com/report/pdf/1",
                "payment_id": "pay_xyz123",
            },
            headers=headers,
        )
        assert res.status_code == 200
        data = res.get_json()
        assert data["success"] is True
        assert data["invoice_number"] == "INV/2026/00001"
        mock_send.assert_called_once_with(
            to_number="+919876543210",
            document_url="https://the-tutor-track.odoo.com/report/pdf/1",
            invoice_number="INV/2026/00001",
            teacher_name="Ms. Priya",
            plan_title="Pro Lite",
            amount_inr=599.0,
            payment_id="pay_xyz123",
        )


def test_send_invoice_whatsapp_success_with_media_id(client, monkeypatch):
    """Successfully dispatch invoice with pre-uploaded media_id via Meta Cloud API."""
    monkeypatch.setenv("N8N_INTERNAL_SECRET", "test-secret-123")
    headers = {"X-N8N-Internal-Token": "test-secret-123"}

    with patch("app.services.whatsapp_service.whatsapp_service.send_meta_document_media_id", return_value=True) as mock_send:
        res = client.post(
            "/api/n8n/send-invoice-whatsapp",
            json={
                "teacher_phone": "+919876543210",
                "teacher_name": "Ms. Priya",
                "plan_title": "Pro Lite",
                "amount_inr": 599.0,
                "invoice_number": "INV/2026/00001",
                "media_id": "meta_media_9999",
                "payment_id": "pay_xyz123",
            },
            headers=headers,
        )
        assert res.status_code == 200
        data = res.get_json()
        assert data["success"] is True
        mock_send.assert_called_once()
        call_kwargs = mock_send.call_args[1]
        assert call_kwargs["to_number"] == "+919876543210"
        assert call_kwargs["media_id"] == "meta_media_9999"
        assert "Invoice_INV_2026_00001.pdf" == call_kwargs["filename"]
        assert "₹599.00" in call_kwargs["caption"]


def test_whatsapp_service_send_invoice_document(monkeypatch):
    """Test send_invoice_document formats caption and calls send_document."""
    from app.services.whatsapp_service import whatsapp_service

    with patch.object(whatsapp_service, "send_document", return_value=True) as mock_doc:
        result = whatsapp_service.send_invoice_document(
            to_number="+919876543210",
            document_url="https://example.com/invoice.pdf",
            invoice_number="INV/2026/00005",
            teacher_name="Anand Suresh",
            plan_title="Pro",
            amount_inr=1499.0,
            payment_id="pay_abc123",
        )
        assert result is True
        mock_doc.assert_called_once()
        call_args = mock_doc.call_args[1]
        assert call_args["to_number"] == "+919876543210"
        assert call_args["document_url"] == "https://example.com/invoice.pdf"
        assert call_args["filename"] == "Invoice_INV_2026_00005.pdf"
        assert "Anand Suresh" in call_args["caption"]
        assert "Pro" in call_args["caption"]
        assert "₹1499.00" in call_args["caption"]
        assert "pay_abc123" in call_args["caption"]


def test_whatsapp_service_send_meta_document(monkeypatch):
    """Test send_meta_document correctly formats Meta WhatsApp Cloud API request."""
    import json
    from app.services.whatsapp_service import whatsapp_service

    monkeypatch.setenv("PHONE_NUMBER_ID", "10987654321")
    monkeypatch.setenv("META_ACCESS_TOKEN", "EAAtesttoken123")
    monkeypatch.setenv("META_API_VERSION", "v22.0")

    mock_urlopen = MagicMock()
    mock_resp = MagicMock()
    mock_resp.read.return_value = b'{"messages": [{"id": "wamid.HBg..."}]}'
    mock_urlopen.return_value.__enter__.return_value = mock_resp

    with patch("urllib.request.urlopen", mock_urlopen):
        ok = whatsapp_service.send_meta_document(
            to_number="+91 98765 43210",
            document_url="https://the-tutor-track.odoo.com/report/pdf/1",
            filename="Invoice_INV_2026_00001.pdf",
            caption="Here is your invoice",
        )
        assert ok is True
        mock_urlopen.assert_called_once()
        req = mock_urlopen.call_args[0][0]
        assert "graph.facebook.com/v22.0/10987654321/messages" in req.full_url
        assert req.headers["Authorization"] == "Bearer EAAtesttoken123"
        body = json.loads(req.data.decode("utf-8"))
        assert body["to"] == "919876543210"
        assert body["type"] == "document"
        assert body["document"]["link"] == "https://the-tutor-track.odoo.com/report/pdf/1"
        assert body["document"]["filename"] == "Invoice_INV_2026_00001.pdf"
        assert body["document"]["caption"] == "Here is your invoice"
