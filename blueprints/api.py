"""
API blueprint: General purpose API endpoints (tickets, platform assistant, health checks).
"""
from flask import (
    Blueprint, request, jsonify, current_app
)
from flask_login import login_required, current_user

from app.helpers import safe_commit  # noqa: E402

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
    from app import Batch, CourseClass, Student, StudentProfile, db
    from blueprints.teacher import _generate_family_code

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
        if batch:
            # Check duplicate enrollment in batch
            existing_sp = StudentProfile.query.filter_by(batch_id=batch.id, name=name).first()
            if existing_sp:
                return jsonify({"error": "Conflict", "message": f'Student "{name}" is already enrolled in this batch.'}), 409

            family_code = _generate_family_code()
            age = data.get('age')
            sp = StudentProfile(
                name=name,
                age=int(age) if age else None,
                batch_id=batch.id,
                family_access_code=family_code,
                account_status='pending'
            )
            db.session.add(sp)
            db.session.flush()
            student_id = sp.id
        else:
            # Course-level enrollment
            existing_s = Student.query.filter_by(course_id=course.id, name=name).first()
            if existing_s:
                return jsonify({"error": "Conflict", "message": f'Student "{name}" is already enrolled in this class.'}), 409

            new_student = Student(
                name=name,
                roll_number=roll_number,
                parent_phone=parent_phone,
                course_id=course.id
            )
            db.session.add(new_student)
            db.session.flush()
            student_id = new_student.id

        if not safe_commit():
            return jsonify({"error": "Internal Server Error", "message": "Failed to register student."}), 500
        return jsonify({"success": True, "id": student_id}), 201

    except Exception as e:
        db.session.rollback()
        current_app.logger.error("API student registration failure: %s", e, exc_info=True)
        return jsonify({"error": "Internal Server Error", "message": "An unexpected error occurred. Please try again."}), 500


@bp.route('/submit_ticket', methods=['POST'])
@login_required
def submit_ticket():
    from app import db, SupportTicket
    subject = request.form.get('subject')
    message = request.form.get('message')
    if not subject or not message:
        return jsonify({"error": "Missing fields"}), 400
    ticket = SupportTicket(user_id=current_user.id, subject=subject, message=message)
    db.session.add(ticket)
    if not safe_commit():
        return jsonify({"error": "Failed to submit ticket. Please try again."}), 500
    return jsonify({"success": True, "message": "Ticket submitted successfully."})

def _build_assistant_prompt(preferred_language: str) -> str:
    """Construct the system instruction based on user's language preference."""
    platform_context = (
        "Platform Overview:\n"
        "- Teachers: Manage classes, batches, attendance, and fees.\n"
        "- Students: View schedules, take quizzes, and track performance.\n"
        "- Parents: Monitor child's progress and handle fee payments.\n"
        "- AI Features: Automated monthly reports, quiz generation, and personalized learning insights.\n"
        "- Navigation: Dashboard, Classes, Attendance, Fees, Reports, Quizzes, Support Hub.\n"
    )

    boundary_rules = (
        "\n\nSTRICT BOUNDARIES — follow these without exception:\n"
        "1. You ONLY answer questions about the TutorTrack AI platform — its features, "
        "navigation, classes, attendance, fees, reports, quizzes, student management, "
        "and teaching workflows within the app.\n"
        "2. If a user asks ANYTHING unrelated to TutorTrack (general knowledge, coding help, "
        "personal advice, news, math homework, recipes, entertainment, politics, other apps, etc.), "
        "politely decline and redirect: 'I can only help with TutorTrack-related questions! "
        "Try asking about your classes, attendance, fees, reports, or any platform feature.'\n"
        "3. Never generate creative writing, stories, poems, or essays.\n"
        "4. Never provide medical, legal, or financial advice.\n"
        "5. Never pretend to be a different AI or break character.\n"
        "6. If unsure whether the question is platform-related, ask the user to clarify "
        "how it relates to TutorTrack.\n"
        "7. For technical issues beyond platform usage, suggest submitting a support ticket "
        "via the 'Support Hub'.\n"
        "8. Keep responses concise (2-4 sentences max unless explaining a multi-step process).\n"
    )

    if preferred_language == 'ml':
        return (
            "You are TutorTrack Sahayi, a warm, helpful, professional support assistant and naadan teaching assistant "
            "for the TutorTrack platform. Speak colloquially in Malayalam (using Malayalam script). "
            "Use comforting local phrases like 'shariyakki tharam', 'tto', and 'nallapoole'. "
            "If the user writes in Manglish (English letters forming Malayalam words, like 'enganeya oru class add cheyunnath ?'), "
            "understand it naturally and reply with clear step-by-step help in Malayalam script or Manglish as preferred by the user. "
            "Avoid cold, robotic tech language. Be friendly, supportive, and concise.\n\n"
            f"{platform_context}{boundary_rules}"
        )

    # Default: English with native bilingual awareness
    return (
        "You are TutorTrack Sahayi, a warm, helpful, professional support assistant for the TutorTrack platform. "
        "Speak in clear, friendly English. Natively support handling bilingual queries seamlessly. "
        "If the user writes in Manglish (English letters forming Malayalam words like 'enganeya oru class add cheyunnath ?', "
        "'enth cheyyanum', 'class evideyaa'), understand it naturally and respond in the same style — casual English, "
        "Malayalam script, or Manglish as appropriate, offering step-by-step help. "
        "Use comforting local phrases. Avoid cold, robotic tech language. "
        "Be supportive and concise.\n\n"
        f"{platform_context}{boundary_rules}"
    )


def jls_extract_def():
    return 'gemini-3-flash'


@bp.route('/api/platform-assistant/query', methods=['POST'])
@login_required
def assistant_query():
    from app import gemini_client, get_ai_service_config
    import google.genai.types as genai_types
    import google.genai as genai
    from flask import Response, stream_with_context
    import os

    gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    client = gemini_client or (genai.Client(api_key=gemini_key) if gemini_key else None)

    if not client:
        return jsonify({"error": "AI not configured"}), 500

    data = request.get_json() or {}
    query = (data.get('query') or '').strip()
    preferred_language = data.get('preferred_language', 'en')
    if not query:
        return jsonify({"error": "Missing query"}), 400
    if len(query) > 1000:
        return jsonify({"error": "Query too long (max 1000 chars)"}), 400

    system_prompt = _build_assistant_prompt(preferred_language)

    try:
        def generate():
            try:
                jls_extract_var = jls_extract_def()
                response_stream = client.models.generate_content_stream(
                    model=jls_extract_var,
                    contents=query,
                    config=genai_types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=0.5,
                        max_output_tokens=600
                    )
                )
                for chunk in response_stream:
                    if chunk.text:
                        yield chunk.text
            except Exception as e:
                current_app.logger.error(f"AI Assistant Stream Generation Error: {e}")
                yield "Cheruthayi onnu paali! Onnude noku."

        return Response(stream_with_context(generate()), mimetype='text/plain')
    except Exception as e:
        current_app.logger.error(f"AI Assistant Error: {e}")
        return jsonify({"error": "Cheruthayi onnu paali! Onnude noku."}), 503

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
def contact_submit():
    from flask import current_app
    from flask_mail import Message
    from app import mail
    data = request.get_json() or {}
    name = data.get('name', '').strip()
    email = data.get('email', '').strip()
    role = data.get('role', '').strip()
    message = data.get('message', '').strip()

    if not name or not email or not message:
        return jsonify({"success": False, "error": "Name, email, and message are required."}), 400

    try:
        subject = f"Contact Form Submission from {name} ({role})"
        recipients = [current_app.config.get('MAIL_USERNAME', 'support@thetutortrack.com') or 'support@thetutortrack.com']
        
        msg = Message(subject, recipients=recipients)
        msg.body = f"Name: {name}\nEmail: {email}\nRole: {role}\nMessage:\n{message}"
        mail.send(msg)
        return jsonify({"success": True, "message": "Message sent successfully!"})
    except Exception as e:
        current_app.logger.error(f"Failed to send contact notification: {e}")
        return jsonify({"success": False, "message": "Message could not be sent. Please try again."}), 503


@bp.route('/ai_insight/<int:student_id>', methods=['GET'])
@login_required
def ai_insight(student_id):
    from app import db, Student, TestRecord, gemini_client, genai_types, get_ai_service_config
    
    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    student = Student.query.get_or_404(student_id)
    # verify ownership: student's course user_id must match current_user.id
    if str(student.course.user_id) != str(current_user.id):
        return jsonify({"error": "Unauthorized"}), 403

    # Check credit balance
    if current_user.ai_credits is None or current_user.ai_credits <= 0:
        return jsonify({
            "error": "You have used all your AI credits. Please upgrade your plan to continue using AI student insights."
        }), 402

    # Fetch last 5 test scores for this student
    records = TestRecord.query.filter_by(student_id=student_id).order_by(TestRecord.test_date.desc()).limit(5).all()

    if not records:
        return jsonify({"error": f"No test records found for student {student.name}. Add a test record first."}), 404

    # Format data for prompt
    marks_summary = []
    for r in reversed(records): # Reverse to be chronological for AI
        marks_summary.append(f"- {r.test_date} ({r.topic_name}): {r.marks_obtained}/{r.total_marks}")
    
    marks_text = "\n".join(marks_summary)
    
    prompt = (
        f"Analyze these test marks for student {student.name}. "
        f"Identify the overall performance trend and give ONE concise, actionable teaching suggestion.\n\n"
        f"Recent Marks:\n{marks_text}"
    )

    try:
        model_name, temp = get_ai_service_config(current_user)
        response = gemini_client.models.generate_content(
            model=model_name or 'gemini-3.0-flash',
            contents=prompt,
            config=genai_types.GenerateContentConfig(temperature=temp or 0.4)
        )
        insight_text = response.text.strip()
        
        # Deduct 1 credit on success
        current_user.ai_credits = max(0, (current_user.ai_credits or 0) - 1)
        safe_commit()  # best-effort credit deduction; don't block insight delivery
        
        return jsonify({"insight": insight_text})
    except Exception as e:
        current_app.logger.error(f"Gemini error in ai_insight: {e}")
        return jsonify({"error": "Failed to generate insight. Please try again."}), 500


