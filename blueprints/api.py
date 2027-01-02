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
    from app.services import DataScopingService
    from services.enrollment_service import ensure_profiles
    courses = DataScopingService.scope_courses(current_user).all()
    ensure_profiles(courses)
    return jsonify({"students": [
        {"id": sp.id, "name": sp.name, "class_id": c.id, "batch_id": b.id, "batch_name": b.name}
        for c in courses for b in c.batches for sp in b.students
    ]})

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

    from app import Batch, CourseClass, db
    from app.plan_limits import can_add_student
    from app.services import DataScopingService
    from services.enrollment_service import enroll_student_to_batch, enroll_student_to_course

    try:
        class_id = int(class_id)
        age = int(data['age']) if data.get('age') else None
    except (TypeError, ValueError):
        return jsonify({"error": "Bad Request", "message": "Class and age must be numbers."}), 400
    name = str(name)
    parent_phone = str(parent_phone).strip() if parent_phone else None

    # "classId" has always meant a batch or a class, and the two are numbered
    # separately. Take the one this teacher can use, batches first.
    def allowed_one(model):
        return db.session.get(model, class_id) if DataScopingService.can_manage(
            current_user, model, class_id) else None

    only_batch = not (data.get('classId') or data.get('class_id'))
    batch = allowed_one(Batch)
    course = None if batch or only_batch else allowed_one(CourseClass)
    if not batch and not course:
        exists = db.session.get(Batch, class_id) or (
            not only_batch and db.session.get(CourseClass, class_id))
        if exists:
            return jsonify({"error": "Unauthorized"}), 403
        return jsonify({"error": "Bad Request", "message": "Class or batch not found"}), 400

    allowed, reason = can_add_student(current_user)
    if not allowed:
        return jsonify({"error": "Plan Limit Reached", "message": reason}), 402

    try:
        if batch:
            sp, family_code = enroll_student_to_batch(
                current_user, batch, name, age=age, parent_phone=parent_phone)
        else:
            sp, family_code = enroll_student_to_course(
                current_user, course, name, roll_number=str(roll_number), parent_phone=parent_phone or '')
    except ValueError as exc:
        status = 409 if 'already enrolled' in str(exc) else 400
        return jsonify({"error": "Conflict" if status == 409 else "Bad Request", "message": str(exc)}), status
    except Exception as e:
        db.session.rollback()
        current_app.logger.error("API student registration failure: %s", e, exc_info=True)
        return jsonify({"error": "Internal Server Error", "message": "An unexpected error occurred. Please try again."}), 500

    return jsonify({
        "success": True,
        "id": sp.id,
        "family_access_code": family_code,
        "access_token": sp.access_token,
        "portal_url": f"{public_base_url()}/portal/p/{sp.access_token}",
    }), 201


@bp.route('/submit_ticket', methods=['POST'])
@limiter.limit("10 per hour")
@login_required
def submit_ticket():
    from app import db, SupportTicket
    data = (request.get_json(silent=True) or {}) if request.is_json else request.form
    subject = str(data.get('subject') or '').strip()
    message = str(data.get('message') or '').strip()
    error = None
    if not subject or not message:
        error = "Please provide both a subject and details."
    elif len(subject) > 200 or len(message) > 5000:
        error = "Please keep the subject under 200 and the details under 5000 characters."
    if error:
        if request.is_json:
            return jsonify({"error": error}), 400
        flash(error, "error")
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
    name, email, role, message = (
        str(data.get(key) or '').strip() for key in ('name', 'email', 'role', 'message'))

    if not name or not email or not message:
        return jsonify({"success": False, "error": "Name, email, and message are required."}), 400

    if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
        return jsonify({"success": False, "error": "Invalid email address format."}), 400

    if len(name) > 100 or len(role) > 100 or len(email) > 254:
        return jsonify({"success": False, "error": "Please shorten your name, role or email."}), 400

    if len(message) > 5000:
        return jsonify({"success": False, "error": "Message too long (max 5000 characters)."}), 400

    try:
        subject = f"Contact Form Submission from {name} ({role})"
        recipients = [current_app.config['SUPPORT_EMAIL']]

        msg = Message(subject, recipients=recipients)
        msg.body = f"Name: {name}\nEmail: {email}\nRole: {role}\nMessage:\n{message}"
        if send_email_async(msg):
            return jsonify({"success": True, "message": "Message sent successfully!"})
        else:
            return jsonify({"success": False, "message": "Message could not be sent. Please try again."}), 503
    except Exception as e:
        current_app.logger.error(f"Failed to send contact notification: {e}")
        return jsonify({"success": False, "message": "Message could not be sent. Please try again."}), 503


# POST, so that a link on another site can't spend a teacher's credits.
@bp.route('/ai_insight/<int:student_id>', methods=['POST'])
@limiter.limit("30 per hour")
@login_required
def ai_insight(student_id):
    from app import Exam, Score, StudentProfile, db
    from app.services import DataScopingService

    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    student = db.session.get(StudentProfile, student_id)
    if student is None:
        return jsonify({"error": "Student not found."}), 404
    if not DataScopingService.has_resource_access(current_user, StudentProfile, student_id):
        return jsonify({"error": "Unauthorized"}), 403

    records = (
        db.session.query(Score, Exam)
        .join(Exam, Score.exam_id == Exam.id)
        .filter(Score.student_id == student.id)
        .order_by(Exam.date.desc(), Exam.id.desc())
        .limit(5)
        .all()
    )
    if not records:
        return jsonify({"error": f"{student.name} has no marks yet. Add a test mark first."}), 404

    marks_text = "\n".join(
        f"- {exam.date} ({exam.name}): {score.marks_obtained:g}/{exam.total_marks}"
        for score, exam in reversed(records)
    )
    prompt = (
        f"Analyze these test marks for student {student.name}. "
        f"Identify the overall performance trend and give ONE concise, actionable teaching suggestion.\n\n"
        f"Recent Marks:\n{marks_text}"
    )

    try:
        insight_text = call_gemini(current_user, prompt, credits=1)
        safe_commit()
        return jsonify({"insight": insight_text})
    except InsufficientCreditsError as e:
        return jsonify({"error": str(e)}), 402
    except AIUnavailableError:
        # Raised before any credit is taken.
        return jsonify({"error": "AI tips are not switched on yet. No credit was used."}), 503
    except Exception as e:
        current_app.logger.error(f"Gemini error in ai_insight: {e}")
        return jsonify({"error": "Failed to generate insight. Please try again."}), 500


# ---------------------------------------------------------------------------
# Razorpay Standard Web Checkout Endpoints
# ---------------------------------------------------------------------------

@bp.route('/api/create-order', methods=['POST'])
@limiter.limit("30 per hour")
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

