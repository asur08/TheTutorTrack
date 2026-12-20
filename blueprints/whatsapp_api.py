"""
WhatsApp Onboarding API blueprint.
Handles initial invites and Gupshup webhooks for conversational parent onboarding.
"""
from flask import Blueprint, request, jsonify, current_app
from flask_login import login_required, current_user
import datetime
import hashlib
import hmac
import os
import urllib.parse
import urllib.request

from app import db, User, CourseClass, Batch, Student, StudentProfile, ClassSession, Attendance, Exam, Score, FeeLedger
from app.models.student import WhatsAppOnboardingState
from app.models.misc import ParentInteraction
from app.models.course import ClassSchedule
from app.helpers import safe_commit
from app.services import DataScopingService
from app.services.whatsapp_service import (
    whatsapp_service,
    parent_state_manager,
    ParentConversationStateManager,
)
from services.enrollment_service import create_whatsapp_student_profile

bp = Blueprint('whatsapp_api', __name__)

GUPSHUP_SEND_URL = "https://api.gupshup.io/wa/api/v1/msg"


def _send_whatsapp_message(to_number: str, body: str) -> bool:
    """Send a WhatsApp message via Gupshup API."""
    return whatsapp_service.send_text(to_number=to_number, message=body)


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


@bp.route('/api/whatsapp/send_access_link', methods=['POST'])
@login_required
def send_student_access_link():
    """Triggered by teacher from class roster to send WhatsApp access link to parent."""
    if current_user.role not in ('teacher', 'admin'):
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403

    data = request.get_json(silent=True) or {}
    student_id = data.get('student_id')
    raw_phone = (data.get('phone_number') or '').strip()

    if not student_id:
        return jsonify({'success': False, 'message': 'Student ID is required'}), 400

    # Look up StudentProfile first, then legacy Student
    sp = db.session.get(StudentProfile, student_id)
    legacy_student = None
    if not sp:
        legacy_student = db.session.get(Student, student_id)
        if not legacy_student:
            return jsonify({'success': False, 'message': 'Student not found'}), 404

    # Check authorization and extract details
    if sp:
        if not DataScopingService.has_resource_access(current_user, StudentProfile, sp.id):
            return jsonify({'success': False, 'message': 'Unauthorized to access this student'}), 403
        student_name = sp.name
        phone_number = raw_phone or sp.parent_phone or ''
        # Ensure access token and family access code exist
        need_commit = False
        if not sp.access_token:
            import secrets
            sp.access_token = secrets.token_urlsafe(24)
            need_commit = True
        if not sp.family_access_code:
            from app.helpers import _generate_family_code
            sp.family_access_code = _generate_family_code()
            need_commit = True
        if need_commit:
            safe_commit()
        access_token = sp.access_token
        family_code = sp.family_access_code
        course = sp.batch.course_class if sp.batch else None
    else:
        course = db.session.get(CourseClass, legacy_student.course_id)
        if not course or not DataScopingService.has_resource_access(current_user, CourseClass, course.id):
            return jsonify({'success': False, 'message': 'Unauthorized to access this student'}), 403
        student_name = legacy_student.name
        phone_number = raw_phone or legacy_student.parent_phone or ''

        # Ensure a linked StudentProfile exists with family_access_code and access_token
        sp = StudentProfile.query.filter_by(name=legacy_student.name).join(Batch).filter(Batch.course_class_id == course.id).first()
        if not sp:
            batch = course.batches[0] if course.batches else None
            if not batch:
                batch = Batch(
                    name="Main Batch",
                    course_class_id=course.id,
                    institute_id=current_user.primary_institute_id
                )
                db.session.add(batch)
                db.session.flush()
            import secrets
            from app.helpers import _generate_family_code
            sp = StudentProfile(
                name=legacy_student.name,
                batch_id=batch.id,
                parent_phone=phone_number or None,
                access_token=secrets.token_urlsafe(24),
                family_access_code=_generate_family_code(),
                account_status="pending",
                institute_id=current_user.primary_institute_id,
            )
            db.session.add(sp)
            safe_commit()

        access_token = sp.access_token
        family_code = sp.family_access_code

    if not phone_number:
        return jsonify({'success': False, 'message': 'Parent phone number is missing'}), 400

    clean_dest = whatsapp_service.clean_phone(phone_number)
    formatted_dest = f"+{clean_dest}" if not phone_number.startswith('+') else phone_number

    # Update parent_phone on profile if it was missing or updated
    if sp and (not sp.parent_phone or sp.parent_phone != formatted_dest):
        sp.parent_phone = formatted_dest
        safe_commit()

    teacher_name = getattr(current_user, 'display_name', None) or current_user.username or "Your Teacher"
    course_name = f"Class {course.grade_level} {course.subject}" if course else f"{teacher_name}’s Classes"
    base_url = os.environ.get('BASE_APP_URL', 'https://thetutortrack.com').rstrip('/')
    portal_url = f"{base_url}/portal/p/{access_token}" if access_token else f"{base_url}/login"

    # 1. Dispatch Gupshup/Meta WhatsApp template
    invite_sent = whatsapp_service.send_parent_class_invite(
        to_number=clean_dest,
        parent_name="Parent",
        teacher_name=teacher_name,
        student_name=student_name,
        invite_code_or_link=portal_url,
    )
    if invite_sent:
        from services.whatsapp_quota_service import record_whatsapp_dispatch
        record_whatsapp_dispatch(current_user)

    # 2. Build pre-filled wa.me text with Family Access Code
    family_code_line = f"🔑 *Family Access Code:* *{family_code}*\n\n" if family_code else ""
    login_line = f"You can also log in anytime at {base_url}/login with your Family Access Code *{family_code}*.\n\n" if family_code else ""

    wa_msg = (
        f"📊 *Quick Update from {course_name}*\n\n"
        f"Dear Parent,\n\n"
        f"We have partnered with *TutorTrack AI* to give you instant, live insights into *{student_name}*'s academic journey.\n\n"
        f"{family_code_line}"
        f"Tap the unique, secure link below to see your child's attendance and newly updated visual learning roadmap:\n\n"
        f"🔗 {portal_url}\n\n"
        f"{login_line}"
        f"*(Note: Secure link generated exclusively for your family. No password required.)*"
    )
    wa_url = f"https://wa.me/{clean_dest}?text={urllib.parse.quote(wa_msg)}"

    return jsonify({
        'success': True,
        'message': f'WhatsApp access link sent to {formatted_dest}!',
        'phone': clean_dest,
        'wa_url': wa_url,
        'access_token': access_token,
        'family_access_code': family_code,
        'portal_url': portal_url,
        'api_dispatched': invite_sent
    })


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

    from services.whatsapp_quota_service import get_user_whatsapp_status, record_whatsapp_dispatch
    wa_status = get_user_whatsapp_status(current_user)
    if not wa_status["can_send"]:
        return jsonify({
            'success': False,
            'quota_exceeded': True,
            'message': 'WhatsApp monthly quota reached. Upgrade your plan or purchase a top-up pack in Billing.'
        }), 403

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
    base_url = os.environ.get('BASE_APP_URL', 'https://thetutortrack.com')
    class_name = "tuition"
    if batch_id:
        batch = Batch.query.get(batch_id)
        if batch and batch.course_class and batch.course_class.subject:
            class_name = f"{batch.course_class.subject} ({batch.name})"
        elif batch:
            class_name = batch.name

    sent = whatsapp_service.send_parent_class_invite(
        to_number=phone_number,
        parent_name="Parent",
        teacher_name=teacher_name,
        student_name="your child",
        invite_code_or_link=f"{base_url}/login",
        class_name=class_name,
    )
    if not sent:
        msg = (
            f"Hi there! 👋\n\n"
            f"{teacher_name} is using TutorTrack AI this year and wants to invite your child to their class.\n\n"
            f"To get started, please reply with your child's full name."
        )
        sent = _send_whatsapp_message(phone_number, msg)
    if sent:
        record_whatsapp_dispatch(current_user)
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

    from services.whatsapp_quota_service import get_user_whatsapp_status, record_whatsapp_dispatch
    wa_status = get_user_whatsapp_status(current_user)
    if not wa_status["can_send"]:
        return jsonify({
            'success': False,
            'quota_exceeded': True,
            'message': 'WhatsApp monthly quota reached. Upgrade your plan or purchase a top-up pack in Billing.'
        }), 403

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
    base_url = os.environ.get('BASE_APP_URL', 'https://thetutortrack.com')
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

        wa_status = get_user_whatsapp_status(current_user)
        if not wa_status["can_send"]:
            break

        success = whatsapp_service.send_parent_class_invite(
            to_number=phone_number,
            parent_name="Parent",
            teacher_name=teacher_name,
            student_name="your child",
            invite_code_or_link=f"{base_url}/login",
        )
        if not success:
            success = _send_whatsapp_message(phone_number, msg)
        if success and record_whatsapp_dispatch(current_user):
            sent_count += 1

    return jsonify({'success': True, 'message': f'Extracted and sent invites to {sent_count} unique valid phone numbers!'})

def _verify_gupshup_signature(payload_bytes: bytes) -> bool:
    """Verify webhook signature using HMAC-SHA256 (supports GUPSHUP_WEBHOOK_SECRET and META_APP_SECRET)."""
    gupshup_secret = os.environ.get('GUPSHUP_WEBHOOK_SECRET', '').strip()
    meta_secret = os.environ.get('META_APP_SECRET', '').strip()

    if not gupshup_secret and not meta_secret:
        # SEC-H6: fail closed. Without a secret anyone could post fake parent messages.
        if current_app.config.get('TESTING'):
            return True
        current_app.logger.error("Neither GUPSHUP_WEBHOOK_SECRET nor META_APP_SECRET configured; rejecting webhook.")
        return False

    received_sig = request.headers.get('x-hub-signature-256', '')
    if not received_sig:
        return False

    for secret in (gupshup_secret, meta_secret):
        if not secret:
            continue
        expected_sig = 'sha256=' + hmac.new(
            secret.encode('utf-8'),
            payload_bytes,
            hashlib.sha256
        ).hexdigest()
        if hmac.compare_digest(received_sig, expected_sig):
            return True

    return False


def _reply_whatsapp(to_number: str, text: str) -> None:
    """Send a reply back to a parent via Gupshup (convenience wrapper)."""
    formatted = to_number if to_number.startswith('+') else f'+{to_number}'
    _send_whatsapp_message(formatted, text)


def _send_with_menu_button(to_number: str, body_text: str, is_gupshup: bool = False) -> bool:
    """Send result response with quick Main Menu reply button, falling back to plain text."""
    if is_gupshup:
        return _reply_whatsapp(to_number, body_text)
    success = whatsapp_service.send_with_menu_button(to_phone=to_number, body_text=body_text)
    if success:
        return True
    return _reply_whatsapp(to_number, body_text)


def _send_concierge_menu(
    to_number: str,
    student,
    batch_name: str,
    has_multiple_students: bool = False,
    is_gupshup: bool = False,
) -> bool:
    """Send the Meta v25.0 Interactive List Concierge Menu with text menu fallback."""
    subject = (
        student.batch.course_class.subject
        if (student.batch and student.batch.course_class)
        else "Class"
    )
    menu_text = (
        f"👋 Hello! TutorTrack Parent Concierge for *{student.name}* ({subject} — {batch_name}).\n\n"
        f"Reply with a keyword or number to choose an option:\n"
        f"1️⃣ *ATTENDANCE* (/attendance) — Check attendance rate & recent classes\n"
        f"2️⃣ *SCORES* (/scores) — View recent test marks & grades\n"
        f"3️⃣ *FEES* (/fees) — Check fee dues & get 1-click UPI pay link\n"
        f"4️⃣ *REPORT* (/report) — View monthly academic progress card\n"
        f"5️⃣ *ASK* (/ask) — Send a direct message to your teacher\n"
        f"6️⃣ *SCHEDULE* (/schedule) — Next class timing, holidays & extra sessions\n"
        f"7️⃣ *LEAVE* (/leave) — Inform teacher in advance of a leave"
    )
    if has_multiple_students:
        menu_text += "\n8️⃣ *SWITCH* (/switch) — Change active child or subject batch"
    menu_text += "\n\n💡 *Tip:* Reply *MENU* anytime to view this menu."

    if is_gupshup:
        return _reply_whatsapp(to_number, menu_text)

    # 1. Primary for Meta Cloud API: Send Meta WhatsApp Cloud API v25.0 Interactive List Message
    success = whatsapp_service.send_parent_concierge_menu(
        to_phone=to_number,
        student_name=student.name,
        batch_name=batch_name,
        has_multiple_students=has_multiple_students,
    )
    if success:
        return True

    # 2. Fallback: Only send numbered text menu if interactive list dispatch failed
    return _reply_whatsapp(to_number, menu_text)


def _reply_family_access_codes(from_number: str, students, phone_candidates) -> None:
    """Send Family Access Codes, only for children whose parent phone matches the sender."""
    owned = []
    for sp in students:
        parent_phone_ok = sp.parent_phone in phone_candidates
        if not parent_phone_ok and sp.parent_id:
            parent = db.session.get(User, sp.parent_id)
            parent_phone_ok = bool(parent and parent.phone_number in phone_candidates)
        if parent_phone_ok:
            owned.append(sp)

    if not owned:
        _reply_whatsapp(
            from_number,
            "We could not find a child linked to this phone number. "
            "Please ask your teacher to check the parent phone number on the class list.",
        )
        return

    need_commit = False
    lines = []
    for sp in owned:
        if not sp.family_access_code:
            from app.helpers import _generate_family_code
            sp.family_access_code = _generate_family_code()
            need_commit = True
        lines.append(f"• {sp.name}: *{sp.family_access_code}*")
    if need_commit:
        safe_commit()

    _reply_whatsapp(
        from_number,
        "🔑 *Your Family Access Code*\n\n"
        + "\n".join(lines)
        + "\n\nUse it to log in at https://thetutortrack.com/login. "
        "Please keep it private.\n\n"
        "💡 Reply *MENU* anytime to check attendance, marks or fees.",
    )


def _handle_inbound_message(
    from_number: str,
    incoming_msg: str,
    interactive_id: str = None,
    is_gupshup: bool = False,
) -> None:
    """Process a single inbound WhatsApp message for onboarding or concierge."""
    clean_digits = "".join(filter(str.isdigit, from_number))
    ten_digit = clean_digits[-10:] if len(clean_digits) >= 10 else clean_digits
    db_phone_number = from_number if from_number.startswith('+') else f"+{clean_digits}"
    phone_candidates = {
        db_phone_number,
        from_number,
        f"+{clean_digits}",
        f"+91{ten_digit}",
        f"+1{ten_digit}",
        ten_digit,
    }

    state = WhatsAppOnboardingState.query.filter(
        WhatsAppOnboardingState.phone_number.in_(phone_candidates)
    ).order_by(WhatsAppOnboardingState.id.desc()).first()

    # If in active onboarding state machine, process onboarding steps
    if state and state.step == 'AWAITING_STUDENT_NAME':
        if len(incoming_msg) < 2:
            _reply_whatsapp(from_number, "That name looks a bit short. Could you try typing your child's full name again?")
            return

        state.student_name = incoming_msg
        state.step = 'AWAITING_PARENT_EMAIL'
        safe_commit()

        _reply_whatsapp(
            from_number,
            f"Nice to meet you, {incoming_msg}'s parent! \n\n"
            f"To create your dashboard and send you monthly progress reports, please reply with your best email address."
        )
        return

    elif state and state.step == 'AWAITING_PARENT_EMAIL':
        email = incoming_msg.lower()
        if '@' not in email or '.' not in email:
            _reply_whatsapp(from_number, "Hmm, that doesn't look like an email address. Could you try typing it one more time?")
            return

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

        # 2. Create the student profile with phone and frictionless token
        student, family_code = create_whatsapp_student_profile(
            batch_id=state.batch_id,
            student_name=state.student_name,
            parent_id=parent.id,
            parent_phone=db_phone_number,
        )

        # 3. Mark state as completed
        state.step = 'COMPLETED'
        safe_commit()

        portal_url = (
            f"https://thetutortrack.com/portal/p/{student.access_token}"
            if student.access_token
            else "https://thetutortrack.com/login"
        )

        _reply_whatsapp(
            from_number,
            f"Perfect! You are all set. 🎉\n\n"
            f"Your parent account has been linked to {email}.\n\n"
            f"• Student: *{state.student_name}*\n"
            f"• Family Access Code: *{family_code}*\n\n"
            f"View live attendance, test results, and syllabus progress anytime without passwords:\n"
            f"{portal_url}\n\n"
            f"💡 Reply *MENU* anytime to this chat to check attendance, marks, fees, or message the teacher!"
        )
        return

    # ---------------------------------------------------------------------------
    # Conversational Parent Concierge (Active Parent Self-Service)
    # ---------------------------------------------------------------------------
    # Find students linked to this phone number
    linked_students = StudentProfile.query.filter(
        StudentProfile.parent_phone.in_(phone_candidates)
    ).all()

    if not linked_students:
        # Check if parent account exists via User email or state
        if state and state.student_name:
            linked_students = StudentProfile.query.filter_by(
                name=state.student_name, batch_id=state.batch_id
            ).all()

    if not linked_students:
        # Check if caller is a registered user (e.g. dual-persona Teacher A) with linked children
        user_match = User.query.filter(
            (User.phone_number.in_(phone_candidates)) |
            (User.username.in_(phone_candidates))
        ).first()
        if user_match:
            linked_students = StudentProfile.query.filter(
                (StudentProfile.parent_id == user_match.id) |
                (StudentProfile.parent_phone.in_(phone_candidates))
            ).all()

    if not linked_students:
        _reply_whatsapp(
            from_number,
            "Welcome to TutorTrack AI! 👋\n\n"
            "We could not find an active student enrollment linked to this phone number. "
            "Please ask your tuition teacher or institute to send an invite to your number to get started!"
        )
        return

    # Determine active student (via session state or default to first enrolled child)
    active_id = parent_state_manager.get_active_student_id(clean_digits)
    student = None
    if active_id:
        for s in linked_students:
            if s.id == active_id:
                student = s
                break
    if not student:
        student = linked_students[0]

    has_multiple = len(linked_students) > 1
    batch_name = student.batch.name if student.batch else "Main Batch"
    subject = (
        student.batch.course_class.subject
        if (student.batch and student.batch.course_class)
        else "Class"
    )

    def reply_button(body_text: str) -> bool:
        return _send_with_menu_button(to_number=from_number, body_text=body_text, is_gupshup=is_gupshup)

    def reply_menu() -> bool:
        batch_label = batch_name if (subject and subject.lower() in batch_name.lower()) else f"{subject} — {batch_name}"
        return _send_concierge_menu(
            from_number,
            student=student,
            batch_name=batch_label,
            has_multiple_students=has_multiple,
            is_gupshup=is_gupshup,
        )

    action_id = (interactive_id or "").strip()
    raw_msg = (incoming_msg or "").strip()
    # Strip WhatsApp formatting markers (like *bold*, _italics_) for clean matching
    clean_msg = raw_msg.replace('*', '').replace('_', '').replace('~', '').strip()
    upper_msg = clean_msg.upper()

    # Normalize slash commands (e.g. /attendance, /scores, /ask <query>, /)
    cmd_body = upper_msg[1:].strip() if upper_msg.startswith('/') else upper_msg
    cmd_token = cmd_body.split()[0] if cmd_body else ""

    # Check for Main Menu / Greeting / Slash Trigger / Reset
    is_menu_cmd = (
        action_id == 'cmd_menu'
        or upper_msg in ('', '/', '?', 'HELP', 'MENU', 'HI', 'HELLO', 'HEY', 'START', 'INFO', 'OPTIONS', 'COMMANDS', 'COMMAND')
        or cmd_token in ('', 'HELP', 'MENU', 'START', 'INFO', 'OPTIONS', 'COMMANDS', 'COMMAND')
        or upper_msg in ('HELP & MENU', 'CLASS MENU & HELP', 'MAIN MENU', 'OPTIONS & MENU')
        or (not upper_msg and not action_id)
    )

    if is_menu_cmd:
        parent_state_manager.reset(clean_digits)
        reply_menu()
        return

    # The student_family_code_welcome template asks parents to reply CODE,
    # because Meta will not approve a login code inside a Utility template.
    if upper_msg == 'CODE' or action_id.upper() == 'CODE':
        _reply_family_access_codes(from_number, linked_students, phone_candidates)
        return

    current_state = parent_state_manager.get_state(clean_digits)

    # ---------------------------------------------------------------------------
    # State Machine Handling: AWAITING_TEACHER_QUERY
    # ---------------------------------------------------------------------------
    if current_state == ParentConversationStateManager.STATE_AWAITING_TEACHER_QUERY:
        teacher = (
            student.batch.course_class.tutor
            if (student.batch and student.batch.course_class)
            else None
        )
        teacher_name = getattr(teacher, 'display_name', None) or "Your teacher"

        if teacher:
            interaction = ParentInteraction(
                student_id=student.id,
                parent_id=student.parent_id or teacher.id,
                teacher_id=teacher.id,
                category='whatsapp',
                message=raw_msg,
                is_resolved=False,
            )
            db.session.add(interaction)
            safe_commit()

            resp_text = (
                f"📨 Your query has been forwarded to *{teacher_name}*:\n"
                f'"{raw_msg}"\n\n'
                f"The instructor has been alerted in their TutorTrack dashboard. "
                f"You will receive their reply directly here on WhatsApp! 👍"
            )
        else:
            resp_text = (
                f"Thank you for your message! Our team has noted your query:\n"
                f'"{raw_msg}"\n\n'
                f"We will notify your teacher right away."
            )
        parent_state_manager.reset(clean_digits)
        reply_button( resp_text)
        return

    # ---------------------------------------------------------------------------
    # State Machine Handling: AWAITING_LEAVE_REASON
    # ---------------------------------------------------------------------------
    if current_state == ParentConversationStateManager.STATE_AWAITING_LEAVE_REASON:
        teacher = (
            student.batch.course_class.tutor
            if (student.batch and student.batch.course_class)
            else None
        )
        teacher_name = getattr(teacher, 'display_name', None) or "Your teacher"

        if teacher:
            interaction = ParentInteraction(
                student_id=student.id,
                parent_id=student.parent_id or teacher.id,
                teacher_id=teacher.id,
                category='leave',
                message=f"Absence Notice: {raw_msg}",
                is_resolved=False,
            )
            db.session.add(interaction)
            safe_commit()

            resp_text = (
                f"📅 Absence notice for *{student.name}* has been logged and sent to *{teacher_name}*:\n"
                f'"{raw_msg}"\n\n'
                f"The teacher has been informed in advance. Thank you!"
            )
        else:
            resp_text = (
                f"📅 Absence notice for *{student.name}* recorded:\n"
                f'"{raw_msg}"'
            )
        parent_state_manager.reset(clean_digits)
        reply_button( resp_text)
        return

    # ---------------------------------------------------------------------------
    # Direct Interactive Action Routing (from Meta List / Button reply id)
    # ---------------------------------------------------------------------------
    if action_id == 'cmd_attendance':
        parent_state_manager.reset(clean_digits)
        total_sessions = ClassSession.query.filter_by(batch_id=student.batch_id).count()
        present_count = Attendance.query.filter_by(student_id=student.id, is_present=True).count()
        att_rate = round(present_count / total_sessions * 100) if total_sessions else 100

        recent_sessions = (
            ClassSession.query.filter_by(batch_id=student.batch_id)
            .order_by(ClassSession.date.desc())
            .limit(3)
            .all()
        )
        history_lines = []
        for s in recent_sessions:
            att = Attendance.query.filter_by(student_id=student.id, session_id=s.id).first()
            status_icon = "✅ Present" if (att and att.is_present) else "❌ Absent"
            date_str = s.date.strftime("%d %b") if s.date else "Session"
            history_lines.append(f"• {date_str} ({s.label or 'Class'}): {status_icon}")

        history_text = "\n".join(history_lines) if history_lines else "No recent sessions logged yet."
        resp_text = (
            f"📊 *Attendance Summary for {student.name}:*\n\n"
            f"• Overall Attendance: *{att_rate}%* ({present_count}/{total_sessions} classes attended)\n\n"
            f"*Recent Sessions:*\n{history_text}\n\n"
            f"Reply *MENU* to view other options."
        )
        reply_button( resp_text)
        return

    if action_id == 'cmd_scores':
        parent_state_manager.reset(clean_digits)
        exams = Exam.query.filter_by(batch_id=student.batch_id).order_by(Exam.date.desc()).limit(3).all()
        score_lines = []
        for e in exams:
            sc = Score.query.filter_by(exam_id=e.id, student_id=student.id).first()
            if sc and e.total_marks:
                pct = round(sc.marks_obtained / e.total_marks * 100, 1)
                marks_str = f"{sc.marks_obtained:g}"
                total_str = f"{e.total_marks:g}"
                score_lines.append(f"• *{e.name}*: {marks_str}/{total_str} ({pct}%)")
            elif sc:
                marks_str = f"{sc.marks_obtained:g}"
                score_lines.append(f"• *{e.name}*: {marks_str} marks")

        if score_lines:
            scores_text = "\n".join(score_lines)
            resp_text = (
                f"📝 *Recent Exam Scores for {student.name}:*\n\n"
                f"{scores_text}\n\n"
                f"Reply *MENU* for other options."
            )
        else:
            resp_text = f"📝 No exam scores recorded yet for {student.name}.\n\nReply *MENU* for options."
        reply_button( resp_text)
        return

    if action_id == 'cmd_fees':
        parent_state_manager.reset(clean_digits)
        unpaid_fees = FeeLedger.query.filter(
            FeeLedger.student_id == student.id,
            FeeLedger.status != 'confirmed'
        ).order_by(FeeLedger.created_at.desc()).all()

        if not unpaid_fees:
            resp_text = (
                f"🎉 All tuition fees for *{student.name}* are fully paid!\n\n"
                f"No pending dues. Reply *MENU* for other options."
            )
        else:
            total_due = sum(f.amount_due for f in unpaid_fees if f.amount_due) / 100
            latest_month = unpaid_fees[0].month_year or "Current Term"
            teacher = (
                student.batch.course_class.tutor
                if (student.batch and student.batch.course_class)
                else None
            )
            inst = getattr(teacher, 'primary_institute', None) if teacher else None
            upi_id = getattr(inst, 'upi_id', None) or "payments@tutortrack"
            inst_name = getattr(inst, 'name', None) or "TutorTrack"
            safe_student_name = student.name.replace(' ', '_')
            upi_link = (
                f"upi://pay?pa={upi_id}&pn={urllib.parse.quote(inst_name)}"
                f"&am={total_due}&cu=INR&tn=TutorTrack_{safe_student_name}"
            )
            portal_link = (
                f"https://thetutortrack.com/portal/p/{student.access_token}"
                if student.access_token
                else "https://thetutortrack.com/login"
            )

            resp_text = (
                f"💳 *Fee Status for {student.name}:*\n\n"
                f"• Pending Amount: *₹{total_due:.2f}* ({latest_month})\n"
                f"• Records: {len(unpaid_fees)} pending invoice(s)\n\n"
                f"🔗 *1-Click UPI Pay Link:*\n{upi_link}\n\n"
                f"Or view breakdown & digital receipts:\n{portal_link}\n\n"
                f"Reply *MENU* for other options."
            )
        reply_button( resp_text)
        return

    if action_id == 'cmd_report':
        parent_state_manager.reset(clean_digits)
        portal_link = (
            f"https://thetutortrack.com/portal/p/{student.access_token}"
            if student.access_token
            else "https://thetutortrack.com/login"
        )
        resp_text = (
            f"📊 *Monthly Academic Progress for {student.name}:*\n\n"
            f"Access your child's live performance roadmap, topic breakdown, and monthly report card here:\n"
            f"{portal_link}\n\n"
            f"No password or login required.\n"
            f"Reply *MENU* for other options."
        )
        reply_button( resp_text)
        return

    if action_id == 'cmd_schedule':
        parent_state_manager.reset(clean_digits)
        now = datetime.datetime.now()
        schedules = []
        if student.batch_id:
            schedules = (
                ClassSchedule.query.filter(
                    ClassSchedule.batch_id == student.batch_id,
                    ClassSchedule.end_time >= now,
                )
                .order_by(ClassSchedule.start_time.asc())
                .limit(3)
                .all()
            )

        sched_lines = []
        for s in schedules:
            start_fmt = s.start_time.strftime("%a, %d %b %I:%M %p")
            sched_lines.append(f"• *{s.title}*: {start_fmt}")

        if sched_lines:
            sched_text = "\n".join(sched_lines)
            resp_text = (
                f"🗓️ *Upcoming Class Schedule for {student.name}* ({subject} — {batch_name}):\n\n"
                f"{sched_text}\n\n"
                f"Reply *MENU* for other options."
            )
        else:
            next_session = (
                ClassSession.query.filter(
                    ClassSession.batch_id == student.batch_id,
                    ClassSession.date >= datetime.date.today(),
                )
                .order_by(ClassSession.date.asc())
                .first()
            )
            if next_session:
                date_str = next_session.date.strftime("%a, %d %b")
                resp_text = (
                    f"🗓️ *Class Schedule for {student.name}* ({subject} — {batch_name}):\n\n"
                    f"• Next Scheduled Session: *{date_str}* ({next_session.label or 'Regular Class'})\n\n"
                    f"Reply *MENU* for other options."
                )
            else:
                resp_text = (
                    f"🗓️ *Class Schedule for {student.name}* ({subject} — {batch_name}):\n\n"
                    f"Regular classes are active as per timetable. No special holidays or extra sessions scheduled.\n\n"
                    f"Reply *MENU* for other options."
                )
        reply_button( resp_text)
        return

    if action_id == 'cmd_leave':
        parent_state_manager.set_state(
            clean_digits, ParentConversationStateManager.STATE_AWAITING_LEAVE_REASON
        )
        _reply_whatsapp(
            from_number,
            "📅 Please reply with the date(s) and reason for absence (e.g., 'Tomorrow - fever').",
        )
        return

    if action_id == 'cmd_ask':
        parent_state_manager.set_state(
            clean_digits, ParentConversationStateManager.STATE_AWAITING_TEACHER_QUERY
        )
        _reply_whatsapp(
            from_number,
            "✍️ Type your question or message for the teacher below, and I'll forward it right away.\n\n"
            "To send a question to your instructor, you can also type: /ask <message>",
        )
        return

    if action_id == 'cmd_switch_student':
        parent_state_manager.reset(clean_digits)
        if not has_multiple:
            resp_text = f"ℹ️ You currently have only 1 student (*{student.name}*) linked to this phone number."
            reply_button( resp_text)
            return

        sent = whatsapp_service.send_student_selection_list(
            to_phone=from_number,
            students=linked_students,
        )
        if not sent:
            opts_lines = [
                f"• *{s.name}* (Reply *select_student_{s.id}*)"
                for s in linked_students
            ]
            fallback_msg = (
                "👥 *Switch Student*\n\n"
                "Please select which child you would like to view:\n"
                + "\n".join(opts_lines)
            )
            _reply_whatsapp(from_number, fallback_msg)
        return

    if action_id.startswith("select_student_") or upper_msg.startswith("SELECT_STUDENT_"):
        target_str = (
            action_id.replace("select_student_", "")
            if action_id.startswith("select_student_")
            else upper_msg.replace("SELECT_STUDENT_", "")
        )
        try:
            target_id = int(target_str.strip())
            for s in linked_students:
                if s.id == target_id:
                    student = s
                    break
            parent_state_manager.set_active_student_id(clean_digits, student.id)
            parent_state_manager.reset(clean_digits)
        except ValueError:
            pass

        b_name = student.batch.name if student.batch else "Main Batch"
        subj = (
            student.batch.course_class.subject
            if (student.batch and student.batch.course_class)
            else "Class"
        )
        _send_concierge_menu(
            from_number,
            student=student,
            batch_name=f"{subj} — {b_name}",
            has_multiple_students=has_multiple,
            is_gupshup=is_gupshup,
        )
        return

    # ---------------------------------------------------------------------------
    # Fallback Text & Keyword Replies Routing (1-8, ATTENDANCE, SCORES, etc.)
    # ---------------------------------------------------------------------------

    # 1. Switch Student Prompt (Keyword: SWITCH, 8)
    if (
        upper_msg in ('8', 'SWITCH', 'SWITCH STUDENT', 'SWITCH_STUDENT')
        or cmd_token in ('8', 'SWITCH')
    ):
        parent_state_manager.reset(clean_digits)
        if not has_multiple:
            resp_text = f"ℹ️ You currently have only 1 student (*{student.name}*) linked to this phone number."
            reply_button( resp_text)
            return

        sent = whatsapp_service.send_student_selection_list(
            to_phone=from_number,
            students=linked_students,
        )
        if not sent:
            opts_lines = [
                f"• *{s.name}* (Reply *select_student_{s.id}*)"
                for s in linked_students
            ]
            fallback_msg = (
                "👥 *Switch Student*\n\n"
                "Please select which child you would like to view:\n"
                + "\n".join(opts_lines)
            )
            _reply_whatsapp(from_number, fallback_msg)
        return

    # 2. Report Absence (Leave Notice - Keyword: LEAVE, 7, REPORT ABSENCE)
    if (
        upper_msg in ('7', 'LEAVE', 'ABSENCE', 'REPORT ABSENCE', 'APPLY LEAVE', 'ABSENT NOTICE', '/LEAVE')
        or cmd_token in ('7', 'LEAVE', 'ABSENCE')
        or upper_msg.startswith('LEAVE ')
        or upper_msg.startswith('/LEAVE ')
        or upper_msg.startswith('7 ')
    ):
        leave_reason = ""
        if upper_msg.startswith('LEAVE '):
            leave_reason = raw_msg[6:].strip()
        elif upper_msg.startswith('/LEAVE '):
            leave_reason = raw_msg[7:].strip()
        elif upper_msg.startswith('7 '):
            leave_reason = raw_msg[2:].strip()

        if leave_reason:
            teacher = (
                student.batch.course_class.tutor
                if (student.batch and student.batch.course_class)
                else None
            )
            teacher_name = getattr(teacher, 'display_name', None) or "Your teacher"
            if teacher:
                interaction = ParentInteraction(
                    student_id=student.id,
                    parent_id=student.parent_id or teacher.id,
                    teacher_id=teacher.id,
                    category='leave',
                    message=f"Absence Notice: {leave_reason}",
                    is_resolved=False,
                )
                db.session.add(interaction)
                safe_commit()
            parent_state_manager.reset(clean_digits)
            resp_text = (
                f"📅 Absence notice for *{student.name}* has been logged and sent to *{teacher_name}*:\n"
                f'"{leave_reason}"\n\n'
                f"The teacher has been informed in advance. Thank you!"
            )
            reply_button( resp_text)
            return

        # Prompt for reason and set state
        parent_state_manager.set_state(
            clean_digits, ParentConversationStateManager.STATE_AWAITING_LEAVE_REASON
        )
        _reply_whatsapp(
            from_number,
            "📅 Please reply with the date(s) and reason for absence (e.g., 'Tomorrow - fever').",
        )
        return

    # 3. Ask Teacher (Keyword: ASK, 5, ASK TEACHER)
    if (
        upper_msg in ('5', 'ASK', 'QUESTION', 'ASK THE TEACHER', 'ASK TEACHER', '/ASK')
        or cmd_token in ('5', 'ASK', 'QUESTION')
        or upper_msg.startswith('5 ')
        or upper_msg.startswith('ASK ')
        or upper_msg.startswith('/ASK ')
    ):
        question_text = ""
        if upper_msg.startswith('5 '):
            question_text = raw_msg[2:].strip()
        elif upper_msg.startswith('ASK ') and upper_msg not in ('ASK TEACHER', 'ASK THE TEACHER'):
            question_text = raw_msg[4:].strip()
        elif upper_msg.startswith('/ASK ') and upper_msg not in ('/ASK TEACHER', '/ASK THE TEACHER'):
            question_text = raw_msg[5:].strip()

        if question_text:
            teacher = (
                student.batch.course_class.tutor
                if (student.batch and student.batch.course_class)
                else None
            )
            teacher_name = getattr(teacher, 'display_name', None) or "Your teacher"
            if teacher:
                interaction = ParentInteraction(
                    student_id=student.id,
                    parent_id=student.parent_id or teacher.id,
                    teacher_id=teacher.id,
                    category='whatsapp',
                    message=question_text,
                    is_resolved=False,
                )
                db.session.add(interaction)
                safe_commit()

                resp_text = (
                    f"📨 Your query has been forwarded to *{teacher_name}*:\n"
                    f'"{question_text}"\n\n'
                    f"The instructor has been alerted in their TutorTrack dashboard. "
                    f"You will receive their reply directly here on WhatsApp! 👍"
                )
            else:
                resp_text = (
                    f"Thank you for your message! Our team has noted your query:\n"
                    f'"{question_text}"\n\n'
                    f"Reply *MENU* to view your dashboard options."
                )
            parent_state_manager.reset(clean_digits)
            reply_button( resp_text)
            return

        # Prompt for query and set state
        parent_state_manager.set_state(
            clean_digits, ParentConversationStateManager.STATE_AWAITING_TEACHER_QUERY
        )
        _reply_whatsapp(
            from_number,
            "✍️ Type your question or message for the teacher below, and I'll forward it right away.\n\n"
            "To send a question to your instructor, you can also type: /ask <message>",
        )
        return

    # 4. Attendance Summary (Keyword: ATTENDANCE, 1)
    if (
        upper_msg in ('1', 'ATTENDANCE', 'ATTEND', 'PRESENT', 'ABSENT')
        or cmd_token in ('1', 'ATTENDANCE', 'ATTEND', 'PRESENT', 'ABSENT')
        or upper_msg in ('CHECK ATTENDANCE', 'ATTENDANCE SUMMARY', 'VIEW ATTENDANCE', 'MY ATTENDANCE')
    ):
        parent_state_manager.reset(clean_digits)
        total_sessions = ClassSession.query.filter_by(batch_id=student.batch_id).count()
        present_count = Attendance.query.filter_by(student_id=student.id, is_present=True).count()
        att_rate = round(present_count / total_sessions * 100) if total_sessions else 100

        recent_sessions = (
            ClassSession.query.filter_by(batch_id=student.batch_id)
            .order_by(ClassSession.date.desc())
            .limit(3)
            .all()
        )
        history_lines = []
        for s in recent_sessions:
            att = Attendance.query.filter_by(student_id=student.id, session_id=s.id).first()
            status_icon = "✅ Present" if (att and att.is_present) else "❌ Absent"
            date_str = s.date.strftime("%d %b") if s.date else "Session"
            history_lines.append(f"• {date_str} ({s.label or 'Class'}): {status_icon}")

        history_text = "\n".join(history_lines) if history_lines else "No recent sessions logged yet."
        resp_text = (
            f"📊 *Attendance Summary for {student.name}:*\n\n"
            f"• Overall Attendance: *{att_rate}%* ({present_count}/{total_sessions} classes attended)\n\n"
            f"*Recent Sessions:*\n{history_text}\n\n"
            f"Reply *MENU* to view other options."
        )
        reply_button( resp_text)
        return

    # 5. Test & Exam Scores (Keyword: SCORES, 2)
    if (
        upper_msg in ('2', 'SCORES', 'SCORE', 'MARKS', 'EXAM', 'EXAMS', 'TEST', 'TESTS')
        or cmd_token in ('2', 'SCORES', 'SCORE', 'MARKS', 'EXAM', 'EXAMS', 'TEST', 'TESTS')
        or upper_msg in ('VIEW EXAM SCORES', 'VIEW EXAM MARKS', 'EXAM SCORES', 'CHECK SCORES', 'CHECK MARKS', 'MY SCORES')
    ):
        parent_state_manager.reset(clean_digits)
        exams = Exam.query.filter_by(batch_id=student.batch_id).order_by(Exam.date.desc()).limit(3).all()
        score_lines = []
        for e in exams:
            sc = Score.query.filter_by(exam_id=e.id, student_id=student.id).first()
            if sc and e.total_marks:
                pct = round(sc.marks_obtained / e.total_marks * 100, 1)
                marks_str = f"{sc.marks_obtained:g}"
                total_str = f"{e.total_marks:g}"
                score_lines.append(f"• *{e.name}*: {marks_str}/{total_str} ({pct}%)")
            elif sc:
                marks_str = f"{sc.marks_obtained:g}"
                score_lines.append(f"• *{e.name}*: {marks_str} marks")

        if score_lines:
            scores_text = "\n".join(score_lines)
            resp_text = (
                f"📝 *Recent Exam Scores for {student.name}:*\n\n"
                f"{scores_text}\n\n"
                f"Reply *MENU* for other options."
            )
        else:
            resp_text = f"📝 No exam scores recorded yet for {student.name}.\n\nReply *MENU* for options."
        reply_button( resp_text)
        return

    # 6. Fee Status & UPI Pay Link (Keyword: FEES, 3)
    if (
        upper_msg in ('3', 'FEES', 'FEE', 'PAY', 'DUE', 'BALANCE')
        or cmd_token in ('3', 'FEES', 'FEE', 'PAY', 'DUE', 'BALANCE')
        or upper_msg in ('CHECK FEE DUES', 'CHECK FEES', 'PAY FEES', 'FEE BALANCE', 'PAY TUITION FEES', 'FEE DUES')
    ):
        parent_state_manager.reset(clean_digits)
        unpaid_fees = FeeLedger.query.filter(
            FeeLedger.student_id == student.id,
            FeeLedger.status != 'confirmed'
        ).order_by(FeeLedger.created_at.desc()).all()

        if not unpaid_fees:
            resp_text = (
                f"🎉 All tuition fees for *{student.name}* are fully paid!\n\n"
                f"No pending dues. Reply *MENU* for other options."
            )
        else:
            total_due = sum(f.amount_due for f in unpaid_fees if f.amount_due) / 100
            latest_month = unpaid_fees[0].month_year or "Current Term"
            teacher = (
                student.batch.course_class.tutor
                if (student.batch and student.batch.course_class)
                else None
            )
            inst = getattr(teacher, 'primary_institute', None) if teacher else None
            upi_id = getattr(inst, 'upi_id', None) or "payments@tutortrack"
            inst_name = getattr(inst, 'name', None) or "TutorTrack"
            safe_student_name = student.name.replace(' ', '_')
            upi_link = (
                f"upi://pay?pa={upi_id}&pn={urllib.parse.quote(inst_name)}"
                f"&am={total_due}&cu=INR&tn=TutorTrack_{safe_student_name}"
            )
            portal_link = (
                f"https://thetutortrack.com/portal/p/{student.access_token}"
                if student.access_token
                else "https://thetutortrack.com/login"
            )

            resp_text = (
                f"💳 *Fee Status for {student.name}:*\n\n"
                f"• Pending Amount: *₹{total_due:.2f}* ({latest_month})\n"
                f"• Records: {len(unpaid_fees)} pending invoice(s)\n\n"
                f"🔗 *1-Click UPI Pay Link:*\n{upi_link}\n\n"
                f"Or view breakdown & digital receipts:\n{portal_link}\n\n"
                f"Reply *MENU* for other options."
            )
        reply_button( resp_text)
        return

    # 7. Monthly Progress Report (Keyword: REPORT, 4)
    if (
        upper_msg in ('4', 'REPORT', 'REPORTS', 'CARD', 'PROGRESS')
        or cmd_token in ('4', 'REPORT', 'REPORTS', 'CARD', 'PROGRESS')
        or upper_msg in ('ACADEMIC PROGRESS & MENU', 'VIEW REPORT CARD', 'PROGRESS REPORT', 'ACADEMIC PROGRESS', 'MONTHLY PROGRESS', 'REPORT CARD')
    ):
        parent_state_manager.reset(clean_digits)
        portal_link = (
            f"https://thetutortrack.com/portal/p/{student.access_token}"
            if student.access_token
            else "https://thetutortrack.com/login"
        )
        resp_text = (
            f"📊 *Monthly Academic Progress for {student.name}:*\n\n"
            f"Access your child's live performance roadmap, topic breakdown, and monthly report card here:\n"
            f"{portal_link}\n\n"
            f"No password or login required.\n"
            f"Reply *MENU* for other options."
        )
        reply_button( resp_text)
        return

    # 8. Class Schedule (Keyword: SCHEDULE, 6)
    if (
        upper_msg in ('6', 'SCHEDULE', 'TIMING', 'TIMETABLE', 'CLASSES')
        or cmd_token in ('6', 'SCHEDULE', 'TIMING', 'TIMETABLE')
        or upper_msg in ('CLASS SCHEDULE', 'VIEW SCHEDULE', 'CHECK SCHEDULE')
    ):
        parent_state_manager.reset(clean_digits)
        now = datetime.datetime.now()
        schedules = []
        if student.batch_id:
            schedules = (
                ClassSchedule.query.filter(
                    ClassSchedule.batch_id == student.batch_id,
                    ClassSchedule.end_time >= now,
                )
                .order_by(ClassSchedule.start_time.asc())
                .limit(3)
                .all()
            )

        sched_lines = []
        for s in schedules:
            start_fmt = s.start_time.strftime("%a, %d %b %I:%M %p")
            sched_lines.append(f"• *{s.title}*: {start_fmt}")

        if sched_lines:
            sched_text = "\n".join(sched_lines)
            resp_text = (
                f"🗓️ *Upcoming Class Schedule for {student.name}* ({subject} — {batch_name}):\n\n"
                f"{sched_text}\n\n"
                f"Reply *MENU* for other options."
            )
        else:
            next_session = (
                ClassSession.query.filter(
                    ClassSession.batch_id == student.batch_id,
                    ClassSession.date >= datetime.date.today(),
                )
                .order_by(ClassSession.date.asc())
                .first()
            )
            if next_session:
                date_str = next_session.date.strftime("%a, %d %b")
                resp_text = (
                    f"🗓️ *Class Schedule for {student.name}* ({subject} — {batch_name}):\n\n"
                    f"• Next Scheduled Session: *{date_str}* ({next_session.label or 'Regular Class'})\n\n"
                    f"Reply *MENU* for other options."
                )
            else:
                resp_text = (
                    f"🗓️ *Class Schedule for {student.name}* ({subject} — {batch_name}):\n\n"
                    f"Regular classes are active as per timetable. No special holidays or extra sessions scheduled.\n\n"
                    f"Reply *MENU* for other options."
                )
        reply_button( resp_text)
        return

    # 9. Unknown Slash Commands
    if upper_msg.startswith('/') and cmd_token:
        reply_button(
            f"Unknown command: *{raw_msg}*.\n\n"
            f"Tap *Main Menu* below or reply *MENU* to view all available options.",
        )
        return

    # 10. Direct Conversational Inquiry Fallback
    teacher = (
        student.batch.course_class.tutor
        if (student.batch and student.batch.course_class)
        else None
    )
    teacher_name = getattr(teacher, 'display_name', None) or "Your teacher"

    if teacher:
        interaction = ParentInteraction(
            student_id=student.id,
            parent_id=student.parent_id or teacher.id,
            teacher_id=teacher.id,
            category='whatsapp',
            message=raw_msg,
            is_resolved=False,
        )
        db.session.add(interaction)
        safe_commit()

        resp_text = (
            f"📨 Your query has been forwarded to *{teacher_name}*:\n"
            f'"{raw_msg}"\n\n'
            f"The instructor has been alerted in their TutorTrack dashboard. "
            f"You will receive their reply directly here on WhatsApp! 👍"
        )
    else:
        resp_text = (
            f"Thank you for your message! Our team has noted your query:\n"
            f'"{raw_msg}"\n\n'
            f"Reply *MENU* to view your dashboard options."
        )
    parent_state_manager.reset(clean_digits)
    reply_button( resp_text)
    return


@bp.route('/api/whatsapp/webhook', methods=['GET', 'POST'])
@bp.route('/webhook', methods=['GET', 'POST'])
def whatsapp_webhook():
    """WhatsApp webhook endpoint supporting Meta Cloud API (v25.0) and Gupshup.
    GET — Meta subscription handshake verification or Gupshup URL verification ping.
    POST — Inbound message & interactive event processing.
    """
    if request.method == 'GET':
        mode = request.args.get('hub.mode')
        token = request.args.get('hub.verify_token')
        challenge = request.args.get('hub.challenge')
        # SEC-H6: no built-in default token; it has to come from the server settings.
        expected_token = (
            os.environ.get('VERIFY_TOKEN')
            or os.environ.get('META_VERIFY_TOKEN')
            or ''
        )
        if mode == 'subscribe' and expected_token and token and hmac.compare_digest(token, expected_token):
            # SEC-L3: echo the challenge as plain text, never as HTML.
            return (challenge or "OK"), 200, {'Content-Type': 'text/plain; charset=utf-8'}
        return "OK", 200

    raw_body = request.get_data()

    if not _verify_gupshup_signature(raw_body):
        current_app.logger.warning("[SECURITY] Invalid webhook signature")
        return "Forbidden", 403

    data = request.get_json(silent=True) or {}

    current_app.logger.warning(
        f"[WHATSAPP WEBHOOK] raw={raw_body.decode('utf-8', errors='replace')}"
    )

    # Extract inbound messages supporting Meta Cloud API and legacy Gupshup payloads
    inbound_messages = []

    # Format 1: Meta WhatsApp Cloud API / Gupshup Enterprise
    if 'entry' in data:
        for entry in data.get('entry', []):
            for change in entry.get('changes', []):
                val = change.get('value', {})
                for msg in val.get('messages', []):
                    sender = str(msg.get('from', '')).strip()
                    m_type = msg.get('type', '')
                    text = ""
                    action_id = ""

                    if m_type == 'text':
                        text = msg.get('text', {}).get('body', '').strip()
                    elif m_type == 'button':
                        text = msg.get('button', {}).get('text', '').strip()
                        action_id = msg.get('button', {}).get('payload', '').strip()
                    elif m_type == 'interactive':
                        inter = msg.get('interactive', {})
                        if 'list_reply' in inter:
                            action_id = inter['list_reply'].get('id', '').strip()
                            text = inter['list_reply'].get('title', '').strip()
                        elif 'button_reply' in inter:
                            action_id = inter['button_reply'].get('id', '').strip()
                            text = inter['button_reply'].get('title', '').strip()
                        elif inter.get('type') == 'list_reply':
                            list_reply = inter.get('list_reply', {})
                            action_id = list_reply.get('id', '').strip()
                            text = list_reply.get('title', '').strip()
                        elif inter.get('type') == 'button_reply':
                            button_reply = inter.get('button_reply', {})
                            action_id = button_reply.get('id', '').strip()
                            text = button_reply.get('title', '').strip()

                    if sender and (text or action_id):
                        inbound_messages.append((sender, text, action_id, False))

    # Format 2: Legacy Gupshup payload
    if not inbound_messages:
        event_type = data.get('type', '')
        if event_type == 'message':
            payload = data.get('payload', {})
            msg_payload = payload.get('payload', {})
            from_number = str(payload.get('source', '')).strip()
            text = msg_payload.get('text', '').strip()
            action_id = msg_payload.get('id', '').strip() or msg_payload.get('postbackText', '').strip()
            if from_number and (text or action_id):
                inbound_messages.append((from_number, text, action_id, True))

    # If this is a status event (enqueued, sent, delivered, read) or unsupported event, ignore cleanly
    if not inbound_messages:
        return jsonify({'status': 'ignored'}), 200

    for item in inbound_messages:
        is_gupshup_source = False
        if len(item) == 4:
            from_number, incoming_msg, action_id, is_gupshup_source = item
        elif len(item) == 3:
            from_number, incoming_msg, action_id = item
        else:
            from_number, incoming_msg = item
            action_id = None
        _handle_inbound_message(
            from_number, incoming_msg, interactive_id=action_id, is_gupshup=is_gupshup_source
        )

    return jsonify({'status': 'ok'}), 200


@bp.route('/api/whatsapp/conversational_components', methods=['GET'])
@login_required
def get_conversational_components():
    """Retrieve configured WhatsApp Conversational Components (commands & ice breakers)."""
    if current_user.role not in ('admin', 'teacher'):
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403

    config_data = whatsapp_service.get_conversational_automation()
    return jsonify({'success': True, 'data': config_data})


@bp.route('/api/whatsapp/conversational_components', methods=['POST'])
@login_required
def configure_conversational_components():
    """Configure WhatsApp Conversational Components on Meta phone number via API."""
    if current_user.role != 'admin':
        return jsonify({'success': False, 'message': 'Unauthorized. Admin access required.'}), 403

    data = request.get_json(silent=True) or {}
    commands = data.get('commands')
    prompts = data.get('prompts')

    try:
        result = whatsapp_service.configure_conversational_automation(
            commands=commands,
            prompts=prompts,
        )
        return jsonify({'success': True, 'result': result})
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    except Exception as e:
        return jsonify({'success': False, 'message': f'Failed to configure: {str(e)}'}), 500

