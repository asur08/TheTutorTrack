from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash

from flask_login import login_required, current_user
from app.services.payment_service import payment_service
import os

bp = Blueprint('payment', __name__, url_prefix='/payment')

@bp.route('/checkout')
@login_required
def checkout():
    """
    Sample checkout page to show the Razorpay integration.
    """
    # Amount is in paisa (e.g., 500.00 INR = 50000 paisa)
    amount = 50000 
    order = payment_service.create_order(amount, receipt=f"order_rcptid_{current_user.id}")
    
    if not order:
        flash("Failed to initialize payment. Please try again later.", "error")
        return redirect(url_for('teacher.dashboard'))

    return render_template('payment/checkout.html', 
                               order=order, 
                               key_id=payment_service.key_id,
                               user=current_user)

@bp.route('/verify', methods=['POST'])

@login_required
def verify():
    """
    Verify payment signature sent by Razorpay frontend.
    """
    data = request.json
    order_id = data.get('razorpay_order_id')
    payment_id = data.get('razorpay_payment_id')
    signature = data.get('razorpay_signature')

    if payment_service.verify_payment_signature(order_id, payment_id, signature):
        # Payment successful! 
        # Here you would typically:
        # 1. Update user's subscription in DB
        # 2. Log the transaction
        # 3. Send email confirmation
        return jsonify({"status": "success", "message": "Payment verified successfully!"})
    else:
        return jsonify({"status": "failure", "message": "Signature verification failed!"}), 400
