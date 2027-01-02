from __future__ import annotations
import hashlib
import hmac
import os
import logging
import razorpay
from flask import current_app

logger = logging.getLogger(__name__)

class RazorpayService:
    def __init__(self):
        self._cached_client = None
        self._cached_keys = None

    @property
    def key_id(self) -> str | None:
        try:
            return current_app.config.get('RAZORPAY_KEY_ID') or os.environ.get('RAZORPAY_KEY_ID')
        except RuntimeError:
            return os.environ.get('RAZORPAY_KEY_ID')

    @property
    def key_secret(self) -> str | None:
        try:
            return current_app.config.get('RAZORPAY_KEY_SECRET') or os.environ.get('RAZORPAY_KEY_SECRET')
        except RuntimeError:
            return os.environ.get('RAZORPAY_KEY_SECRET')

    @property
    def is_configured(self) -> bool:
        return bool(self.key_id and self.key_secret)

    @property
    def client(self) -> razorpay.Client | None:
        kid = self.key_id
        ksec = self.key_secret
        if not kid or not ksec:
            logger.error(
                "Razorpay keys not configured. Set RAZORPAY_KEY_ID and "
                "RAZORPAY_KEY_SECRET in environment or app config."
            )
            return None
        if self._cached_client is None or self._cached_keys != (kid, ksec):
            try:
                self._cached_client = razorpay.Client(auth=(kid, ksec))
                self._cached_keys = (kid, ksec)
            except Exception as e:
                logger.error("Failed to initialize Razorpay client: %s", e)
                return None
        return self._cached_client

    def create_subscription(self, plan_id: str, notes: dict | None = None, trial_days: int = 60):
        """
        Creates a Razorpay Subscription with a trial period.
        :param plan_id: The ID of the plan from Razorpay Dashboard
        :param notes: Metadata for the subscription
        :param trial_days: Number of days for the trial (billing starts after this)
        """
        if not self.client:
            logger.error("Razorpay client not initialized.")
            return None

        import time
        data = {
            "plan_id": plan_id,
            "total_count": 12,  # 1 year for now, or could be unlimited
            "quantity": 1,
            "customer_notify": 1,
            "notes": notes or {}
        }
        if trial_days:  # billing starts after the trial, otherwise at once
            data["start_at"] = int(time.time()) + (trial_days * 24 * 60 * 60)

        try:
            subscription = self.client.subscription.create(data=data)
            return subscription
        except Exception as e:
            logger.error("Razorpay Subscription Error: %s", e)
            return None


    def cancel_subscription(self, subscription_id: str) -> bool:
        """Stop a subscription now, so nothing more is charged."""
        if not self.client:
            return False
        try:
            self.client.subscription.cancel(subscription_id, {"cancel_at_cycle_end": 0})
            return True
        except Exception as e:  # noqa: BLE001
            logger.error("Could not cancel subscription %s: %s", subscription_id, e)
            return False

    def create_order(self, amount: int, currency: str = "INR", receipt: str | None = None, notes: dict | None = None):
        """
        Creates a Razorpay Order.
        :param amount: Amount in paisa (e.g., 500 INR = 50000)
        :param currency: Currency code (default: INR)
        :param receipt: Receipt ID for tracking
        :param notes: Key-value pairs for additional metadata
        :return: Order object or None
        """
        if not self.client:
            return None

        data = {
            "amount": amount,
            "currency": currency,
            "receipt": receipt,
            "notes": notes or {}
        }
        return self.client.order.create(data=data)

    def verify_payment_signature(self, order_id: str, payment_id: str, signature: str) -> bool:
        """
        Verifies the payment signature sent by the frontend using HMAC-SHA256(order_id + '|' + payment_id, KEY_SECRET).
        """
        secret = self.key_secret
        if not secret or not order_id or not payment_id or not signature:
            return False

        try:
            body = f"{order_id}|{payment_id}".encode("utf-8")
            generated_signature = hmac.new(
                secret.encode("utf-8"),
                body,
                hashlib.sha256
            ).hexdigest()
            return hmac.compare_digest(generated_signature, str(signature))
        except Exception as e:
            logger.error("Razorpay signature verification error: %s", e)
            return False

    def verify_subscription_signature(
        self, payment_id: str, subscription_id: str, signature: str
    ) -> bool:
        """
        Verifies a Razorpay subscription payment signature.
        Uses payment_id + '|' + subscription_id as the expected payload.
        """
        if not self.client:
            return False

        params_dict = {
            'razorpay_payment_id': payment_id,
            'razorpay_subscription_id': subscription_id,
            'razorpay_signature': signature,
        }
        try:
            self.client.utility.verify_subscription_payment_signature(params_dict)
            return True
        except Exception as e:
            logger.error(f"Razorpay subscription verification error: {e}")
            return False

    def verify_webhook_signature(self, payload_body: bytes, signature: str) -> bool:
        """
        Verify Razorpay webhook signature using HMAC-SHA256.
        Set RAZORPAY_WEBHOOK_SECRET in env to match your Razorpay dashboard webhook secret.
        """
        webhook_secret = os.environ.get("RAZORPAY_WEBHOOK_SECRET", "")
        if not webhook_secret:
            logger.warning(
                "RAZORPAY_WEBHOOK_SECRET not configured — cannot verify webhook. "
                "Set it in .env to match your Razorpay dashboard webhook secret."
            )
            return False
        expected = hmac.new(
            webhook_secret.encode("utf-8"), payload_body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    @staticmethod
    def _n8n_headers() -> dict:
        """Proves to n8n that an event is ours. Set N8N_WEBHOOK_SECRET to the
        value of the "Header Auth" credential on the n8n Webhook nodes."""
        secret = os.environ.get("N8N_WEBHOOK_SECRET")
        return {"X-TutorTrack-Secret": secret} if secret else {}

    def fire_n8n_fee_event(self, payload: dict) -> bool:
        """
        POST a fee lifecycle event to n8n webhook. Non-blocking best-effort — never raises.
        Set N8N_FEE_WEBHOOK in env to the n8n Webhook Trigger node URL.

        payload["event"] differentiates event types in n8n:
          - "fee_paid"    — Razorpay payment confirmed (online)
          - "fee_claimed" — Student claims offline payment; teacher must verify
        """
        webhook_url = os.environ.get("N8N_FEE_WEBHOOK")
        if not webhook_url:
            logger.debug("N8N_FEE_WEBHOOK not set — skipping n8n notification")
            return False
        try:
            import requests
            resp = requests.post(webhook_url, json=payload, headers=self._n8n_headers(), timeout=5)
            if not resp.ok:
                logger.warning("n8n fee webhook returned HTTP %s", resp.status_code)
            return resp.ok
        except Exception as exc:
            logger.warning("n8n fee webhook failed (non-fatal): %s", exc)
            return False

    def fire_n8n_plan_event(self, payload: dict) -> bool:
        """
        POST a plan purchase / subscription event to n8n webhook for Odoo invoice generation & emailing.
        Non-blocking best-effort — never raises.
        Set N8N_PLAN_INVOICE_WEBHOOK (or fallback N8N_FEE_WEBHOOK) in env.

        payload structure:
          - "event": "plan_purchased"
          - "user_id": int
          - "teacher_name": str
          - "teacher_email": str
          - "teacher_phone": Optional[str]
          - "plan_type": str
          - "plan_title": str
          - "billing_cycle": str ("monthly" | "annual")
          - "amount_inr": float
          - "payment_id": Optional[str]
          - "order_id": Optional[str]
          - "purchased_at": str (ISO 8601 UTC)
        """
        webhook_url = os.environ.get("N8N_PLAN_INVOICE_WEBHOOK") or os.environ.get("N8N_FEE_WEBHOOK")
        if not webhook_url:
            logger.debug(
                "Neither N8N_PLAN_INVOICE_WEBHOOK nor N8N_FEE_WEBHOOK configured — skipping n8n plan event"
            )
            return False
        try:
            import requests
            resp = requests.post(webhook_url, json=payload, headers=self._n8n_headers(), timeout=5)
            if not resp.ok:
                logger.warning("n8n plan invoice webhook returned HTTP %s", resp.status_code)
            return resp.ok
        except Exception as exc:
            logger.warning("n8n plan invoice webhook failed (non-fatal): %s", exc)
            return False


payment_service = RazorpayService()
