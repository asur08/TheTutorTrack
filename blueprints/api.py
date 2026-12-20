"""
API blueprint: General purpose API endpoints (tickets, platform assistant, health checks).
"""
from flask import (
    Blueprint, request, jsonify, current_app, redirect, url_for, flash
)
from flask_login import login_required, current_user
from app.extensions import limiter, csrf

from app.helpers import safe_commit  # noqa: E402
from services.ai_service import (
    AIUnavailableError,
    InsufficientCreditsError,
    call_gemini,
)
from app.helpers import public_base_url  # noqa: E402

bp = Blueprint('api', __name__)

@bp.route('/api/students', methods=['GET'])
@login_required
def get_students_api():
    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403
    # Logic for fetching students for a teacher... (extracted from app.py)
    return jsonify({"students": []})

@bp.route('/api/students', methods=['POST'])
@login_required
def create_student_api():
    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    # Parse JSON body safely
    data = request.get_json(silent=True) or {}

    # Wrap incoming request payload processing in an immediate validation check:
    # If key fields are missing or read as undefined, return 400 Bad Request
    class_id = data.get('classId') or data.get('class_id') or data.get('batch_id')
    name = data.get('name') or data.get('student_name')
    roll_number = data.get('roll_number') or data.get('rollNumber') or ''
    parent_phone = data.get('parent_phone') or data.get('parent_whatsapp')

    if not class_id or not name:
        return jsonify({"error": "Bad Request", "message": "Missing required field: classId or student details"}), 400

    # Ensure context exists
    import secrets
    from app import Batch, CourseClass, Student, StudentProfile, db, _generate_family_code

    batch = db.session.get(Batch, class_id)
    if batch:
        course = batch.course_class
    else:
        course = db.session.get(CourseClass, class_id)

    if not course:
        return jsonify({"error": "Bad Request", "message": "Class or batch not found"}), 400

    # Verify authorization/ownership
    if str(course.user_id) != str(current_user.id):
        return jsonify({"error": "Unauthorized"}), 403

    # Check tier/plan limits
    from app.plan_limits import can_add_student
    allowed, reason = can_add_student(current_user)
    if not allowed:
        return jsonify({"error": "Plan Limit Reached", "message": reason}), 402

    # Save to roster database
    try:
        family_code = _generate_family_code()
        access_token = secrets.token_urlsafe(24)

        if batch:
            # Check duplicate enrollment in batch
            existing_sp = StudentProfile.query.filter_by(batch_id=batch.id, name=name).first()
            if existing_sp:
                return jsonify({"error": "Conflict", "message": f'Student "{name}" is already enrolled in this batch.'}), 409

            age = data.get('age')
            sp = StudentProfile(
                name=name,
                age=int(age) if age else None,
                batch_id=batch.id,
                parent_phone=parent_phone or None,
                access_token=access_token,
                family_access_code=family_code,
                account_status='pending',
                institute_id=current_user.primary_institute_id,
            )
            db.session.add(sp)
            db.session.flush()
            student_id = sp.id
        else:
            # Course-level enrollment
            existing_s = Student.query.filter_by(course_id=course.id, name=name).first()
            if existing_s:
                return jsonify({"error": "Conflict", "message": f'Student "{name}" is already enrolled in this class.'}), 409

            # Ensure default batch exists for course
            batch = course.batches[0] if course.batches else None
            if not batch:
                batch = Batch(
                    name="Main Batch",
                    course_class_id=course.id,
                    institute_id=current_user.primary_institute_id,
                )
                db.session.add(batch)
                db.session.flush()

            new_student = Student(
                name=name,
                roll_number=roll_number,
                parent_phone=parent_phone,
                course_id=course.id
            )
            db.session.add(new_student)

            sp = StudentProfile(
                name=name,
                batch_id=batch.id,
                parent_phone=parent_phone or None,
                access_token=access_token,
                family_access_code=family_code,
                account_status='pending',
                institute_id=current_user.primary_institute_id,
            )
            db.session.add(sp)
            db.session.flush()
            student_id = new_student.id

        if not safe_commit():
            return jsonify({"error": "Internal Server Error", "message": "Failed to register student."}), 500

        base_url = public_base_url()
        portal_url = f"{base_url}/portal/p/{access_token}" if access_token else ""
        return jsonify({
            "success": True,
            "id": student_id,
            "family_access_code": family_code,
            "access_token": access_token,
            "portal_url": portal_url,
        }), 201

    except Exception as e:
        db.session.rollback()
        current_app.logger.error("API student registration failure: %s", e, exc_info=True)
        return jsonify({"error": "Internal Server Error", "message": "An unexpected error occurred. Please try again."}), 500


@bp.route('/submit_ticket', methods=['POST'])
@login_required
def submit_ticket():
    from app import db, SupportTicket
    subject = (request.form.get('subject') or (request.get_json() or {}).get('subject') or '').strip()
    message = (request.form.get('message') or (request.get_json() or {}).get('message') or '').strip()
    if not subject or not message:
        if request.is_json:
            return jsonify({"error": "Missing fields"}), 400
        flash("Please provide both a subject and details.", "error")
        return redirect(url_for('pages.support_center'))
    ticket = SupportTicket(user_id=current_user.id, subject=subject, message=message)
    db.session.add(ticket)
    if not safe_commit():
        if request.is_json:
            return jsonify({"error": "Failed to submit ticket. Please try again."}), 500
        flash("Failed to submit ticket. Please try again.", "error")
        return redirect(url_for('pages.support_center'))
    if request.is_json:
        return jsonify({"success": True, "message": "Ticket submitted successfully."})
    flash("Support ticket submitted successfully! Our team will get back to you shortly.", "success")
    return redirect(url_for('pages.support_center'))


@bp.route('/ai/health')
@login_required
def ai_health():
    from app import db, gemini_client
    results = {"db": "down", "ai": "down"}
    try:
        db.session.execute(db.text('SELECT 1'))
        results["db"] = "up"
    except Exception:
        pass
    if gemini_client:
        results["ai"] = "up"
    return jsonify(results)

@bp.route('/api/contact', methods=['POST'])
@limiter.limit("10 per hour")
def contact_submit():
    from flask import current_app
    from flask_mail import Message
    from app import send_email_async
    import re

    data = request.get_json() or {}
    name = data.get('name', '').strip()
    email = data.get('email', '').strip()
    role = data.get('role', '').strip()
    message = data.get('message', '').strip()

    if not name or not email or not message:
        return jsonify({"success": False, "error": "Name, email, and message are required."}), 400

    if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
        return jsonify({"success": False, "error": "Invalid email address format."}), 400

    if len(message) > 5000:
        return jsonify({"success": False, "error": "Message too long (max 5000 characters)."}), 400

    try:
        subject = f"Contact Form Submission from {name} ({role})"
        recipients = [current_app.config.get('MAIL_USERNAME', 'support@thetutortrack.com') or 'support@thetutortrack.com']

        msg = Message(subject, recipients=recipients)
        msg.body = f"Name: {name}\nEmail: {email}\nRole: {role}\nMessage:\n{message}"
        if send_email_async(msg):
            return jsonify({"success": True, "message": "Message sent successfully!"})
        else:
            return jsonify({"success": False, "message": "Message could not be sent. Please try again."}), 503
    except Exception as e:
        current_app.logger.error(f"Failed to send contact notification: {e}")
        return jsonify({"success": False, "message": "Message could not be sent. Please try again."}), 503


@bp.route('/ai_insight/<int:student_id>', methods=['GET'])
@login_required
def ai_insight(student_id):
    from app import Student, TestRecord

    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    student = Student.query.get_or_404(student_id)
    if str(student.course.user_id) != str(current_user.id):
        return jsonify({"error": "Unauthorized"}), 403

    records = TestRecord.query.filter_by(student_id=student_id).order_by(TestRecord.test_date.desc()).limit(5).all()
    if not records:
        return jsonify({"error": f"No test records found for student {student.name}. Add a test record first."}), 404

    marks_text = "\n".join(
        f"- {r.test_date} ({r.topic_name}): {r.marks_obtained}/{r.total_marks}"
        for r in reversed(records)
    )
    prompt = (
        f"Analyze these test marks for student {student.name}. "
        f"Identify the overall performance trend and give ONE concise, actionable teaching suggestion.\n\n"
        f"Recent Marks:\n{marks_text}"
    )

    try:
        insight_text = call_gemini(current_user, prompt, credits=1, default_model='gemini-2.5-flash')
        safe_commit()
        return jsonify({"insight": insight_text})
    except InsufficientCreditsError as e:
        return jsonify({"error": str(e)}), 402
    except AIUnavailableError:
        return jsonify({"error": "AI not configured. Please contact support."}), 500
    except Exception as e:
        current_app.logger.error(f"Gemini error in ai_insight: {e}")
        return jsonify({"error": "Failed to generate insight. Please try again."}), 500


# ---------------------------------------------------------------------------
# Razorpay Standard Web Checkout Endpoints
# ---------------------------------------------------------------------------

@bp.route('/api/create-order', methods=['POST'])
@csrf.exempt
def api_create_order():
    """
    Razorpay standard checkout order creation endpoint.
    POST /api/create-order
    """
    from blueprints.payment import handle_create_order
    return handle_create_order()


@bp.route('/api/verify-payment', methods=['POST'])
@csrf.exempt
def api_verify_payment():
    """
    Razorpay standard checkout signature verification endpoint.
    POST /api/verify-payment
    """
    from blueprints.payment import handle_verify_payment
    return handle_verify_payment()

