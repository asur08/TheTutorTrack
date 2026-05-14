from flask import Blueprint, redirect, url_for, current_app
from flask_login import login_user
from app.models import User
import os

bp = Blueprint('testing', __name__)

@bp.route('/testing/login-as-teacher')
def login_as_teacher():
    if not current_app.config.get('TESTING') and os.environ.get('APP_ENV') != 'testing':
        return "Not allowed", 403
        
    user = User.query.filter_by(role='teacher').first()
    if user:
        login_user(user)
        return redirect(url_for('dashboard'))
    return "Teacher not found", 404

@bp.route('/testing/login-as-admin')
def login_as_admin():
    if not current_app.config.get('TESTING') and os.environ.get('APP_ENV') != 'testing':
        return "Not allowed", 403
        
    user = User.query.filter_by(is_superadmin=True).first()
    if user:
        login_user(user)
        return redirect(url_for('dashboard'))
    return "Admin not found", 404

@bp.route('/testing/login-as-student')
def login_as_student():
    from flask import session, current_app
    from app.models import StudentProfile
    
    if not current_app.config.get('TESTING') and os.environ.get('APP_ENV') != 'testing':
        return "Not allowed", 403
        
    user = User.query.filter_by(role='student').first()
    if user:
        login_user(user)
        # Ensure student session variables are set
        sp_count = StudentProfile.query.count()
        table_name = StudentProfile.__table__.name
        sp = StudentProfile.query.filter_by(parent_id=user.id).first()
        if sp:
            session['student_profile_id'] = sp.id
            session['student_profile_name'] = sp.name
        else:
            pass
        return redirect(url_for('student.student_dashboard'))
    
    current_app.logger.error("No student user found for testing login")
    return "Student not found", 404
