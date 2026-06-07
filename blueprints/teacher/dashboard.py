"""Teacher dashboard route."""
import datetime

from flask import render_template, redirect, url_for
from flask_login import login_required, current_user

from app import ClassSchedule, FeeLedger, TeacherCode, db, to_ist
from app.services import DataScopingService
from . import bp


@bp.route('/teacher/dashboard')
@login_required
def teacher_dashboard():
    if current_user.role != 'teacher':
        return redirect(url_for('dashboard'))

    # Check approval
    if not bool(current_user.is_approved):
        return render_template('index.html', unapproved_teacher=True)

    courses = DataScopingService.scope_courses(current_user).all()

    # KPIs and stats
    course_stats = {}
    total_students = 0
    total_covered = 0
    total_topics = 0

    for c in courses:
        c_total_topics = len(c.topics)
        c_covered = sum(1 for t in c.topics if t.is_completed)

        total_topics += c_total_topics
        total_covered += c_covered

        s_count = len(c.students)
        total_students += s_count

        course_stats[c.id] = {
            'syllabus_pct': round((c_covered / c_total_topics) * 100) if c_total_topics > 0 else 0,
            'student_count': s_count
        }

    overall_syllabus = round((total_covered / total_topics) * 100) if total_topics > 0 else 0

    # Sessions for this week
    now_ist = to_ist(datetime.datetime.now(datetime.UTC))
    today_ist = now_ist.date()
    start_week = today_ist - datetime.timedelta(days=today_ist.weekday())
    end_week = start_week + datetime.timedelta(days=6)

    start_week_utc = datetime.datetime.combine(start_week, datetime.time.min).replace(tzinfo=datetime.timezone.utc)
    end_week_utc = datetime.datetime.combine(end_week, datetime.time.max).replace(tzinfo=datetime.timezone.utc)

    sessions = ClassSchedule.query.filter(
        db.cast(ClassSchedule.teacher_id, db.String) == str(current_user.id),
        ClassSchedule.start_time >= start_week_utc,
        ClassSchedule.start_time <= end_week_utc
    ).order_by(ClassSchedule.start_time).all()

    this_week_sessions = []
    for s in sessions:
        s_start_ist = to_ist(s.start_time)
        this_week_sessions.append({
            'session': s,
            'batch': s.batch,
            'course': s.batch.course_class,
            'is_today': s_start_ist.date() == today_ist,
            'start_time_ist': s_start_ist
        })

    # Financials
    unpaid_dues = db.session.query(db.func.sum(FeeLedger.amount_due)).filter(
        FeeLedger.class_id.in_([c.id for c in courses]) if courses else False,
        FeeLedger.status == 'unpaid'
    ).scalar() or 0

    pending_fees_count = FeeLedger.query.filter(
        FeeLedger.class_id.in_([c.id for c in courses]) if courses else False,
        FeeLedger.status == 'unpaid'
    ).count()

    # Attendance calculation
    total_present = 0
    total_possible = 0
    for c in courses:
        for batch in c.batches:
            batch_size = len(batch.students)
            for sess in batch.sessions:
                if batch_size > 0 and len(sess.attendance) > 0:
                    total_present += sum(1 for a in sess.attendance if a.is_present)
                    total_possible += batch_size

    overall_attendance = round((total_present / total_possible) * 100) if total_possible > 0 else None

    summary_metrics = {
        'overall_syllabus': overall_syllabus,
        'unpaid_dues': f"₹{unpaid_dues:,}",
        'overall_attendance': f"{overall_attendance}%" if overall_attendance is not None else "0%"
    }


    # Teacher Code
    t_code_obj = TeacherCode.query.filter(
        db.cast(TeacherCode.teacher_id, db.String) == str(current_user.id)
    ).first()
    teacher_code = t_code_obj.code if t_code_obj else "N/A"

    return render_template('index.html',
                           courses=courses,
                           course_stats=course_stats,
                           this_week_sessions=this_week_sessions,
                           summary_metrics=summary_metrics,
                           pending_fees_count=pending_fees_count,
                           teacher_code=teacher_code,
                           unapproved_teacher=False)
