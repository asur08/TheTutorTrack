import razorpay
import os
import logging
from flask import current_app

logger = logging.getLogger(__name__)

class RazorpayService:
    def __init__(self):
        self.key_id = os.environ.get('RAZORPAY_KEY_ID', 'rzp_test_placeholder')
        self.key_secret = os.environ.get('RAZORPAY_KEY_SECRET', 'secret_placeholder')
        self.client = razorpay.Client(auth=(self.key_id, self.key_secret))

    def create_order(self, amount_in_paisa, currency='INR', receipt=None, notes=None):
        """
        Create a Razorpay order.
        amount_in_paisa: 100 INR = 10000 paisa
        """
        try:
            data = {
                'amount': amount_in_paisa,
                'currency': currency,
                'receipt': receipt,
                'notes': notes or {},
                'payment_capture': 1  # Auto capture
            }
            order = self.client.order.create(data=data)
            return order
        except Exception as e:
            logger.error(f"Razorpay Order Creation Failed: {str(e)}")
            return None

    def verify_payment_signature(self, razorpay_order_id, razorpay_payment_id, razorpay_signature):
        """
        Verify the signature of the payment to ensure it's authentic.
        """
        try:
            params_dict = {
                'razorpay_order_id': razorpay_order_id,
                'razorpay_payment_id': razorpay_payment_id,
                'razorpay_signature': razorpay_signature
            }
            self.client.utility.verify_payment_signature(params_dict)
            return True
        except Exception as e:
            logger.error(f"Razorpay Signature Verification Failed: {str(e)}")
            return False

# Global instance
payment_service = RazorpayService()
