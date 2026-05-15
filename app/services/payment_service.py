import razorpay
import os
import logging
from flask import current_app

logger = logging.getLogger(__name__)

class RazorpayService:
    def __init__(self):
        # Prefer config from current_app if within request context, else fallback to env
        try:
            self.key_id = current_app.config.get('RAZORPAY_KEY_ID') or os.environ.get('RAZORPAY_KEY_ID')
            self.key_secret = current_app.config.get('RAZORPAY_KEY_SECRET') or os.environ.get('RAZORPAY_KEY_SECRET')
        except RuntimeError:
            # Outside of application context
            self.key_id = os.environ.get('RAZORPAY_KEY_ID')
            self.key_secret = os.environ.get('RAZORPAY_KEY_SECRET')

        if not self.key_id or not self.key_secret:
            logger.warning("Razorpay keys not found in config or environment. Using placeholders.")
            self.key_id = self.key_id or 'rzp_test_placeholder'
            self.key_secret = self.key_secret or 'secret_placeholder'

        self.client = razorpay.Client(auth=(self.key_id, self.key_secret))


    def create_order(self, amount: int, currency: str = "INR", receipt: str = None, notes: dict = None):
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
        try:
            order = self.client.order.create(data=data)
            return order
        except Exception as e:
            print(f"Razorpay Error: {e}")
            return None

    def verify_payment_signature(self, order_id: str, payment_id: str, signature: str):
        """
        Verifies the payment signature sent by the frontend.
        """
        if not self.client:
            return False
            
        params_dict = {
            'razorpay_order_id': order_id,
            'razorpay_payment_id': payment_id,
            'razorpay_signature': signature
        }
        try:
            self.client.utility.verify_payment_signature(params_dict)
            return True
        except Exception as e:
            print(f"Razorpay Verification Error: {e}")
            return False

payment_service = RazorpayService()
