from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash, abort, current_app
from flask_login import login_required, current_user
from app.services.payment_service import payment_service
from app.extensions import csrf, limiter
import razorpay
import os
import datetime
from typing import Optional

bp = Blueprint('payment', __name__, url_prefix='/payment')

from app import CourseClass, FeeLedger, StudentProfile, User, db  # noqa: E402
from app.helpers import safe_commit  # noqa: E402
import logging  # noqa: E402

logger = logging.getLogger(__name__)


def _fire_fee_event_webhook(
    ledger: "FeeLedger", payment_id: str, *, event: str = "fee_paid"
) -> None:
    """Build fee event payload and fire to n8n. Never raises — best-effort only."""
    try:
        course = db.session.get(CourseClass, ledger.class_id)
        teacher = db.session.get(User, course.user_id) if course else None
        payload = {
            "event": event,
            "payment_id": payment_id,
            "ledger_id": ledger.id,
            "student_name": ledger.child_name,
            "amount_inr": ledger.amount_due,
            "month_year": ledger.month_year,
            "class_name": (
                f"Grade {course.grade_level} — {course.subject}" if course else "Unknown"
            ),
            "teacher_email": teacher.username if teacher else None,
            "teacher_name": (
                (teacher.display_name or teacher.username) if teacher else None
            ),
        }
        payment_service.fire_n8n_fee_event(payload)
    except Exception as exc:
        logger.warning("_fire_fee_event_webhook: failed to build/send payload: %s", exc)


def _fire_plan_purchase_event_webhook(
    user: "User",
    plan_type: str,
    billing_cycle: str = "monthly",
    payment_id: Optional[str] = None,
    order_id: Optional[str] = None,
    amount_inr: Optional[float] = None,
) -> None:
    """Build plan purchase event payload and fire to n8n for Odoo invoice generation & emailing.
    Never raises — best-effort only.
    """
    try:
        if not user:
            return
        from app.plan_limits import PLAN_CONFIG

        plan_cfg = PLAN_CONFIG.get(plan_type, {})
        plan_title = plan_cfg.get("display_name", plan_type.title())
        if amount_inr is None:
            if billing_cycle == "annual":
                amount_inr = float(plan_cfg.get("annual_price_inr", 0))
            else:
                amount_inr = float(plan_cfg.get("price_inr", 0))

        teacher_email = getattr(user, "email", None) or user.username
        payload = {
            "event": "plan_purchased",
            "user_id": user.id,
            "teacher_name": (user.display_name or user.username or "Teacher"),
            "teacher_email": teacher_email,
            "teacher_phone": getattr(user, "phone_number", None) or getattr(user, "phone", None),
            "plan_type": plan_type,
            "plan_title": plan_title,
            "billing_cycle": billing_cycle,
            "amount_inr": amount_inr,
            "payment_id": payment_id,
            "order_id": order_id,
            "purchased_at": datetime.datetime.now(datetime.UTC).isoformat(),
        }
        payment_service.fire_n8n_plan_event(payload)
    except Exception as exc:
        logger.warning("_fire_plan_purchase_event_webhook: failed to build/send payload: %s", exc)

# ---------------------------------------------------------------------------
# SEC-C4: server-side pricing and one-time fulfilment
# ---------------------------------------------------------------------------
# The browser used to send both the amount and the "notes" that say what was
# bought (plan, credits, which fee to mark paid). Anyone could pay Rs 1 for a
# Center plan or a million credits, mark another family's fee as paid, and
# replay the same receipt. Now:
#   * the server sets the price and the notes from its own tables;
#   * notes always name the signed-in buyer;
#   * fulfilment reads notes only from Razorpay's copy of the order;
#   * each order is fulfilled once (recorded in audit_logs).

# One price everywhere: taken from the pricing page's add-on list.
from app.plan_limits import ai_credit_pack as _ai_credit_pack  # noqa: E402
AI_CREDIT_PACK = _ai_credit_pack()
WHATSAPP_PACK = {"price_inr": 249, "whatsapp_credits": 1000}
PREMIUM_INSIGHT_PRICE_INR = 99
_FULFILLED_ACTION = "payment_fulfilled"


class OrderRejected(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _authed_user():
    if current_user and getattr(current_user, "is_authenticated", False):
        return current_user
    return None


def _owns_fee_ledger(user, ledger) -> bool:
    from services.family_access import may_pay
    return may_pay(user, ledger)


def _price_order(data):
    """Return (amount_paise, notes) decided by the server, or raise OrderRejected."""
    client_notes = data.get("notes") if isinstance(data.get("notes"), dict) else {}
    payment_type = str(client_notes.get("payment_type") or data.get("payment_type") or "standard")
    user = _authed_user()

    if payment_type == "standard":
        # Generic checkout page: the payer chooses the amount, nothing is granted.
        amount = data.get("amount")
        if amount is None:
            raise OrderRejected("Amount is required")
        try:
            amount = int(amount)
        except (ValueError, TypeError):
            raise OrderRejected("Amount must be an integer (in paise)")
        if amount < 100:
            raise OrderRejected("Amount must be at least 100 paise")
        return amount, {"payment_type": "standard"}

    if user is None:
        raise OrderRejected("Please sign in to continue.", 401)

    if payment_type in ("plan_upgrade", "subscription_upgrade"):
        from app.plan_limits import PLAN_CONFIG, plan_on_sale
        plan_type = str(client_notes.get("plan_type") or "").lower()
        cycle = "annual" if client_notes.get("billing_cycle") == "annual" else "monthly"
        cfg = PLAN_CONFIG.get(plan_type)
        if not cfg:
            raise OrderRejected("Unknown plan")
        if not plan_on_sale(plan_type):
            raise OrderRejected("This plan is not on sale right now")
        price_inr = cfg.get("annual_price_inr" if cycle == "annual" else "price_inr") or 0
        if price_inr <= 0:
            raise OrderRejected("This plan is free")
        if getattr(user, "role", "") != "teacher":
            raise OrderRejected("Only teachers can buy plans", 403)
        if user.is_trial_eligible:
            raise OrderRejected("You can use this plan free for now, so there is nothing to pay")
        amount = int(round(float(price_inr) * 100))
        notes = {
            "payment_type": "plan_upgrade",
            "plan_type": plan_type,
            "billing_cycle": cycle,
            "user_id": str(user.id),
            "amount_inr": str(price_inr),
        }
        try:
            from app.services.referral_service import referral_service
            discounted, was_discounted = referral_service.get_referral_discount_amount(
                user, plan_type, amount / 100.0, cycle)
            if was_discounted:
                notes["is_referral_discount"] = "true"
                notes["original_amount_paise"] = str(amount)
                amount = int(round(discounted * 100))
        except Exception as disc_err:
            logger.warning("Referral discount calculation skipped: %s", disc_err)
        return amount, notes

    if payment_type in ("whatsapp_topup", "whatsapp_credits_topup"):
        return WHATSAPP_PACK["price_inr"] * 100, {
            "payment_type": "whatsapp_topup",
            "whatsapp_credits": str(WHATSAPP_PACK["whatsapp_credits"]),
            "user_id": str(user.id),
        }

    if payment_type == "ai_credits_topup":
        return AI_CREDIT_PACK["price_inr"] * 100, {
            "payment_type": "ai_credits_topup",
            "credits": str(AI_CREDIT_PACK["credits"]),
            "user_id": str(user.id),
        }

    if payment_type == "premium_insight":
        child = db.session.get(StudentProfile, _safe_int(client_notes.get("item_id")))
        if not child or child.parent_id != user.id:
            raise OrderRejected("Not your child", 403)
        return PREMIUM_INSIGHT_PRICE_INR * 100, {
            "payment_type": "premium_insight", "item_id": str(child.id), "user_id": str(user.id),
        }

    if payment_type == "quest_pass":
        from services import quest_pass
        child = db.session.get(StudentProfile, _safe_int(client_notes.get("item_id")))
        if not child or not quest_pass.can_buy_for(user, child):
            raise OrderRejected("Not your child", 403)
        if not quest_pass.sales_enabled():
            raise OrderRejected("The Quest Pass is not on sale yet")
        return quest_pass.PRICE_INR * 100, {
            "payment_type": "quest_pass", "item_id": str(child.id), "user_id": str(user.id),
            "amount_inr": str(quest_pass.PRICE_INR),
        }

    if payment_type == "student_fee":
        ledger = db.session.get(FeeLedger, _safe_int(client_notes.get("item_id")))
        if not ledger or not _owns_fee_ledger(user, ledger):
            raise OrderRejected("Not your fee record", 403)
        if ledger.status == "confirmed":
            raise OrderRejected("This fee is already paid")
        return int(round(float(ledger.amount_due) * 100)), {
            "payment_type": "student_fee", "item_id": str(ledger.id), "user_id": str(user.id),
        }

    raise OrderRejected("Unknown payment type")


def _safe_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return -1


def _already_fulfilled(order_id) -> bool:
    from app.models import AuditLog
    return AuditLog.query.filter_by(
        action=_FULFILLED_ACTION, status="success", details=str(order_id)
    ).first() is not None


def _record_fulfilled(order_id, user_id=None) -> bool:
    """Claim this order before anything is granted. False if another request
    claimed it first (the database allows one row per order)."""
    from sqlalchemy.exc import IntegrityError
    from app.models import AuditLog
    db.session.add(AuditLog(
        user_id=user_id, action=_FULFILLED_ACTION, status="success", details=str(order_id),
    ))
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        return False
    return True


def _activate_paid_plan(user, plan_type, *, current_end=None, days=None) -> bool:
    """Give the plan that was paid for. False for a deleted account: a late
    payment must not bring it back."""
    from app.plan_limits import activate_plan
    from services.plan_expiry import record_paid_period
    if user.account_status == 'deleted':
        logger.error("Payment for deleted account %s: refund it in Razorpay", user.id)
        return False
    previous = user.plan_type
    activate_plan(user, plan_type)
    if user.account_status != 'suspended':
        user.account_status = 'active'
    record_paid_period(user, current_end=current_end, days=days, previous_plan=previous)
    return True


def _activate_subscription(user, subscription) -> bool:
    """Give a subscription's plan once for each period. False if nothing changed."""
    notes = subscription.get("notes") or {}
    # During a free trial there is no billing period yet: it starts at start_at.
    end = subscription.get("current_end") or subscription.get("start_at")
    sub_id = subscription.get("id")
    key = f"{sub_id}:{end or 'start'}"
    if user.account_status == 'deleted':
        _activate_paid_plan(user, notes.get("plan_type", "pro"))  # only logs
        return False
    if _already_fulfilled(key) or not _record_fulfilled(key, user.id):
        return False
    meta = user.app_metadata or {}
    meta["razorpay_subscription_id"] = sub_id  # so that deleting the account can stop it
    user.app_metadata = meta
    return _activate_paid_plan(user, notes.get("plan_type", "pro"), current_end=end)


def _payment_matches_order(order, payment_id) -> bool:
    """Best-effort check that the captured payment covers the order amount."""
    try:
        payment = payment_service.client.payment.fetch(payment_id)
    except Exception:
        return True  # signature already ties this payment to the order
    if not isinstance(payment, dict):
        return True
    if payment.get("order_id") and payment.get("order_id") != order.get("id"):
        return False
    if payment.get("status") not in (None, "captured", "authorized"):
        return False
    try:
        return int(payment.get("amount", 0)) >= int(order.get("amount", 0))
    except (TypeError, ValueError):
        return False


def fulfill_order(order_id, payment_id):
    """Grant what a paid order bought, exactly once. Returns a redirect URL or None.

    Reads notes ONLY from Razorpay's stored copy of the order (written by
    _price_order), never from the request.
    """
    if not payment_service.client:
        raise OrderRejected("Payment service unavailable", 503)
    order = payment_service.client.order.fetch(order_id)
    if not isinstance(order, dict):
        raise OrderRejected("Order not found", 404)
    notes = order.get("notes") if isinstance(order.get("notes"), dict) else {}
    payment_type = notes.get("payment_type")
    if not payment_type or payment_type == "standard":
        return None
    if _already_fulfilled(order_id):
        return None
    if not _payment_matches_order(order, payment_id):
        logger.warning("[SECURITY] payment %s does not cover order %s", payment_id, order_id)
        raise OrderRejected("Payment does not match the order")

    buyer = db.session.get(User, _safe_int(notes.get("user_id"))) if notes.get("user_id") else None
    if payment_type in ("plan_upgrade", "subscription_upgrade") and buyer and buyer.account_status == 'deleted':
        logger.error("Order %s was paid for deleted account %s: refund it in Razorpay", order_id, buyer.id)
        return None
    if not _record_fulfilled(order_id, buyer.id if buyer else None):
        return None
    redirect_url = None

    if payment_type == "premium_insight":
        child = db.session.get(StudentProfile, _safe_int(notes.get("item_id")))
        if child:
            child.has_deep_insight = True
        redirect_url = url_for('parent.parent_dashboard')

    elif payment_type == "quest_pass":
        from services import quest_pass
        child = db.session.get(StudentProfile, _safe_int(notes.get("item_id")))
        if child:
            quest_pass.grant(child, order_id=order_id, payment_id=payment_id,
                             amount_inr=_safe_int(notes.get("amount_inr")) or quest_pass.PRICE_INR,
                             paid_by=buyer.id if buyer else None)
        redirect_url = url_for('parent.parent_dashboard') if buyer and buyer.role == 'parent' else url_for('quest.hero')

    elif payment_type == "student_fee":
        ledger = db.session.get(FeeLedger, _safe_int(notes.get("item_id")))
        # Students can pay too, and the parent page is closed to them.
        redirect_url = url_for('student.pay_fee', ledger_id=ledger.id) if ledger else url_for('dashboard')
        if ledger:
            db.session.refresh(ledger)
            newly_paid = ledger.status != "confirmed"
            # Keep the online payment on the fee even if the teacher confirmed
            # it a moment ago, so that it can't be set back to unpaid by hand.
            ledger.payment_method = "razorpay"
            ledger.transaction_ref = payment_id
            paid_in_full = _safe_int(order.get("amount")) >= int(round(float(ledger.amount_due) * 100))
            if newly_paid and not paid_in_full:
                # The fee was raised after this payment was started.
                ledger.status = "claimed_paid"
                logger.warning("Order %s paid less than fee %s now costs", order_id, ledger.id)
            elif newly_paid:
                ledger.status = "confirmed"
                ledger.paid_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
            if safe_commit() and newly_paid and paid_in_full:
                _fire_fee_event_webhook(ledger, payment_id, event="fee_paid")
            return redirect_url

    elif payment_type in ("plan_upgrade", "subscription_upgrade") and buyer:
        target_plan = notes.get("plan_type")
        billing_cycle = notes.get("billing_cycle", "monthly")
        days = 365 if billing_cycle == 'annual' else 30
        full_price = _safe_int(notes.get("original_amount_paise"))
        if full_price > 0 and (buyer.referral_discount_cycles_remaining or 0) <= 0:
            # The discount was used up by another order: the money still buys
            # its worth of time at the full price.
            days = max(1, round(days * _safe_int(order.get("amount")) / full_price))
        _activate_paid_plan(buyer, target_plan, days=days)
        buyer.is_trial = False
        buyer.trial_ends_at = buyer.paid_until
        if safe_commit():
            logger.info("Activated plan %s for user %s via Razorpay order %s", target_plan, buyer.id, order_id)
            try:
                from app.services.referral_service import referral_service
                referral_service.process_referral_on_paid_conversion(buyer, target_plan, order_id=order_id)
            except Exception as ref_exc:
                logger.warning("Referral conversion handling failed: %s", ref_exc)
            _fire_plan_purchase_event_webhook(
                user=buyer, plan_type=target_plan, billing_cycle=billing_cycle,
                payment_id=payment_id, order_id=order_id,
                amount_inr=float(notes.get("amount_inr")) if notes.get("amount_inr") else None,
            )
        return url_for('dashboard')

    elif payment_type == "ai_credits_topup" and buyer:
        # Added in the database, so credits spent at this moment stay spent.
        buyer.ai_credits = db.func.coalesce(User.ai_credits, 0) + _safe_int(notes.get("credits"))
        redirect_url = url_for('dashboard')

    elif payment_type in ("whatsapp_topup", "whatsapp_credits_topup") and buyer:
        buyer.whatsapp_extra_credits = (
            db.func.coalesce(User.whatsapp_extra_credits, 0) + _safe_int(notes.get("whatsapp_credits")))
        redirect_url = url_for('auth.billing')

    safe_commit()
    return redirect_url


def reverse_order(order_id, payment_id) -> None:
    """The whole payment went back to the payer: take back what it bought, once."""
    if not _already_fulfilled(order_id) or _already_fulfilled(f"refund:{order_id}"):
        return
    order = payment_service.client.order.fetch(order_id)
    notes = order.get("notes") if isinstance(order, dict) and isinstance(order.get("notes"), dict) else {}
    buyer = db.session.get(User, _safe_int(notes.get("user_id"))) if notes.get("user_id") else None
    if not _record_fulfilled(f"refund:{order_id}", buyer.id if buyer else None):
        return
    payment_type = notes.get("payment_type")

    if payment_type in ("plan_upgrade", "subscription_upgrade") and buyer:
        from app.services.referral_service import referral_service
        from services.plan_expiry import take_back_period
        if buyer.plan_type == notes.get("plan_type"):
            take_back_period(buyer, days=365 if notes.get("billing_cycle") == 'annual' else 30)
        referral_service.take_back_reward(buyer, order_id)
    elif payment_type == "ai_credits_topup" and buyer:
        buyer.ai_credits = max(0, (buyer.ai_credits or 0) - _safe_int(notes.get("credits")))
    elif payment_type in ("whatsapp_topup", "whatsapp_credits_topup") and buyer:
        buyer.whatsapp_extra_credits = max(
            0, (buyer.whatsapp_extra_credits or 0) - _safe_int(notes.get("whatsapp_credits")))
    elif payment_type == "student_fee":
        ledger = db.session.get(FeeLedger, _safe_int(notes.get("item_id")))
        if ledger and ledger.transaction_ref == payment_id:
            ledger.status, ledger.paid_at = "unpaid", None
            ledger.payment_method = ledger.transaction_ref = None
    elif payment_type == "premium_insight":
        child = db.session.get(StudentProfile, _safe_int(notes.get("item_id")))
        if child:
            child.has_deep_insight = False
    elif payment_type == "quest_pass":
        from app.models.quest import Entitlement
        from services import quest_pass
        ent = Entitlement.query.filter_by(order_id=order_id).first()
        if ent:
            quest_pass.mark_refunded(ent)
    if safe_commit():
        logger.info("Order %s was refunded; its purchase was taken back", order_id)


def handle_create_order():
    """
    Core handler for creating a Razorpay order.
    POST /api/create-order
    The server decides the price and what is being bought (SEC-C4).
    """
    data = request.get_json(silent=True) or (request.form.to_dict() if request.form else {})
    try:
        amount, notes = _price_order(data)
    except OrderRejected as rej:
        return jsonify({"error": str(rej)}), rej.status

    currency = "INR"
    import secrets
    import time
    receipt = f"rcpt_{int(time.time())}_{secrets.token_hex(4)}"

    if not payment_service.is_configured:
        logger.error("Razorpay keys not configured.")
        return jsonify({"error": "Razorpay service not configured"}), 500

    try:
        order = payment_service.create_order(
            amount=amount,
            currency=currency,
            receipt=receipt,
            notes=notes
        )
        if not order:
            return jsonify({"error": "Failed to create Razorpay order"}), 500

        return jsonify({
            "order_id": order["id"],
            "amount": order["amount"],
            "currency": order["currency"],
            "key_id": payment_service.key_id
        }), 200

    except razorpay.errors.BadRequestError as e:
        err_str = str(e).lower()
        if "auth" in err_str or "unauthorized" in err_str:
            logger.warning("Razorpay authentication failed: %s", e)
            return jsonify({"error": "Razorpay authentication failed"}), 401
        logger.warning("Razorpay BadRequestError: %s", e)
        return jsonify({"error": "Payment provider rejected the order"}), 400

    except (razorpay.errors.ServerError, razorpay.errors.GatewayError) as e:
        logger.warning("Razorpay server error: %s", e)
        return jsonify({"error": "Razorpay server error"}), 500

    except Exception as e:
        err_str = str(e).lower()
        if "auth" in err_str or "unauthorized" in err_str:
            logger.warning("Razorpay authentication failed: %s", e)
            return jsonify({"error": "Razorpay authentication failed"}), 401
        logger.error("Razorpay order creation error: %s", e, exc_info=True)
        return jsonify({"error": "Failed to create order"}), 500


def handle_verify_payment():
    """
    Core handler for verifying Razorpay payment signature.
    POST /api/verify-payment
    Expected JSON: { "razorpay_order_id": str, "razorpay_payment_id": str, "razorpay_signature": str }
    Any "notes" in the request are ignored (SEC-C4).
    """
    data = request.get_json(silent=True) or (request.form.to_dict() if request.form else {})
    order_id = data.get("razorpay_order_id") or data.get("order_id")
    payment_id = data.get("razorpay_payment_id") or data.get("payment_id")
    signature = data.get("razorpay_signature") or data.get("signature")

    if not order_id or not payment_id or not signature:
        return jsonify({
            "status": "failure",
            "error": "Missing required fields: razorpay_order_id, razorpay_payment_id, and razorpay_signature are required."
        }), 400

    if not payment_service.key_secret:
        logger.error("Razorpay key secret not configured.")
        return jsonify({"status": "failure", "error": "Razorpay service not configured"}), 500

    is_valid = payment_service.verify_payment_signature(order_id, payment_id, signature)
    if not is_valid:
        logger.warning(
            "[SECURITY] Razorpay payment signature mismatch for order=%s, payment=%s",
            order_id, payment_id
        )
        return jsonify({
            "status": "failure",
            "error": "Signature mismatch"
        }), 400

    redirect_url = None
    try:
        redirect_url = fulfill_order(order_id, payment_id)
    except OrderRejected as rej:
        return jsonify({"status": "failure", "error": str(rej)}), rej.status
    except Exception as e:
        logger.error("Error in post-verification handling: %s", e, exc_info=True)

    resp_data = {
        "status": "success",
        "message": "Payment verified successfully",
        "order_id": order_id,
        "payment_id": payment_id
    }
    if redirect_url:
        resp_data["redirect"] = redirect_url

    return jsonify(resp_data), 200


@bp.route('/checkout', methods=['GET'])
def standard_checkout():
    """
    Standard Razorpay web checkout page.
    Accepts optional ?amount=500, ?title=..., ?description=...
    """
    amount_inr = request.args.get('amount', default=500.0, type=float)
    title = request.args.get('title', default='The Tutor Track Checkout')
    description = request.args.get('description', default='Secure payment via Razorpay')

    return render_template(
        'payment/checkout.html',
        amount_inr=amount_inr,
        amount_paise=int(amount_inr * 100),
        title=title,
        description=description,
        key_id=payment_service.key_id or current_app.config.get('RAZORPAY_KEY_ID', ''),
        user=current_user if current_user.is_authenticated else None,
        payment_type='standard',
        order=None
    )


@bp.route('/checkout/<string:payment_type>/<int:item_id>')
@login_required
def checkout(payment_type, item_id):
    """
    Dynamic checkout for different payment types.
    """
    amount = 0
    receipt = f"rcpt_{payment_type}_{item_id}"
    notes = {"payment_type": payment_type, "item_id": item_id}

    if payment_type == "premium_insight":
        amount = 9900  # ₹99
        child = StudentProfile.query.get_or_404(item_id)
        if str(child.parent_id) != str(current_user.id):
            abort(403)
        notes["student_name"] = child.name

    elif payment_type == "quest_pass":
        from services import quest_pass
        child = StudentProfile.query.get_or_404(item_id)
        if not quest_pass.can_buy_for(current_user, child):
            abort(403)
        if not quest_pass.sales_enabled():
            flash("The Quest Pass opens for purchase soon.", "info")
            return redirect(url_for('parent.parent_dashboard'))
        amount = quest_pass.PRICE_INR * 100
        notes.update({"student_name": child.name, "user_id": str(current_user.id),
                      "amount_inr": str(quest_pass.PRICE_INR), "item_id": str(child.id)})

    elif payment_type == "student_fee":
        ledger = FeeLedger.query.get_or_404(item_id)
        # C-02 FIX: Verify caller owns this student's ledger
        if not _owns_fee_ledger(current_user, ledger):
            abort(403)
        if ledger.status == "confirmed":
            flash("This fee is already paid.", "info")
            return redirect(url_for('student.pay_fee', ledger_id=ledger.id))
        amount = int(ledger.amount_due * 100) # Convert to paisa
        notes["month_year"] = ledger.month_year
        notes["user_id"] = str(current_user.id)
    else:
        flash("Invalid payment type.", "error")
        return redirect(url_for('parent.parent_dashboard'))

    try:
        order = payment_service.create_order(amount, receipt=receipt, notes=notes)
    except Exception as e:
        logger.error("Failed to initialize payment: %s", e)
        order = None
    
    if not order:
        flash("Failed to initialize payment. Please try again later.", "error")
        return redirect(url_for('parent.parent_dashboard'))

    return render_template('payment/checkout.html',
                            order=order,
                            amount_inr=amount / 100,
                            amount_paise=amount,
                            key_id=payment_service.key_id,
                            user=current_user,
                            payment_type=payment_type)


@bp.route('/api/create-order', methods=['POST'])
@limiter.limit("30 per hour")
@csrf.exempt
def payment_api_create_order():
    return handle_create_order()


@bp.route('/verify-payment', methods=['POST'])
@csrf.exempt
def payment_api_verify_payment():
    return handle_verify_payment()

@bp.route('/verify', methods=['POST'])
@login_required
def verify():
    """
    Verify payment signature and update database.
    """
    data = request.json or {}
    order_id = data.get('razorpay_order_id')
    payment_id = data.get('razorpay_payment_id')
    signature = data.get('razorpay_signature')

    # We should also get the metadata from the order (server-side is safer)
    # But for now, let's assume we can trust the metadata if the signature matches
    # Razorpay verification ensures the order_id and payment_id are linked.

    if payment_service.verify_payment_signature(order_id, payment_id, signature):
        try:
            redirect_url = fulfill_order(order_id, payment_id)
        except OrderRejected as rej:
            return jsonify({"status": "error", "message": str(rej)}), rej.status
        except Exception as e:
            logger.error("Error updating DB after payment: %s", e, exc_info=True)
            return jsonify({"status": "error", "message": "Internal error updating records."}), 500
        if redirect_url:
            return jsonify({"status": "success", "redirect": redirect_url})
        return jsonify({"status": "success", "message": "Payment verified."})
    else:
        return jsonify({"status": "failure", "message": "Signature verification failed!"}), 400

@bp.route('/api/create-subscription', methods=['POST'])
@limiter.limit("10 per hour")
@login_required
def create_subscription():
    """
    Creates a Razorpay subscription for the logged-in user.
    Expected JSON: { "plan_type": "pro" | "center" }
    """
    data = request.json or {}
    plan_type = data.get('plan_type')

    # Map internal plan types to Razorpay Plan IDs (should be in config/env)
    plan_mapping = {
        "pro": current_app.config.get('RAZORPAY_PLAN_PRO_LITE') or current_app.config.get('RAZORPAY_PLAN_PRO') or os.environ.get('RAZORPAY_PLAN_PRO_LITE', 'plan_placeholder_pro_lite'),
        "pro_lite": current_app.config.get('RAZORPAY_PLAN_PRO_LITE') or current_app.config.get('RAZORPAY_PLAN_PRO') or os.environ.get('RAZORPAY_PLAN_PRO_LITE', 'plan_placeholder_pro_lite'),
        "pro_whatsapp": current_app.config.get('RAZORPAY_PLAN_PRO_WHATSAPP') or os.environ.get('RAZORPAY_PLAN_PRO_WHATSAPP', 'plan_placeholder_pro_whatsapp'),
        "center": current_app.config.get('RAZORPAY_PLAN_CENTER') or os.environ.get('RAZORPAY_PLAN_CENTER', 'plan_placeholder_center'),
        "institute": current_app.config.get('RAZORPAY_PLAN_INSTITUTE') or os.environ.get('RAZORPAY_PLAN_INSTITUTE', 'plan_placeholder_institute')
    }

    from app.plan_limits import plan_on_sale
    plan_id = plan_mapping.get(plan_type)
    if not plan_id or not plan_on_sale(plan_type):
        return jsonify({"error": "Invalid plan type"}), 400

    notes = {
        "user_id": current_user.id,
        "email": current_user.email,
        "plan_type": plan_type
    }
    if current_user.is_trial_eligible:
        return jsonify({"error": "You can use this plan free for now, so there is nothing to pay"}), 400

    subscription = payment_service.create_subscription(plan_id, notes=notes)
    if not subscription:
        return jsonify({"error": "Failed to create subscription"}), 500

    return jsonify({
        "subscription_id": subscription['id'],
        "key_id": payment_service.key_id,
        "email": current_user.email,
        "contact": getattr(current_user, 'phone', '') # Add phone if available
    })

@bp.route('/verify_subscription', methods=['POST'])
@login_required
def verify_subscription():
    """
    C-03 FIX: POST with cryptographic Razorpay subscription signature verification.
    Expected JSON: {razorpay_payment_id, razorpay_subscription_id, razorpay_signature}
    """
    data = request.json or {}
    payment_id = data.get('razorpay_payment_id')
    subscription_id = data.get('razorpay_subscription_id')
    signature = data.get('razorpay_signature')

    if not all([payment_id, subscription_id, signature]):
        return jsonify({"status": "error", "message": "Missing verification parameters."}), 400

    if not payment_service.verify_subscription_signature(payment_id, subscription_id, signature):
        logger.warning(f"[SECURITY] Subscription signature verification failed for {subscription_id}")
        return jsonify({"status": "failure", "message": "Signature verification failed!"}), 400

    try:
        subscription = payment_service.client.subscription.fetch(subscription_id)
        if subscription['status'] in ('authenticated', 'active'):
            sub_notes = subscription.get('notes') or {}
            # The signature proves the payment, not who is asking.
            if str(sub_notes.get('user_id')) != str(current_user.id):
                logger.warning("[SECURITY] User %s sent the subscription of another account", current_user.id)
                return jsonify({"status": "error", "message": "This subscription belongs to another account."}), 403
            plan_type = sub_notes.get('plan_type', 'pro')
            activated = _activate_subscription(current_user, subscription)
            if activated and not safe_commit():
                return jsonify({"status": "error", "message": "Failed to activate subscription."}), 500

            # The referral reward waits for the first charge (see the webhook).
            if activated:
                _fire_plan_purchase_event_webhook(
                    user=current_user,
                    plan_type=plan_type,
                    billing_cycle=sub_notes.get('billing_cycle', 'monthly'),
                    payment_id=payment_id,
                    order_id=subscription_id,
                    amount_inr=float(sub_notes.get("amount_inr")) if sub_notes.get("amount_inr") else None,
                )

            return jsonify({
                "status": "success",
                "redirect": url_for('dashboard'),
                "message": f"Welcome to The Tutor Track {plan_type.title()}!"
            })
        else:
            return jsonify({
                "status": "error",
                "message": f"Subscription status: {subscription['status']}. Contact support."
            }), 400

    except Exception as e:
        logger.error("Subscription verification failed: %s", e, exc_info=True)
        return jsonify({"status": "error", "message": "Verification failed. Contact support."}), 500


@bp.route('/webhook', methods=['POST'])
@bp.route('/razorpay-webhook', methods=['POST'])
@csrf.exempt
def razorpay_webhook():
    """
    Server-side Razorpay webhook — called directly by Razorpay after payment capture.
    More reliable than frontend-only verification: works even if user's browser crashes.

    Configure in Razorpay Dashboard → Webhooks:
      URL: https://thetutortrack.com/payment/razorpay-webhook
      Events: payment.captured, order.paid, subscription.activated,
              subscription.charged, subscription.cancelled,
              subscription.halted, subscription.completed,
              refund.processed, payment.dispute.lost
      Secret: set RAZORPAY_WEBHOOK_SECRET in .env to the same value
    """
    payload_body = request.get_data()
    signature = request.headers.get("X-Razorpay-Signature", "")

    if not payment_service.verify_webhook_signature(payload_body, signature):
        logger.warning("[SECURITY] Razorpay webhook signature verification failed")
        return jsonify({"status": "ignored", "reason": "invalid signature"}), 400

    try:
        event = request.get_json(force=True) or {}
        event_type = event.get("event")

        # Handle subscription lifecycle events (authenticated, activated, charged)
        if event_type in ("subscription.authenticated", "subscription.activated", "subscription.charged"):
            sub_entity = event.get("payload", {}).get("subscription", {}).get("entity", {})
            sub_id = sub_entity.get("id")
            notes = sub_entity.get("notes", {})
            user_id = notes.get("user_id")
            plan_type = notes.get("plan_type", "pro")
            if user_id:
                user = db.session.get(User, int(user_id))
                if user and event_type == "subscription.charged" and user.account_status != 'deleted':
                    # Only real money earns the referral reward, not a trial.
                    try:
                        from app.services.referral_service import referral_service
                        referral_service.process_referral_on_paid_conversion(user, plan_type, order_id=sub_id)
                    except Exception as ref_exc:
                        logger.warning("Webhook referral conversion failed: %s", ref_exc)
                if user and _activate_subscription(user, sub_entity):
                    if safe_commit():
                        logger.info(
                            "Razorpay webhook: activated subscription %s for user %s (plan=%s)",
                            sub_id, user_id, plan_type
                        )
                        _fire_plan_purchase_event_webhook(
                            user=user,
                            plan_type=plan_type,
                            billing_cycle=notes.get('billing_cycle', 'monthly'),
                            payment_id=event.get("payload", {}).get("payment", {}).get("entity", {}).get("id"),
                            order_id=sub_id,
                            amount_inr=float(notes.get("amount_inr")) if notes.get("amount_inr") else None,
                        )
                    else:
                        logger.error("Razorpay webhook: DB commit failed for user subscription %s", user_id)
            return jsonify({"status": "ok"}), 200

        # Subscription stopped (audit point 10): the plan runs to the end of
        # the period already paid for; the nightly plan-expiry job then moves
        # the account to Starter.
        if event_type in ("subscription.cancelled", "subscription.halted", "subscription.completed"):
            sub_entity = event.get("payload", {}).get("subscription", {}).get("entity", {})
            user_id = (sub_entity.get("notes") or {}).get("user_id")
            if user_id:
                user = db.session.get(User, int(user_id))
                if user:
                    from services.plan_expiry import record_lapse
                    record_lapse(user, current_end=sub_entity.get("current_end"))
                    if safe_commit():
                        logger.info("Razorpay webhook: %s for user %s; paid until %s",
                                    event_type, user_id, user.paid_until)
            return jsonify({"status": "ok"}), 200

        # Money given back, by us or by the payer's bank.
        if event_type in ("refund.processed", "payment.dispute.lost"):
            entity = event.get("payload", {}).get("payment", {}).get("entity", {})
            in_full = event_type == "payment.dispute.lost" or entity.get("refund_status") == "full"
            if in_full and entity.get("order_id"):
                reverse_order(entity["order_id"], entity.get("id"))
            return jsonify({"status": "ok"}), 200

        if event_type not in ("payment.captured", "order.paid"):
            # Accept but ignore events we don't handle
            return jsonify({"status": "ok", "reason": f"event {event_type!r} not handled"}), 200

        # payment.captured payload: event.payload.payment.entity
        # order.paid payload:       event.payload.order.entity + payment.entity
        if event_type == "payment.captured":
            payment_entity = event.get("payload", {}).get("payment", {}).get("entity", {})
            order_id = payment_entity.get("order_id")
            payment_id = payment_entity.get("id")
        else:  # order.paid
            order_entity = event.get("payload", {}).get("order", {}).get("entity", {})
            payment_entity = event.get("payload", {}).get("payment", {}).get("entity", {})
            order_id = order_entity.get("id")
            payment_id = payment_entity.get("id")

        if not order_id or not payment_id:
            logger.warning("Razorpay webhook missing order_id or payment_id")
            return jsonify({"status": "ok"}), 200

        # SEC-C4: the shared, once-only fulfilment reads Razorpay's own copy of
        # the order's notes, so the webhook and the browser can't double-grant.
        try:
            fulfill_order(order_id, payment_id)
        except OrderRejected as rej:
            logger.warning("Razorpay webhook: order %s not fulfilled: %s", order_id, rej)

        return jsonify({"status": "ok"}), 200

    except Exception as exc:
        logger.error("Razorpay webhook processing error: %s", exc, exc_info=True)
        # Always return 200 to Razorpay — retries on 4xx/5xx
        return jsonify({"status": "ok", "note": "processing error logged"}), 200
