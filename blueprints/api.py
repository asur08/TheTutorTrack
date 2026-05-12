"""
API blueprint: General purpose API endpoints (tickets, platform assistant, health checks).
"""
from flask import (
    Blueprint, request, jsonify, current_app
)
from flask_login import login_required, current_user
import datetime

bp = Blueprint('api', __name__)

@bp.route('/api/students', methods=['GET'])
@login_required
def get_students_api():
    from app import StudentProfile
    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403
    # Logic for fetching students for a teacher... (extracted from app.py)
    return jsonify({"students": []})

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
    db.session.commit()
    return jsonify({"success": True, "message": "Ticket submitted successfully."})

@bp.route('/api/platform-assistant/query', methods=['POST'])
@login_required
def assistant_query():
    from app import gemini_client, get_ai_service_config
    import google.genai.types as genai_types

    if not gemini_client:
        return jsonify({"error": "AI not configured"}), 500

    data = request.get_json() or {}
    query = data.get('query')
    if not query:
        return jsonify({"error": "Missing query"}), 400

    system_prompt = """
    You are the TutorTrack AI Assistant, a helpful and professional AI dedicated to supporting users on the TutorTrack AI platform.
    Your goal is to provide guidance on using the platform's features, such as scheduling classes, tracking syllabus progress, managing fees, and using AI-generated reports.

    Platform Overview:
    - Teachers: Manage classes, batches, attendance, and fees.
    - Students: View schedules, take quizzes, and track performance.
    - Parents: Monitor child's progress and handle fee payments.
    - AI Features: Automated monthly reports, quiz generation, and personalized learning insights.

    Tone: Professional, supportive, and concise.
    Constraint: If you are unsure or it's a technical issue beyond platform usage, suggest submitting a support ticket via the 'Support Hub'.
    """

    try:
        model_name, temp = get_ai_service_config(current_user)
        response = gemini_client.models.generate_content(
            model=model_name or 'gemini-2.0-flash',
            contents=query,
            config=genai_types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=temp or 0.4,
                max_output_tokens=500
            )
        )
        return jsonify({"success": True, "response": response.text.strip()})
    except Exception as e:
        current_app.logger.error(f"AI Assistant Error: {e}")
        return jsonify({"error": "Assistant is currently resting. Please try again later."}), 503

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
    import os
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

