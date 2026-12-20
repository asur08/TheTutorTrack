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
    # Summed by the database instead of loading every score and its exam
    # one by one (audit point 14).
    total_scores_count = db.session.query(db.func.count(Score.id)).filter(
        Score.institute_id == inst_id
    ).scalar() or 0
    total_pct = db.session.query(
        db.func.sum(Score.marks_obtained * 100.0 / Exam.total_marks)
    ).select_from(Score).join(Exam, Score.exam_id == Exam.id).filter(
        Score.institute_id == inst_id, Exam.total_marks > 0
    ).scalar() or 0
    avg_score_pct = round(total_pct / total_scores_count) if total_scores_count > 0 else 0

    # 2. Homework completion rate
    total_hw = db.session.query(HomeworkStatus).join(Homework).filter(
        Homework.institute_id == inst_id
    ).count()
    completed_hw = db.session.query(HomeworkStatus).join(Homework).filter(
        Homework.institute_id == inst_id,
        HomeworkStatus.is_completed
    ).count()
    hw_completion_pct = round((completed_hw / total_hw) * 100) if total_hw > 0 else 0

    # 3. Attendance rate
    total_att, present_att = db.session.query(
        db.func.count(Attendance.id),
        db.func.count(Attendance.id).filter(Attendance.is_present.is_(True)),
    ).filter(Attendance.institute_id == inst_id).one()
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
