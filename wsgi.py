"""
TutorTrack AI - Application Entry Point (Modularized)

This file serves as the facade for the application. It initializes the Flask app 
via the factory pattern and re-exports core extensions and models to maintain 
compatibility with existing blueprint lazy imports.
"""

import os
from dotenv import load_dotenv

# Load environment variables early
load_dotenv()

# --- Facade / Re-exports for Blueprints ---
# This allows 'from app import db, User' to work in blueprints.
from app.extensions import (
    db, migrate, csrf, limiter, mail, login_manager, oauth, 
    gemini_client, supabase_client
)
from app.models import (
    User, TeacherCode, Plan, CourseClass, Enrollment, Batch,
    ClassSchedule, DashboardBatch, Student, StudentProfile,
    StudentRoster, StudentPost, Badge, StudentBadge,
    MasterSyllabus, Topic, SyllabusTopic, CurriculumMaster,
    TestRecord, TestScore, Exam, ExamSection, Score, Quiz,
    QuizAttempt, Homework, HomeworkStatus, ClassSession,
    Attendance, FeeLedger, SupportTicket, MigrationLog,
    StudyResource, study_resource_assignments
)
from app.utils import (
    is_safe_url, send_smart_email, generate_upi_link,
    generate_qr_url, get_ai_service_config, _generate_family_code,
    parse_ist, to_utc, to_ist
)
from ncert_data import NCERT_MATH_SYLLABUS, NCERT_SCIENCE_SYLLABUS

# Constants required by various routes
GEMINI_PROMPT_MAX_CHARS = int(os.environ.get('GEMINI_PROMPT_MAX_CHARS', '20000'))
ALLOWED_UPLOAD_EXTENSIONS = {'.pdf', '.doc', '.docx', '.ppt', '.pptx',
                             '.xls', '.xlsx', '.png', '.jpg', '.jpeg',
                             '.gif', '.webp', '.txt', '.csv', '.zip'}
SUPABASE_HOMEWORK_BUCKET = os.environ.get('SUPABASE_HOMEWORK_BUCKET', 'homework-materials')

# --- App Factory Initialization ---
from app import create_app

app = create_app()

if __name__ == '__main__':
    # O3/S18 FIX: When running wsgi.py directly, alias __main__ to 'app'
    # to prevent double-importing and duplicate extension instances.
    import sys as _sys
    _sys.modules['wsgi'] = _sys.modules['__main__']
    
    port = int(os.environ.get('PORT', 5005))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    
    app.run(debug=debug, port=port)
