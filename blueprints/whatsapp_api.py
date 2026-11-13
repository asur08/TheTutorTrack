"""
WhatsApp Onboarding API blueprint.
Handles initial invites and Gupshup webhooks for conversational parent onboarding.
"""
from flask import Blueprint, request, jsonify, current_app
from flask_login import login_required, current_user
import hashlib
import hmac
import os
import urllib.parse
import urllib.request

from app import db, User, CourseClass, Batch
from app.models.student import WhatsAppOnboardingState
from app.helpers import safe_commit
from services.enrollment_service import create_whatsapp_student_profile

bp = Blueprint('whatsapp_api', __name__)

GUPSHUP_SEND_URL = "https://api.gupshup.io/wa/api/v1/msg"


def _send_whatsapp_message(to_number: str, body: str) -> bool:
    """Send a WhatsApp message via Gupshup API."""
    api_key = os.environ.get('GUPSHUP_API_KEY')
    app_name = os.environ.get('GUPSHUP_APP_NAME')

    if not api_key or not app_name or api_key == 'sk_rotated_gupshup_api_key':
        current_app.logger.warning("Gupshup credentials not found or placeholder key used. Mocking WhatsApp message.")
        current_app.logger.info(f"[MOCK WHATSAPP] To: {to_number} | Body: {body}")
        return True

    # Strip whatsapp: prefix and + if present — Gupshup expects bare number with country code
    clean_number = to_number.replace('whatsapp:', '').lstrip('+')

    import json
    message_json = json.dumps({
        'type': 'text',
        'text': body
    })

    payload = urllib.parse.urlencode({
        'channel': 'whatsapp',
        'source': os.environ.get('GUPSHUP_SOURCE_NUMBER', ''),
        'destination': clean_number,
        'message': message_json,
        'src.name': app_name,
    }).encode('utf-8')

    headers = {
        'Content-Type': 'application/x-www-form-urlencoded',
        'apikey': api_key,
    }

    req = urllib.request.Request(GUPSHUP_SEND_URL, data=payload, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp_body = resp.read().decode('utf-8')
            current_app.logger.info(f"Gupshup message sent to {clean_number}: {resp_body}")
            return True
    except Exception as e:
        current_app.logger.error(f"Failed to send Gupshup message: {e}")
        return False


def send_whatsapp_document_message(
    to_number: str,
    document_url: str,
    filename: str,
    caption: str = ""
) -> bool:
    """Send a WhatsApp media document message (e.g. PDF report card) via Gupshup API."""
    api_key = os.environ.get('GUPSHUP_API_KEY')
    app_name = os.environ.get('GUPSHUP_APP_NAME')

    if not api_key or not app_name or api_key == 'sk_rotated_gupshup_api_key':
        current_app.logger.warning("Gupshup credentials not found or placeholder key used. Mocking WhatsApp document.")
        current_app.logger.info(
            f"[MOCK WHATSAPP DOCUMENT] To: {to_number} | URL: {document_url} | File: {filename} | Caption: {caption}"
        )
        return True

    clean_number = to_number.replace('whatsapp:', '').lstrip('+').strip()
    clean_number = "".join(filter(str.isdigit, clean_number))
    if len(clean_number) == 10 and clean_number[0] in "6789":
        clean_number = "91" + clean_number

    import json
    message_dict = {
        'type': 'file',
        'url': document_url,
        'filename': filename,
    }
    if caption:
        message_dict['caption'] = caption

    payload = urllib.parse.urlencode({
        'channel': 'whatsapp',
        'source': os.environ.get('GUPSHUP_SOURCE_NUMBER', ''),
        'destination': clean_number,
        'message': json.dumps(message_dict),
        'src.name': app_name,
    }).encode('utf-8')

    headers = {
        'Content-Type': 'application/x-www-form-urlencoded',
        'apikey': api_key,
    }

    req = urllib.request.Request(GUPSHUP_SEND_URL, data=payload, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp_body = resp.read().decode('utf-8')
            current_app.logger.info(f"Gupshup document sent to {clean_number}: {resp_body}")
            return True
    except Exception as e:
        current_app.logger.error(f"Failed to send Gupshup document to {clean_number}: {e}")
        return False

@bp.route('/api/whatsapp/invite', methods=['POST'])
@login_required
def invite_parent():
    """Triggered by the teacher to send the initial WhatsApp invite."""
    if current_user.role != 'teacher':
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403

    from app.plan_limits import can_add_student
    allowed, reason = can_add_student(current_user)
    if not allowed:
        return jsonify({'success': False, 'message': reason}), 403

    data = request.get_json() or {}
    phone_number = data.get('phone_number', '').strip()
    batch_id = data.get('batch_id')

    if not phone_number:
        return jsonify({'success': False, 'message': 'Phone number is required'}), 400

    if not batch_id:
        # Create a default class and batch for the teacher if none provided
        import secrets
        course = CourseClass.query.filter(db.cast(CourseClass.user_id, db.String) == str(current_user.id)).first()
        if not course:
            course = CourseClass(
                user_id=current_user.id,
                subject="General Class",
                grade_level=10,
                class_code=secrets.token_hex(4).upper()
            )
            db.session.add(course)
            if not safe_commit():
                return jsonify({'success': False, 'message': 'Failed to create default class.'}), 500

        batch = Batch.query.filter_by(course_class_id=course.id).first()
        if not batch:
            batch = Batch(name="Main Batch", course_class_id=course.id)
            db.session.add(batch)
            if not safe_commit():
                return jsonify({'success': False, 'message': 'Failed to create default batch.'}), 500
        batch_id = batch.id

    # Ensure phone number is in E.164 format
    import re
    # If 10-digit number without country code, assume +91 (same as frontend)
    if re.match(r'^[6-9]\d{9}$', phone_number):
        phone_number = '+91' + phone_number
    elif not re.match(r'^\+[1-9]\d{1,14}$', phone_number):
        return jsonify({'success': False, 'message': 'Invalid phone number format. Please include country code and use E.164 format (e.g. +1234567890)'}), 400

    # Check if a state already exists and reset it, or create a new one
    state = WhatsAppOnboardingState.query.filter_by(phone_number=phone_number).first()
    if state:
        state.teacher_id = current_user.id
        state.batch_id = batch_id
        state.step = 'AWAITING_STUDENT_NAME'
        state.student_name = None
    else:
        state = WhatsAppOnboardingState(
            phone_number=phone_number,
            teacher_id=current_user.id,
            batch_id=batch_id,
            step='AWAITING_STUDENT_NAME'
        )
        db.session.add(state)

    if not safe_commit():
        return jsonify({'success': False, 'message': 'Failed to save onboarding state.'}), 500

    teacher_name = current_user.display_name or "Your teacher"
    msg = (
        f"Hi there! 👋\n\n"
        f"{teacher_name} is using TutorTrack AI this year and wants to invite your child to their class.\n\n"
        f"To get started, please reply with your child's full name."
    )
    
    _send_whatsapp_message(phone_number, msg)
    
    return jsonify({'success': True, 'message': 'Invite sent via WhatsApp!'})


@bp.route('/api/whatsapp/bulk_invite', methods=['POST'])
@login_required
def bulk_invite_parents():
    """Triggered by the teacher to send invites to multiple phone numbers at once."""
    if current_user.role != 'teacher':
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403

    from app.plan_limits import can_add_student
    allowed, reason = can_add_student(current_user)
    if not allowed:
        return jsonify({'success': False, 'message': reason}), 403

    data = request.get_json() or {}
    raw_text = data.get('raw_text', '')
    batch_id = data.get('batch_id')

    if not raw_text:
        return jsonify({'success': False, 'message': 'Please provide the raw pasted text containing phone numbers'}), 400

    import re
    # Split text by newlines, commas, or semicolons to identify individual inputs
    raw_entries = re.split(r'[\n,;]+', raw_text)
    
    phone_numbers = []
    invalid_entries = []
    
    for entry in raw_entries:
        entry = entry.strip()
        if not entry:
            continue
            
        # Try to extract a potential phone sequence
        match = re.search(r'\+?\d[\d\-\s\(\)]{7,}\d', entry)
        if match:
            potential_num = match.group(0)
            cleaned = re.sub(r'[\s\-()]+', '', potential_num)
            # If 10-digit number without country code, assume +91 (same as frontend)
            if re.match(r'^[6-9]\d{9}$', cleaned):
                cleaned = '+91' + cleaned
            if re.match(r'^\+[1-9]\d{1,14}$', cleaned):
                phone_numbers.append(cleaned)
            else:
                invalid_entries.append(entry)
        else:
            invalid_entries.append(entry)
            
    if invalid_entries:
        return jsonify({
            'success': False,
            'message': f"Invalid or malformed phone number entries found: {', '.join(invalid_entries)}. All entries must be in valid E.164 format (e.g. +1234567890)."
        }), 400

    # Remove duplicates preserving order
    unique_phone_numbers = []
    for num in phone_numbers:
        if num not in unique_phone_numbers:
            unique_phone_numbers.append(num)
    phone_numbers = unique_phone_numbers

    if not batch_id:
        # Create a default class and batch for the teacher if none provided
        import secrets
        course = CourseClass.query.filter(db.cast(CourseClass.user_id, db.String) == str(current_user.id)).first()
        if not course:
            course = CourseClass(
                user_id=current_user.id,
                subject="General Class",
                grade_level=10,
                class_code=secrets.token_hex(4).upper()
            )
            db.session.add(course)
            if not safe_commit():
                return jsonify({'success': False, 'message': 'Failed to create default class.'}), 500

        batch = Batch.query.filter_by(course_class_id=course.id).first()
        if not batch:
            batch = Batch(name="Main Batch", course_class_id=course.id)
            db.session.add(batch)
            if not safe_commit():
                return jsonify({'success': False, 'message': 'Failed to create default batch.'}), 500
        batch_id = batch.id

    sent_count = 0
    teacher_name = current_user.display_name or "Your teacher"
    msg = (
        f"Hi there! 👋\n\n"
        f"{teacher_name} is using TutorTrack AI this year and wants to invite your child to their class.\n\n"
        f"To get started, please reply with your child's full name."
    )

    for phone_number in phone_numbers:
        if not phone_number.startswith('+'):
            continue  # Skip for now if we strictly require country code, or we could prepend one

        # Check if a state already exists and reset it, or create a new one
        state = WhatsAppOnboardingState.query.filter_by(phone_number=phone_number).first()
        if state:
            state.teacher_id = current_user.id
            state.batch_id = batch_id
            state.step = 'AWAITING_STUDENT_NAME'
            state.student_name = None
        else:
            state = WhatsAppOnboardingState(
                phone_number=phone_number,
                teacher_id=current_user.id,
                batch_id=batch_id,
                step='AWAITING_STUDENT_NAME'
            )
            db.session.add(state)

        if not safe_commit():
            continue  # skip this number, try next

        success = _send_whatsapp_message(phone_number, msg)
        if success:
            sent_count += 1

    return jsonify({'success': True, 'message': f'Extracted and sent invites to {sent_count} unique valid phone numbers!'})

def _verify_gupshup_signature(payload_bytes: bytes) -> bool:
    """Verify Gupshup webhook signature using HMAC-SHA256."""
    webhook_secret = os.environ.get('GUPSHUP_WEBHOOK_SECRET', '')
    if not webhook_secret:
        raise ValueError("GUPSHUP_WEBHOOK_SECRET is not configured in the environment.")

    received_sig = request.headers.get('x-hub-signature-256', '')
    if not received_sig:
        return False

    expected_sig = 'sha256=' + hmac.new(
        webhook_secret.encode('utf-8'),
        payload_bytes,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(received_sig, expected_sig)


def _reply_whatsapp(to_number: str, text: str) -> None:
    """Send a reply back to a parent via Gupshup (convenience wrapper)."""
    formatted = to_number if to_number.startswith('+') else f'+{to_number}'
    _send_whatsapp_message(formatted, text)


@bp.route('/api/whatsapp/webhook', methods=['GET', 'POST'])
def whatsapp_webhook():
    """Gupshup hits this endpoint when a parent replies.
    GET — Gupshup URL verification ping (returns 200 OK).
    POST — Inbound message processing.
    """
    if request.method == 'GET':
        return "OK", 200

    raw_body = request.get_data()

    if not _verify_gupshup_signature(raw_body):
        current_app.logger.warning("[SECURITY] Invalid Gupshup webhook signature")
        return "Forbidden", 403

    data = request.get_json(silent=True) or {}

    # Gupshup sends payload wrapped in a 'payload' key for message events
    payload = data.get('payload', {})
    msg_payload = payload.get('payload', {})

    event_type = data.get('type', '')

    # Only process inbound message events
    if event_type != 'message':
        return jsonify({'status': 'ignored'}), 200

    incoming_msg = msg_payload.get('text', '').strip()
    # Gupshup sends sender number in payload.source (bare digits with country code)
    from_number = payload.get('source', '')

    # Normalize: our DB stores with + prefix
    db_phone_number = from_number if from_number.startswith('+') else f'+{from_number}'

    state = WhatsAppOnboardingState.query.filter_by(phone_number=db_phone_number).first()

    if not state:
        _reply_whatsapp(
            from_number,
            "Sorry, I don't have an active invitation for this number. Please ask your teacher to send a new invite."
        )
        return jsonify({'status': 'ok'}), 200

    if state.step == 'AWAITING_STUDENT_NAME':
        if len(incoming_msg) < 2:
            _reply_whatsapp(from_number, "That name looks a bit short. Could you try typing your child's full name again?")
            return jsonify({'status': 'ok'}), 200

        state.student_name = incoming_msg
        state.step = 'AWAITING_PARENT_EMAIL'
        safe_commit()

        _reply_whatsapp(
            from_number,
            f"Nice to meet you, {incoming_msg}'s parent! \n\n"
            f"To create your dashboard and send you monthly progress reports, please reply with your best email address."
        )
        return jsonify({'status': 'ok'}), 200

    elif state.step == 'AWAITING_PARENT_EMAIL':
        email = incoming_msg.lower()
        if '@' not in email or '.' not in email:
            _reply_whatsapp(from_number, "Hmm, that doesn't look like an email address. Could you try typing it one more time?")
            return jsonify({'status': 'ok'}), 200

        # 1. Create or find the parent account
        parent = User.query.filter_by(username=email).first()
        if not parent:
            import secrets
            parent = User(
                username=email,
                role='parent',
                password_hash=secrets.token_hex(16)
            )
            db.session.add(parent)
            db.session.flush()

        # 2. Create the student profile
        student, family_code = create_whatsapp_student_profile(
            batch_id=state.batch_id,
            student_name=state.student_name,
            parent_id=parent.id,
        )

        # 3. Mark state as completed
        state.step = 'COMPLETED'
        safe_commit()

        _reply_whatsapp(
            from_number,
            f"Perfect! You are all set. 🎉\n\n"
            f"Your parent account has been linked to {email}.\n\n"
            f"Here is {state.student_name}'s Family Access Code: *{family_code}*.\n"
            f"They can use this code to log in at https://thetutortrack.com/login.\n\n"
            f"If you ever have questions, you can just reply to this chat!"
        )
        return jsonify({'status': 'ok'}), 200

    elif state.step == 'COMPLETED':
        _reply_whatsapp(from_number, "You've already completed the setup! Log in at https://thetutortrack.com/login to see your dashboard.")
        return jsonify({'status': 'ok'}), 200

    return jsonify({'status': 'ok'}), 200
