"""Institute dashboard route."""

import datetime
from flask import render_template, redirect, url_for
from flask_login import login_required, current_user

from app.extensions import db
from app.models import Institute, InstituteTeacher, StudentProfile, Attendance, FeeLedger, CourseClass, Batch
from app.decorators import institute_admin_required
from . import bp


@bp.route('/dashboard')
@login_required
@institute_admin_required
def dashboard():
    inst_id = current_user.primary_institute_id
    institute = db.session.get(Institute, inst_id)

    # 1. Teachers Count
    teacher_count = InstituteTeacher.query.filter_by(institute_id=inst_id, is_active=True).count()

    # 2. Students Count
    student_count = StudentProfile.query.filter_by(institute_id=inst_id).count()

    # 3. Attendance %
    attendance_records = Attendance.query.filter_by(institute_id=inst_id).all()
    total_att = len(attendance_records)
    present_att = sum(1 for a in attendance_records if a.is_present)
    attendance_pct = round((present_att / total_att) * 100) if total_att > 0 else 0

    # 4. Fee Collection Metrics
    paid_fees = db.session.query(db.func.sum(FeeLedger.amount_due)).filter_by(
        institute_id=inst_id, status='confirmed'
    ).scalar() or 0
    
    unpaid_fees = db.session.query(db.func.sum(FeeLedger.amount_due)).filter_by(
        institute_id=inst_id, status='unpaid'
    ).scalar() or 0

    awaiting_verification = db.session.query(db.func.sum(FeeLedger.amount_due)).filter_by(
        institute_id=inst_id, status='claimed_paid'
    ).scalar() or 0

    total_fees = paid_fees + unpaid_fees + awaiting_verification
    collection_pct = round((paid_fees / total_fees) * 100) if total_fees > 0 else 0

    # Summary metrics dictionary for rendering
    metrics = {
        'teacher_count': teacher_count,
        'student_count': student_count,
        'attendance_pct': attendance_pct,
        'paid_fees': f"₹{paid_fees:,}",
        'unpaid_fees': f"₹{unpaid_fees:,}",
        'awaiting_verification': f"₹{awaiting_verification:,}",
        'collection_pct': collection_pct,
    }

    # Fetch recent activities or basic breakdown across courses
    courses = CourseClass.query.filter_by(institute_id=inst_id).all()
    course_stats = []
    for c in courses:
        s_count = StudentProfile.query.filter(StudentProfile.batch_id.in_([b.id for b in c.batches])).count() if c.batches else 0
        course_stats.append({
            'course': c,
            'student_count': s_count,
            'batches_count': len(c.batches)
        })

    return render_template(
        'institute/dashboard.html',
        institute=institute,
        metrics=metrics,
        course_stats=course_stats
    )
