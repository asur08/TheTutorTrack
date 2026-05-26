"""
WhatsApp Onboarding API blueprint.
Handles initial invites and Twilio webhooks for conversational parent onboarding.
"""
from flask import Blueprint, request, jsonify, current_app
from flask_login import login_required, current_user
import os

from app import db, StudentProfile, User, CourseClass, Batch
from app.models.student import WhatsAppOnboardingState
from app.helpers import _generate_family_code, safe_commit

# We try to import Twilio, if not installed yet, we'll log it
try:
    from twilio.rest import Client
    from twilio.twiml.messaging_response import MessagingResponse
    from twilio.request_validator import RequestValidator
    TWILIO_AVAILABLE = True
except ImportError:
    TWILIO_AVAILABLE = False

bp = Blueprint('whatsapp_api', __name__)

def _send_whatsapp_message(to_number, body):
    """Helper to send a WhatsApp message using Twilio."""
    if not TWILIO_AVAILABLE:
        current_app.logger.info(f"[MOCK WHATSAPP] To: {to_number} | Body: {body}")
        return True

    account_sid = os.environ.get('TWILIO_ACCOUNT_SID')
    auth_token = os.environ.get('TWILIO_AUTH_TOKEN')
    from_number = os.environ.get('TWILIO_WHATSAPP_NUMBER') # e.g. 'whatsapp:+14155238886'
    
    if not account_sid or not auth_token or not from_number:
        current_app.logger.warning("Twilio credentials not found. Mocking WhatsApp message.")
        current_app.logger.info(f"[MOCK WHATSAPP] To: {to_number} | Body: {body}")
        return True

    try:
        client = Client(account_sid, auth_token)
        # Ensure the to_number starts with 'whatsapp:'
        formatted_to = to_number if to_number.startswith('whatsapp:') else f'whatsapp:{to_number}'
        message = client.messages.create(
            from_=from_number,
            body=body,
            to=formatted_to
        )
        current_app.logger.info(f"Twilio message sent: {message.sid}")
        return True
    except Exception as e:
        current_app.logger.error(f"Failed to send Twilio message: {e}")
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

    # Ensure phone number has country code (rudimentary check)
    if not phone_number.startswith('+'):
        return jsonify({'success': False, 'message': 'Please include the country code (e.g. +1...)'}), 400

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
    # Regex to find potential phone numbers in a block of messy text
    # Matches optional +, followed by digits, spaces, dashes, parentheses
    phone_pattern = r'\+?\d[\d\-\s\(\)]{7,}\d'
    matches = re.findall(phone_pattern, raw_text)

    phone_numbers = []
    for match in matches:
        # Clean the matched number: keep only digits and leading plus
        cleaned = re.sub(r'[^\d+]', '', match.strip())
        # Ensure it has a reasonable length for a phone number (e.g., 7 to 15 digits)
        if 7 <= len(cleaned.replace('+', '')) <= 15:
            # If no country code, we might want to default to something, but for now we'll take it as is
            if not cleaned.startswith('+'):
                # In a real app, you might prepend a default country code here based on teacher's region
                pass
            phone_numbers.append(cleaned)
    
    # Remove duplicates
    phone_numbers = list(set(phone_numbers))

    if not phone_numbers:
        return jsonify({'success': False, 'message': 'No valid phone numbers found in the pasted text'}), 400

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

@bp.route('/api/whatsapp/webhook', methods=['POST'])
def whatsapp_webhook():
    """Twilio hits this endpoint when a parent replies."""
    if not TWILIO_AVAILABLE:
        return "Twilio not installed", 500

    # C-04 FIX: Validate Twilio request signature to prevent forgery
    auth_token = os.environ.get('TWILIO_AUTH_TOKEN', '')
    validator = RequestValidator(auth_token)
    twilio_signature = request.headers.get('X-Twilio-Signature', '')
    if not validator.validate(request.url, request.form, twilio_signature):
        current_app.logger.warning("[SECURITY] Invalid Twilio signature on webhook")
        return "Forbidden", 403

    incoming_msg = request.values.get('Body', '').strip()
    from_number = request.values.get('From', '') # e.g. whatsapp:+1234567890

    # Strip 'whatsapp:' prefix to match our db
    db_phone_number = from_number.replace('whatsapp:', '')

    state = WhatsAppOnboardingState.query.filter_by(phone_number=db_phone_number).first()
    
    resp = MessagingResponse()

    if not state:
        # If we don't have an active onboarding state, they shouldn't be messaging us, 
        # or it's an unrecognized number.
        resp.message("Sorry, I don't have an active invitation for this number. Please ask your teacher to send a new invite.")
        return str(resp)

    if state.step == 'AWAITING_STUDENT_NAME':
        if len(incoming_msg) < 2:
            resp.message("That name looks a bit short. Could you try typing your child's full name again?")
            return str(resp)
            
        state.student_name = incoming_msg
        state.step = 'AWAITING_PARENT_EMAIL'
        safe_commit()

        resp.message(
            f"Nice to meet you, {incoming_msg}'s parent! \n\n"
            f"To create your dashboard and send you monthly progress reports, please reply with your best email address."
        )
        return str(resp)

    elif state.step == 'AWAITING_PARENT_EMAIL':
        email = incoming_msg.lower()
        if '@' not in email or '.' not in email:
            resp.message("Hmm, that doesn't look like an email address. Could you try typing it one more time?")
            return str(resp)

        # 1. Create or find the parent account
        parent = User.query.filter_by(username=email).first()
        if not parent:
            import secrets
            # Create a placeholder parent account
            parent = User(
                username=email,
                role='parent',
                password_hash=secrets.token_hex(16) # They'll need to use 'forgot password' or we send a reset link
            )
            db.session.add(parent)
            db.session.flush() # get parent.id
        
        # 2. Create the student profile
        family_code = _generate_family_code()
        student = StudentProfile(
            name=state.student_name,
            batch_id=state.batch_id,
            parent_id=parent.id,
            account_status='active',
            family_access_code=family_code
        )
        db.session.add(student)
        
        # 3. Mark state as completed
        state.step = 'COMPLETED'
        safe_commit()

        resp.message(
            f"Perfect! You are all set. 🎉\n\n"
            f"Your parent account has been linked to {email}.\n\n"
            f"Here is {state.student_name}'s Family Access Code: *{family_code}*.\n"
            f"They can use this code to log in at tutortrack.ai/login.\n\n"
            f"If you ever have questions, you can just reply to this chat!"
        )
        return str(resp)
        
    elif state.step == 'COMPLETED':
        resp.message("You've already completed the setup! Log in at tutortrack.ai/login to see your dashboard.")
        return str(resp)

    return str(resp)
