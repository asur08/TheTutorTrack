"""Institute analytics routes."""

from flask import render_template
from flask_login import login_required, current_user

from app.extensions import db
from app.models import Institute, Score, Exam, Attendance, Homework, HomeworkStatus
from app.decorators import institute_admin_required
from . import bp


@bp.route('/analytics', methods=['GET'])
@login_required
@institute_admin_required
def analytics():
    inst_id = current_user.primary_institute_id
    institute = db.session.get(Institute, inst_id)

    # 1. Average test performance (aggregate scores)
    scores = Score.query.filter_by(institute_id=inst_id).all()
    avg_score_pct = 0
    total_scores_count = len(scores)
    
    if total_scores_count > 0:
        total_pct = 0
        for s in scores:
            exam = db.session.get(Exam, s.exam_id)
            if exam and exam.total_marks > 0:
                total_pct += (s.marks_obtained / exam.total_marks) * 100
        avg_score_pct = round(total_pct / total_scores_count)

    # 2. Homework completion rate
    total_hw = db.session.query(HomeworkStatus).join(Homework).filter(
        Homework.institute_id == inst_id
    ).count()
    completed_hw = db.session.query(HomeworkStatus).join(Homework).filter(
        Homework.institute_id == inst_id,
        HomeworkStatus.is_completed == True
    ).count()
    hw_completion_pct = round((completed_hw / total_hw) * 100) if total_hw > 0 else 0

    # 3. Attendance rate
    attendance_records = Attendance.query.filter_by(institute_id=inst_id).all()
    total_att = len(attendance_records)
    present_att = sum(1 for a in attendance_records if a.is_present)
    attendance_pct = round((present_att / total_att) * 100) if total_att > 0 else 0

    analytics_metrics = {
        'avg_score_pct': avg_score_pct,
        'hw_completion_pct': hw_completion_pct,
        'attendance_pct': attendance_pct,
        'total_scores_count': total_scores_count,
        'total_hw_count': total_hw,
    }

    # Gather data by subject/course for simple table view
    # Since CourseClass is connected to exams/homework, we can do some basic groupings or expose data arrays
    return render_template(
        'institute/analytics.html',
        institute=institute,
        metrics=analytics_metrics
    )
