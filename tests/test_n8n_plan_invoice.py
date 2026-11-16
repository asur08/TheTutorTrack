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
