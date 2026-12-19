from flask import Blueprint, redirect, url_for, current_app, session, request
from flask_login import login_user
from app.models import User, CourseClass, Batch, StudentProfile, ClassSession
from app.extensions import db
from werkzeug.security import generate_password_hash
import os
import datetime

bp = Blueprint('testing', __name__)

def _ensure_default_teacher_and_batch():
    # Ensure a teacher exists
    teacher = User.query.filter_by(username='teacher_demo@example.com').first()
    if not teacher:
        try:
            teacher = User(
                username='teacher_demo@example.com',
                password_hash=generate_password_hash('password123', method='pbkdf2:sha256'),
                role='teacher',
                is_verified=True,
                is_approved=True,
                ai_credits=100,
                has_completed_onboarding=True,
                has_completed_profile_onboarding=True,
                plan_type='enterprise'
            )
            db.session.add(teacher)
            db.session.commit()
        except Exception:
            db.session.rollback()
            teacher = User.query.filter_by(username='teacher_demo@example.com').first()

    # Ensure role and onboarding status are active
    if teacher:
        teacher.role = 'teacher'
        teacher.is_verified = True
        teacher.is_approved = True
        teacher.has_completed_profile_onboarding = True
        teacher.plan_type = 'enterprise'
        db.session.commit()

    # Ensure a course exists for the teacher
    course = CourseClass.query.filter_by(user_id=teacher.id).first()
    if not course:
        try:
            course = CourseClass(
                grade_level=12,
                subject='Mathematics',
                user_id=teacher.id
            )
            db.session.add(course)
            db.session.commit()
        except Exception:
            db.session.rollback()
            course = CourseClass.query.filter_by(user_id=teacher.id).first()

    # Ensure a batch exists for the course
    batch = Batch.query.filter_by(course_class_id=course.id).first()
    if not batch:
        try:
            batch = Batch(
                name="Class 12 Math Alpha",
                course_class_id=course.id
            )
            db.session.add(batch)
            db.session.commit()
        except Exception:
            db.session.rollback()
            batch = Batch.query.filter_by(course_class_id=course.id).first()

    # Ensure student profile exists
    sp = StudentProfile.query.filter_by(family_access_code="DEMO-FAM9").first()
    if not sp:
        try:
            sp = StudentProfile(
                name="Demo Student",
                age=17,
                batch_id=batch.id,
                family_access_code="DEMO-FAM9",
                student_pin=generate_password_hash("1234", method="pbkdf2:sha256"),
                account_status="active"
            )
            db.session.add(sp)
            db.session.commit()
        except Exception:
            db.session.rollback()
    else:
        if sp.batch_id != batch.id:
            try:
                sp.batch_id = batch.id
                db.session.commit()
            except Exception:
                db.session.rollback()

    # Ensure a lesson (ClassSession) exists for the batch with ID 1
    lesson = ClassSession.query.filter_by(id=1).first()
    if not lesson:
        try:
            lesson = ClassSession(
                id=1,
                batch_id=batch.id,
                label='Intro to Physics',
                date=datetime.date.today(),
                portion_notes='Basic concepts of motion and force.'
            )
            db.session.add(lesson)
            db.session.commit()
        except Exception:
            db.session.rollback()
            lesson = ClassSession(
                batch_id=batch.id,
                label='Intro to Physics',
                date=datetime.date.today(),
                portion_notes='Basic concepts of motion and force.'
            )
            db.session.add(lesson)
            db.session.commit()
    else:
        # If it exists, ensure its batch_id is updated to match our batch
        if lesson.batch_id != batch.id:
            try:
                lesson.batch_id = batch.id
                db.session.commit()
            except Exception:
                db.session.rollback()

    return teacher, batch

@bp.route('/testing/login-as-teacher')
def login_as_teacher():
    if not current_app.config.get('TESTING') and os.environ.get('APP_ENV') != 'testing':
        return "Not allowed", 403

    teacher, _ = _ensure_default_teacher_and_batch()
    login_user(teacher)
    return redirect(url_for('dashboard'))

@bp.route('/testing/login-as-admin')
def login_as_admin():
    if not current_app.config.get('TESTING') and os.environ.get('APP_ENV') != 'testing':
        return "Not allowed", 403

    user = User.query.filter_by(username='admin_demo@example.com').first()
    if not user:
        try:
            user = User(
                username='admin_demo@example.com',
                password_hash=generate_password_hash('password123', method='pbkdf2:sha256'),
                role='admin',
                is_superadmin=True,
                is_verified=True,
                is_approved=True,
                has_completed_onboarding=True
            )
            db.session.add(user)
            db.session.commit()
        except Exception:
            db.session.rollback()
            user = User.query.filter_by(username='admin_demo@example.com').first()

    # Force correct admin role and superadmin permissions
    if user:
        user.role = 'admin'
        user.is_superadmin = True
        user.is_verified = True
        user.is_approved = True
        db.session.commit()

    login_user(user)
    return redirect(url_for('dashboard'))

@bp.route('/testing/login-as-student')
def login_as_student():
    if not current_app.config.get('TESTING') and os.environ.get('APP_ENV') != 'testing':
        return "Not allowed", 403

    teacher, batch = _ensure_default_teacher_and_batch()
    user = User.query.filter_by(username='student_demo@example.com').first()

    unlinked = request.args.get('unlinked') == 'true'

    if not user:
        try:
            from app.helpers import _generate_student_code
            user = User(
                username='student_demo@example.com',
                password_hash=generate_password_hash('password123', method='pbkdf2:sha256'),
                role='student',
                is_verified=True,
                is_approved=True,
                linked_teacher_id=None if unlinked else teacher.id,
                linked_batch_id=None if unlinked else batch.id,
                student_code=_generate_student_code(),
                has_completed_onboarding=True
            )
            db.session.add(user)
            db.session.commit()
        except Exception:
            db.session.rollback()
            user = User.query.filter_by(username='student_demo@example.com').first()

    if user:
        user.role = 'student'
        user.is_verified = True
        user.is_approved = True
        # Pass the DPDP age gate (blueprints/student.py) as a consenting adult,
        # so the backdoor lands on student-home instead of /student-onboarding.
        user.has_completed_profile_onboarding = True
        user.consent_granted = True
        if user.age is None:
            user.age = 18
        if unlinked:
            user.linked_teacher_id = None
            user.linked_batch_id = None
        else:
            user.linked_teacher_id = teacher.id
            user.linked_batch_id = batch.id
        if not user.student_code:
            from app.helpers import _generate_student_code
            user.student_code = _generate_student_code()
        db.session.commit()

    login_user(user)

    if unlinked:
        return redirect(url_for('student.student_dashboard'))

    # Ensure student profile exists
    sp = StudentProfile.query.filter_by(family_access_code="DEMO-FAM9").first()
    if sp:
        sp.parent_id = user.id
        sp.batch_id = batch.id
        db.session.commit()
    else:
        try:
            sp = StudentProfile(
                name="Demo Student",
                age=17,
                batch_id=batch.id,
                parent_id=user.id,
                family_access_code="DEMO-FAM9",
                student_pin=generate_password_hash("1234", method="pbkdf2:sha256"),
                account_status="active"
            )
            db.session.add(sp)
            db.session.commit()
        except Exception:
            db.session.rollback()
            sp = StudentProfile.query.filter_by(parent_id=user.id).first()

    if sp:
        session['student_profile_id'] = sp.id
        session['student_profile_name'] = sp.name
    return redirect(url_for('student.student_dashboard'))

@bp.route('/testing/login-as-parent')
def login_as_parent():
    if not current_app.config.get('TESTING') and os.environ.get('APP_ENV') != 'testing':
        return "Not allowed", 403

    _ensure_default_teacher_and_batch()
    user = User.query.filter_by(username='parent_demo@example.com').first()
    if not user:
        try:
            user = User(
                username='parent_demo@example.com',
                password_hash=generate_password_hash('password123', method='pbkdf2:sha256'),
                role='parent',
                is_verified=True,
                is_approved=True,
                has_completed_onboarding=True
            )
            db.session.add(user)
            db.session.commit()
        except Exception:
            db.session.rollback()
            user = User.query.filter_by(username='parent_demo@example.com').first()

    if user:
        user.role = 'parent'
        user.is_verified = True
        user.is_approved = True
        db.session.commit()

    login_user(user)
    return redirect(url_for('dashboard'))
