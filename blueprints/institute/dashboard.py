"""Institute dashboard route."""

from flask import render_template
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
    # Counted by the database, not by loading every row (audit point 14).
    total_att, present_att = db.session.query(
        db.func.count(Attendance.id),
        db.func.count(Attendance.id).filter(Attendance.is_present.is_(True)),
    ).filter(Attendance.institute_id == inst_id).one()
    attendance_pct = round((present_att / total_att) * 100) if total_att > 0 else 0

    # 4. Fee Collection Metrics
    fee_sums = dict(
        db.session.query(FeeLedger.status, db.func.sum(FeeLedger.amount_due))
        .filter(FeeLedger.institute_id == inst_id,
                FeeLedger.status.in_(('confirmed', 'unpaid', 'claimed_paid')))
        .group_by(FeeLedger.status)
        .all()
    )
    paid_fees = fee_sums.get('confirmed') or 0
    unpaid_fees = fee_sums.get('unpaid') or 0
    awaiting_verification = fee_sums.get('claimed_paid') or 0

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
    course_ids = [c.id for c in courses]
    students_by_course = {}
    batches_by_course = {}
    if course_ids:
        students_by_course = dict(
            db.session.query(Batch.course_class_id, db.func.count(StudentProfile.id))
            .join(StudentProfile, StudentProfile.batch_id == Batch.id)
            .filter(Batch.course_class_id.in_(course_ids))
            .group_by(Batch.course_class_id)
            .all()
        )
        batches_by_course = dict(
            db.session.query(Batch.course_class_id, db.func.count(Batch.id))
            .filter(Batch.course_class_id.in_(course_ids))
            .group_by(Batch.course_class_id)
            .all()
        )
    course_stats = [
        {
            'course': c,
            'student_count': students_by_course.get(c.id, 0),
            'batches_count': batches_by_course.get(c.id, 0),
        }
        for c in courses
    ]

    return render_template(
        'institute/dashboard.html',
        institute=institute,
        metrics=metrics,
        course_stats=course_stats
    )
