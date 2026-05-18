"""
Student blueprint: dashboard, portal, homework submission, fee payment.

All routes require @login_required or student-profile session.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, session, abort, current_app
)
from flask_login import login_required, current_user
import datetime

from werkzeug.security import generate_password_hash

from app import Attendance, ClassSession, Enrollment, Exam, FeeLedger, Homework, HomeworkStatus, Score, StudentProfile, Topic, db, generate_qr_url, generate_upi_link
bp = Blueprint('student', __name__)

@bp.route('/claim-student', methods=['GET', 'POST'])
def claim_student():
# Local import removed
    if request.method == 'POST':
        fac = request.form.get('family_access_code')
        pin = request.form.get('student_pin')
        c_pin = request.form.get('confirm_pin')
        
        if pin != c_pin:
            flash('PINs do not match.', 'error')
            return render_template('claim_student.html')
            
        profile = StudentProfile.query.filter_by(family_access_code=fac).first()
        print(f"DEBUG CLAIM: fac={fac}, pin={pin}, c_pin={c_pin}, profile={profile}")
        if not profile:
            print("DEBUG CLAIM: profile not found!")
            flash('Invalid Family Access Code.', 'error')
            return render_template('claim_student.html')
            
        from werkzeug.security import check_password_hash
        if profile.student_pin:
            is_match = check_password_hash(profile.student_pin, pin)
            print(f"DEBUG CLAIM: profile.student_pin is set. check_password_hash={is_match}")
            if not is_match:
                flash('Incorrect Student PIN.', 'error')
                return render_template('claim_student.html')
        else:
            profile.student_pin = generate_password_hash(pin)
            
        profile.account_status = 'active'
        if current_user.is_authenticated and current_user.role == 'parent':
            profile.parent_id = current_user.id
            db.session.commit()
            flash('Child linked successfully!', 'success')
            return redirect(url_for('parent.parent_dashboard'))
            
        db.session.commit()
        
        flash('Account activated! You can now log in using your Family Code and PIN.', 'success')
        return redirect(url_for('auth.login'))
        
    return render_template('claim_student.html')

@bp.route('/student-dashboard')
@login_required
def student_dashboard():
# Local import removed
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
    
    if current_user.is_student_linked:
        sp = StudentProfile.query.filter_by(parent_id=current_user.id).first()
        if sp:
            session['student_profile_id'] = sp.id
            session['student_profile_name'] = sp.name
        return redirect(url_for('student.student_home'))
        
    return render_template('student_dashboard.html')

@bp.route('/student-home')
@login_required
def student_home():
# Local import removed
    sp_id = session.get('student_profile_id')
    if not sp_id:
        flash('Please log in as a student.', 'error')
        return redirect(url_for('auth.login'))
    sp = StudentProfile.query.get_or_404(sp_id)
    homework_statuses = (HomeworkStatus.query
                         .join(Homework)
                         .filter(HomeworkStatus.student_id == sp_id)
                         .order_by(Homework.due_date)
                         .all())
    return render_template('student_home.html', student=sp, homework_statuses=homework_statuses)

@bp.route('/student/fees')
@login_required
def student_fees():
# Local import removed
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
    fees = FeeLedger.query.filter(
        db.cast(FeeLedger.student_id, db.String) == str(current_user.id)
    ).order_by(FeeLedger.month_year.desc()).all()
    return render_template('student_fees.html', fees=fees)

@bp.route('/student/claim_paid/<int:ledger_id>', methods=['POST'])
@login_required
def claim_paid(ledger_id):
# Local import removed
    if current_user.role != 'student':
        return "Unauthorized", 403
    record = FeeLedger.query.get_or_404(ledger_id)
    if str(record.student_id) != str(current_user.id):
        return "Unauthorized", 403
    
    # VULN-04 FIX: enforce state machine. A student can only claim payment 
    # if the status is 'unpaid'. This prevents double-claiming or 
    # overwriting a 'confirmed' status.
    if record.status != 'unpaid':
        flash('Only unpaid fees can be claimed as paid.', 'error')
        return redirect(url_for('student.student_fees'))

    record.status = 'claimed_paid'
    db.session.commit()
    flash('Payment claim submitted. Your teacher will verify it shortly.', 'success')
    return redirect(url_for('student.student_fees'))

@bp.route('/student/sample-quiz')
@login_required
def sample_quiz():
    return render_template('sample_quiz.html')

@bp.route('/student-logout')
@login_required
def student_logout():
    session.clear()
    flash('Student portal session ended.', 'info')
    return redirect(url_for('auth.login'))

@bp.route('/student/lessons')
@login_required
def student_lessons():
    sp_id = session.get('student_profile_id')
    if not sp_id:
        return redirect(url_for('student.student_dashboard'))
    sp = StudentProfile.query.get_or_404(sp_id)
    # Get lessons (sessions) for the student's batch
    lessons = ClassSession.query.filter_by(batch_id=sp.batch_id).all()
    return render_template('student_lessons.html', lessons=lessons)

@bp.route('/student/lesson/<int:lesson_id>')
@login_required
def view_lesson(lesson_id):
    sp_id = session.get('student_profile_id')
    if not sp_id:
        return redirect(url_for('student.student_dashboard'))
    lesson = ClassSession.query.get_or_404(lesson_id)
    # Mock steps for the lesson
    steps = [
        {"id": 1, "title": "Introduction", "content": "Welcome to the lesson."},
        {"id": 2, "title": "Core Content", "content": "Here is the main part of the lesson."},
        {"id": 3, "title": "Summary", "content": "In summary, you learned a lot today."}
    ]
    return render_template('student_lesson_view.html', lesson=lesson, steps=steps)

@bp.route('/student/lesson/complete/<int:lesson_id>', methods=['POST'])
@login_required
def complete_lesson(lesson_id):
    sp_id = session.get('student_profile_id')
    if not sp_id:
        return redirect(url_for('student.student_dashboard'))
    lesson = ClassSession.query.get_or_404(lesson_id)
    # Logic to record completion could go here (e.g. updating an Enrollment or a new LessonCompletion model)
    return redirect(url_for('student.lesson_success'))

@bp.route('/student/lesson/success')
@login_required
def lesson_success():
    return render_template('student_lesson_success.html')

@bp.route('/api/student/quest_data')
@login_required
def student_quest_data():
# Local import removed
    # Simplified mock/real data for quest map
    return jsonify({
        "nodes": [
            {"id": 1, "type": "attendance", "status": "completed", "label": "First Class"},
            {"id": 2, "type": "quiz", "status": "active", "label": "Basics Quiz"},
            {"id": 3, "type": "exam", "status": "locked", "label": "Mid-term"}
        ]
    })

@bp.route('/payment/<int:ledger_id>')
def pay_fee(ledger_id):
    from app import db
    if not current_user.is_authenticated:
        return jsonify({"error": "Unauthenticated"}), 401
        
    record = FeeLedger.query.get_or_404(ledger_id)
    
    is_student_owner = str(record.student_id) == str(current_user.id)
    is_teacher_owner = str(record.course.user_id) == str(current_user.id)
    is_parent_of_student = StudentProfile.query.filter_by(
        parent_id=current_user.id, batch_id=record.course.batches[0].id if record.course.batches else -1
    ).first() is not None if current_user.role == 'parent' else False
    
    if not (is_student_owner or is_teacher_owner or is_parent_of_student or current_user.is_superadmin):
        abort(403)
        
    tutor = record.course.tutor
    if not tutor.upi_id:
        return "Payments not configured by the tutor.", 400
        
    upi_link = generate_upi_link(
        tutor.upi_id,
        tutor.display_name or tutor.username,
        record.amount_due,
        f"Fees {record.month_year} {record.student_user.username}"
    )
    qr_url = generate_qr_url(upi_link)
    
    return render_template('payment_page.html', 
                           record=record, 
                           tutor=tutor, 
                           upi_link=upi_link, 
                           qr_url=qr_url)

