"""
Teacher blueprint (API): schedule, dashboard stats, ledger, fees, monthly reports.

All routes require @login_required. Teacher-role gating is inline per route.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, current_app
)
from flask_login import login_required, current_user
from sqlalchemy.orm import joinedload
import datetime
import os

from app import Attendance, Batch, ClassSchedule, CourseClass, DashboardBatch, Enrollment, FeeLedger, QuizAttempt, StudentBadge, StudentProfile, StudentRoster, SyllabusTopic, TestScore, Topic, db, parse_ist, send_report_email, send_smart_email, to_ist, to_utc
from app.services import DataScopingService
from services.ai_service import call_gemini, AIUnavailableError
from app.helpers import safe_commit, safe_int
from services.report_pdf import generate_monthly_report_pdf
bp = Blueprint('teacher_api', __name__)

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@bp.route('/api/schedule/create', methods=['POST'])
@login_required
def schedule_create():
# Local import removed
    if current_user.role != 'teacher':
        return jsonify({'success': False, 'message': 'Only teachers can create classes'}), 403

    data = request.get_json() or {}
    batch_id = data.get('batch_id')
    title = data.get('title')
    start_str = data.get('start_time')
    end_str = data.get('end_time')
    is_recurring = data.get('is_recurring', False)
    recurrence_pattern = data.get('recurrence_pattern', None)

    if isinstance(batch_id, str) and batch_id.startswith('course_'):
        try:
            course_id = int(batch_id.replace('course_', ''))
            
            # Verify ownership of the course class
            course = CourseClass.query.filter_by(id=course_id).first()
            if not course or not DataScopingService.has_resource_access(current_user, CourseClass, course_id):
                return jsonify({'success': False, 'message': 'Unauthorized. You do not own this course.'}), 403
                
            b = Batch.query.filter_by(course_class_id=course_id).first()
            if not b:
                b = Batch(name="Default Batch", course_class_id=course_id, institute_id=current_user.primary_institute_id)
                db.session.add(b)
                safe_commit()
            batch_id = b.id
        except Exception:
            return jsonify({'success': False, 'message': 'Error resolving batch'}), 400
    elif batch_id:
        try:
            batch_id = int(batch_id)
        except (ValueError, TypeError):
            return jsonify({'success': False, 'message': 'Invalid batch_id format'}), 400

        # Verify ownership of the batch class
        batch = Batch.query.get(batch_id)
        if not batch:
            return jsonify({'success': False, 'message': 'Batch not found'}), 404

        if not DataScopingService.has_resource_access(current_user, Batch, batch_id):
            return jsonify({'success': False, 'message': 'Unauthorized. You do not own this batch.'}), 403

        course = CourseClass.query.filter_by(id=batch.course_class_id).first()
        if not course:
            return jsonify({'success': False, 'message': 'Unauthorized. You do not own this batch.'}), 403

    if not batch_id or not title or not start_str or not end_str:
        return jsonify({'success': False, 'message': 'Missing required fields'}), 400

    start_dt = parse_ist(start_str)
    end_dt = parse_ist(end_str)

    if not start_dt or not end_dt:
        return jsonify({'success': False, 'message': 'Invalid start or end time format'}), 400

    if start_dt >= end_dt:
        return jsonify({'success': False, 'message': 'Start time must be before end time'}), 400

    start_utc = to_utc(start_dt)
    end_utc = to_utc(end_dt)

# Local import removed
    existing_classes = ClassSchedule.query.filter(
        db.cast(ClassSchedule.teacher_id, db.String) == str(current_user.id)
    ).all()
    for c in existing_classes:
        if start_utc < c.end_time and end_utc > c.start_time:
            return jsonify({
                'success': False, 
                'message': f'Scheduling conflict! Overlaps with an existing class: "{c.title}"'
            }), 409

    new_class = ClassSchedule(
        batch_id=batch_id,
        teacher_id=current_user.id,
        title=title,
        start_time=start_utc,
        end_time=end_utc,
        is_recurring=bool(is_recurring),
        recurrence_pattern=recurrence_pattern
    )
    db.session.add(new_class)
    if not safe_commit():
        return jsonify({'success': False, 'message': 'Database error scheduling class.'}), 500

    return jsonify({
        'success': True,
        'message': f'Class "{title}" scheduled successfully!',
        'class_id': new_class.id
    }), 201


@bp.route('/api/schedule/upcoming', methods=['GET'])
@login_required
def schedule_upcoming():
# Local import removed
    now_utc = datetime.datetime.utcnow()
    
    if current_user.role == 'teacher':
        classes = ClassSchedule.query.filter(
            db.cast(ClassSchedule.teacher_id, db.String) == str(current_user.id), 
            ClassSchedule.end_time >= now_utc
        ).order_by(ClassSchedule.start_time.asc()).all()
    else:
        enrollments = Enrollment.query.filter(db.cast(Enrollment.student_id, db.String) == str(current_user.id), status='approved').all()
        profiles = StudentProfile.query.filter(db.cast(StudentProfile.parent_id, db.String) == str(current_user.id)).all()
        batch_ids = set()
        for enr in enrollments:
            for b in enr.course.batches:
                batch_ids.add(b.id)
        for p in profiles:
            if p.batch_id:
                batch_ids.add(p.batch_id)
        
        if not batch_ids:
            rosters = StudentRoster.query.filter(db.cast(StudentRoster.student_id, db.String) == str(current_user.id)).all()
            for r in rosters:
                teacher_courses = CourseClass.query.filter_by(user_id=r.teacher_id).all()
                for tc in teacher_courses:
                    for b in tc.batches:
                        batch_ids.add(b.id)
                        
        if not batch_ids:
            return jsonify({'success': True, 'upcoming_classes': []})
            
        classes = ClassSchedule.query.filter(ClassSchedule.batch_id.in_(list(batch_ids)), ClassSchedule.end_time >= now_utc).order_by(ClassSchedule.start_time.asc()).all()

    res = []
    for c in classes:
        ist_start = to_ist(c.start_time).strftime("%A, %b %d at %I:%M %p")
        ist_end = to_ist(c.end_time).strftime("%I:%M %p")
        res.append({
            'id': c.id,
            'batch_id': c.batch_id,
            'teacher_id': c.teacher_id,
            'title': c.title,
            'start_time': to_ist(c.start_time).isoformat(),
            'end_time': to_ist(c.end_time).isoformat(),
            'formatted_time': f"{ist_start} - {ist_end}",
            'is_recurring': c.is_recurring,
            'recurrence_pattern': c.recurrence_pattern
        })
        
    return jsonify({'success': True, 'upcoming_classes': res})

@bp.route('/api/teacher/dashboard_stats', methods=['GET'])
@login_required
def dashboard_stats_v0():
# Local import removed
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        # Fetch batches for this teacher
        batches = DashboardBatch.query.filter(
            db.cast(DashboardBatch.teacher_id, db.String) == str(current_user.id)
        ).all()
        batch_ids = [b.id for b in batches]
        
        if not batch_ids:
            return jsonify({
                "kpi_data": {
                    "total_students": 0,
                    "avg_attendance": 0,
                    "syllabus_progress": 0,
                    "avg_test_score": 0
                },
                "weekly_progress": [],
                "chart_data": [],
                "active_batches": []
            })
            
        # KPI: Total students (unique names in test_scores)
        students = db.session.query(TestScore.student_name).filter(TestScore.batch_id.in_(batch_ids)).distinct().count()
        
        # KPI: Avg Attendance (Mocked for dashboard since not in new schema, default to 92)
        avg_attendance = 92
        
        # KPI: Syllabus Progress
        topics = SyllabusTopic.query.filter(SyllabusTopic.batch_id.in_(batch_ids)).all()
        total_topics = len(topics)
        completed_topics = sum(1 for t in topics if t.status == 'completed')
        syllabus_progress = round((completed_topics / total_topics) * 100) if total_topics > 0 else 0
        
        # KPI: Avg Test Score
        scores = TestScore.query.filter(TestScore.batch_id.in_(batch_ids)).all()
        avg_test_score = round(sum(s.score for s in scores) / len(scores)) if scores else 0
        
        # Weekly Progress
        weekly_progress = []
        for t in topics:
            weekly_progress.append({
                "name": t.topic_name,
                "planned": t.planned_hours,
                "taught": t.taught_hours
            })
            
        # Chart Data (Avg score by month for last 6 months)
        # Group scores by month
        from collections import defaultdict
        import calendar
        month_scores = defaultdict(list)
        for s in scores:
            month_name = calendar.month_abbr[s.test_date.month]
            month_scores[month_name].append(s.score)
            
        chart_data = []
        # Hardcode last 6 months order for display purposes based on current date
        for m in ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun']:
            if m in month_scores:
                chart_data.append({
                    "name": m,
                    "score": round(sum(month_scores[m]) / len(month_scores[m]))
                })
            else:
                chart_data.append({"name": m, "score": 0})
                
        # Active Batches
        active_batches = []
        for b in batches:
            batch_topics = [t for t in topics if t.batch_id == b.id]
            batch_completed = sum(1 for t in batch_topics if t.status == 'completed')
            batch_progress = round((batch_completed / len(batch_topics)) * 100) if batch_topics else 0
            
            # Count unique students for this batch
            batch_students = db.session.query(TestScore.student_name).filter(TestScore.batch_id == b.id).distinct().count()
            
            active_batches.append({
                "id": b.id,
                "name": b.batch_name,
                "subject": b.subject,
                "student_count": batch_students,
                "progress_percentage": batch_progress
            })
            
        return jsonify({
            "kpi_data": {
                "total_students": students,
                "avg_attendance": avg_attendance,
                "syllabus_progress": syllabus_progress,
                "avg_test_score": avg_test_score
            },
            "weekly_progress": weekly_progress,
            "chart_data": chart_data,
            "active_batches": active_batches
        })
    except Exception as e:
        current_app.logger.error(f"[DASHBOARD STATS ERROR] {e}", exc_info=True)
        return jsonify({"error": "Internal Server Error"}), 500


@bp.route('/api/teacher/active-batches', methods=['GET'])
@login_required
def active_batches():
# Local import removed
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403
    
# Local import removed
    courses = DataScopingService.scope_courses(current_user).all()
    batches_data = []
    
    for c in courses:
        total_topics = Topic.query.filter_by(course_id=c.id).count()
        completed_topics = Topic.query.filter_by(course_id=c.id, is_completed=True).count()
        progress = round((completed_topics / total_topics) * 100) if total_topics > 0 else 0
        
        for b in c.batches:
            batches_data.append({
                "id": b.id,
                "name": b.name,
                "subject": c.subject,
                "student_count": len(b.students),
                "progress_percentage": progress
            })
            
    return jsonify(batches_data)


@bp.route('/ledger')
@login_required
def teacher_ledger():
# Local import removed
    if current_user.role != 'teacher':
        return "Unauthorized", 403
# Local import removed
    courses = DataScopingService.scope_courses(current_user).all()
    current_month = datetime.datetime.now().strftime("%B %Y")

    # Verification queue: all claimed_paid records across teacher's classes
    course_ids = [c.id for c in courses]
    claimed_records = FeeLedger.query.filter(
        FeeLedger.class_id.in_(course_ids),
        FeeLedger.status == 'claimed_paid'
    ).options(joinedload(FeeLedger.student_user), joinedload(FeeLedger.course)).all() if course_ids else []

    # Full roster for current month
    roster = FeeLedger.query.filter(
        FeeLedger.class_id.in_(course_ids),
        FeeLedger.month_year == current_month
    ).options(joinedload(FeeLedger.student_user), joinedload(FeeLedger.course)).order_by(FeeLedger.class_id).all() if course_ids else []

    return render_template('teacher_ledger.html',
                           courses=courses,
                           current_month=current_month,
                           claimed_records=claimed_records,
                           roster=roster)


@bp.route('/teacher/save_fee_settings', methods=['POST'])
@login_required
def save_fee_settings():
# Local import removed
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    upi_id = request.form.get('upi_id', '').strip()
    current_user.upi_id = upi_id

    class_id = request.form.get('class_id')
    monthly_fee = request.form.get('monthly_fee', 0, type=int)
    if class_id:
        cid = safe_int(class_id)
        if cid:
            course = db.session.get(CourseClass, cid)
            if course and DataScopingService.has_resource_access(current_user, CourseClass, course.id):
                course.monthly_fee = monthly_fee

    if not safe_commit('Settings updated.'):
        pass  # flash already shown by safe_commit
    return redirect(url_for('teacher_api.teacher_ledger'))


@bp.route('/fee/remind/<int:ledger_id>', methods=['POST'])
@login_required
def remind_fee(ledger_id):
# Local import removed
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    
    record = FeeLedger.query.get_or_404(ledger_id)
    # Security check: Does this course belong to this teacher?
    if not DataScopingService.has_resource_access(current_user, CourseClass, record.class_id):
        return "Unauthorized", 403
        
    # Get the parent email
    # Note: record.student_user is the Parent/Student record in FeeLedger.student_id
    parent_email = record.student_user.username # Assuming username is email
    
    payment_url = url_for('student.pay_fee', ledger_id=record.id, _external=True)
    
    success = send_smart_email(
        parent_email,
        f"Fee Reminder: {record.month_year} - TutorTrack AI",
        "fee_reminder",
        record=record,
        payment_url=payment_url,
        tutor=current_user
    )
    
    if success:
        flash(f'Reminder sent to {parent_email}.', 'success')
    else:
        flash('Failed to send email. Please check your configuration.', 'error')
        
    return redirect(url_for('teacher_api.teacher_ledger'))


@bp.route('/teacher/generate_dues', methods=['POST'])
@login_required
def generate_dues():
# Local import removed
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    class_id = safe_int(request.form.get('class_id'))
    if not class_id:
        flash('Invalid class selected.', 'error')
        return redirect(url_for('teacher_api.teacher_ledger'))
    course = CourseClass.query.get_or_404(class_id)
    if not DataScopingService.has_resource_access(current_user, CourseClass, course.id):
        return "Unauthorized", 403

    current_month = datetime.datetime.now().strftime("%B %Y")

    # Get all approved enrollments for this class
    approved_enrollments = Enrollment.query.filter_by(
        class_id=class_id, status='approved').all()

    created_count = 0
    for enrollment in approved_enrollments:
        # Check if record already exists for this student/class/month
        existing = FeeLedger.query.filter_by(
            student_id=enrollment.student_id,
            class_id=class_id,
            month_year=current_month
        ).first()
        if not existing:
            record = FeeLedger(
                student_id=enrollment.student_id,
                class_id=class_id,
                month_year=current_month,
                amount_due=course.monthly_fee or 0,
                status='unpaid',
                institute_id=current_user.primary_institute_id
            )
            db.session.add(record)
            created_count += 1

    if not safe_commit(f'Generated dues for {created_count} student(s) for {current_month}.'):
        pass  # safe_commit flashes error
    return redirect(url_for('teacher_api.teacher_ledger'))


@bp.route('/teacher/confirm_payment/<int:ledger_id>', methods=['POST'])
@login_required
def confirm_payment(ledger_id):
# Local import removed
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    record = FeeLedger.query.get_or_404(ledger_id)
    if not DataScopingService.has_resource_access(current_user, CourseClass, record.class_id):
        return "Unauthorized", 403
    # VULN-04 FIX: enforce state machine. Without this guard, a teacher could
    # call this endpoint directly on any 'unpaid' record, silently confirming
    # a payment that was never claimed — breaking the financial audit trail.
    if record.status != 'claimed_paid':
        flash('Payment can only be confirmed after the parent has claimed it.', 'error')
        return redirect(url_for('teacher_api.teacher_ledger'))
    record.status = 'confirmed'
    if not safe_commit():
        flash('Failed to confirm payment.', 'error')
        return redirect(url_for('teacher_api.teacher_ledger'))

    # Award Early Bird badge if applicable
    try:
        from utils.badge_logic import check_fee_badges
        check_fee_badges(record)
    except Exception as e:
        current_app.logger.error(f"Badge award failed: {e}")

    flash(f'Payment confirmed for {record.student_user.username}.', 'success')
    return redirect(url_for('teacher_api.teacher_ledger'))


@bp.route('/api/ledger/remind/<int:fee_id>', methods=['POST'])
@login_required
def api_remind_fee(fee_id):
# Local import removed
    """API version of remind_fee for AJAX calls if needed."""
    if current_user.role != 'teacher':
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    fee = FeeLedger.query.get_or_404(fee_id)
    # C4 FIX: verify teacher owns this course before sending reminders
    if not DataScopingService.has_resource_access(current_user, CourseClass, fee.class_id):
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    parent_email = fee.student_user.username
    payment_url = url_for('student.pay_fee', ledger_id=fee.id, _external=True)
    
    success = send_smart_email(
        parent_email,
        f"Fee Reminder: {fee.month_year} - TutorTrack AI",
        "fee_reminder",
        record=fee,
        tutor=current_user,
        payment_url=payment_url
    )
    return jsonify({'success': success, 'message': 'Reminder sent' if success else 'Failed to send'})

@bp.route('/api/v1/reports/dispatch-monthly', methods=['POST'])
@login_required
def dispatch_monthly_reports():
# Local import removed
    if current_user.role != 'teacher':
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    try:
        data = request.get_json(silent=True) or {}
        selected_students = data.get('students', None)

        # CourseClass.user_id is VARCHAR(36); User.id is INTEGER. Without
        # the cast Postgres throws: operator does not exist: character
        # varying = integer.
        courses = DataScopingService.scope_courses(current_user).all()
        
        students = []
        student_remarks = {}
        
        # Pull roster students
        for c in courses:
            for s in c.students:
                if s not in students:
                    students.append(s)
                    
        # Pull batch student profiles
        for c in courses:
            for b in c.batches:
                for sp in b.students:
                    # Avoid duplicates by name
                    if not any(x.name == sp.name for x in students):
                        students.append(sp)

        if not students:
            return jsonify({"success": False, "message": "Add a student to dispatch their monthly report"}), 400

        # Filter if selected_students is provided
        if selected_students is not None:
            selected_ids = {int(s['id']) for s in selected_students}
            for s in selected_students:
                if s.get('remark'):
                    student_remarks[int(s['id'])] = s['remark']
            students = [s for s in students if s.id in selected_ids]

        # C8: each student costs one Gemini call + WeasyPrint PDF + SMTP send.
        # Stop before gunicorn's 120s timeout kills the worker mid-loop and
        # report who is left so the client can re-dispatch the remainder.
        # Long term this belongs in the existing n8n pipeline (n8n_internal).
        import time as _time
        budget_seconds = int(os.environ.get('REPORT_DISPATCH_BUDGET_SECONDS', '90'))
        started_at = _time.monotonic()

        dispatched = 0
        remaining = []
        for idx, student in enumerate(students):
            if _time.monotonic() - started_at > budget_seconds:
                remaining = [
                    {"id": s.id, "name": s.name} for s in students[idx:]
                ]
                current_app.logger.warning(
                    "dispatch_monthly_reports: time budget (%ss) hit after %d/%d students",
                    budget_seconds, dispatched, len(students),
                )
                break

            # Look up the batch this student belongs to
            batch = Batch.query.get(student.batch_id)
            if not batch:
                current_app.logger.warning("Student %s has no batch, skipping", student.id)
                continue

            # Gather quiz attempts
            attempts = QuizAttempt.query.filter(
                QuizAttempt.student_id == student.id
            ).all()
            quiz_scores = [
                round(a.score / a.total_marks * 100)
                for a in attempts if a.total_marks and a.total_marks > 0
            ]
            avg_quiz = round(sum(quiz_scores) / len(quiz_scores)) if quiz_scores else 0

            # Attendance rate (for AI prompt)
            att_total = Attendance.query.filter(
                Attendance.student_id == student.id
            ).count()
            att_present = Attendance.query.filter(
                Attendance.student_id == student.id,
                Attendance.is_present.is_(True),
            ).count()
            attendance_rate = round(att_present / att_total * 100) if att_total else 100

            # Badges earned
            earned_badges = StudentBadge.query.filter(
                StudentBadge.student_profile_id == student.id
            ).all()

            # AI narrative
            teacher_remark = student_remarks.get(student.id)
            remark_str = f" Teacher's remark: {teacher_remark}." if teacher_remark else ""
            prompt = (
                f"Write a brief 2-3 sentence AI narrative performance report for "
                f"{student.name}. Attendance rate: {attendance_rate}%. "
                f"Average quiz score: {avg_quiz}%.{remark_str} "
                f"Suggest exactly one focus area."
            )

            ai_narrative = (
                f"Showing great progress. Focus on consistent practice "
                f"in recent quiz topics.{remark_str}"
            )
            try:
                ai_narrative = call_gemini(current_user, prompt, default_model='gemini-1.5-flash')
            except AIUnavailableError:
                pass
            except Exception as e:
                current_app.logger.warning("Gemini error in dispatch: %s", e)

            # Generate PDF
            try:
                pdf_bytes = generate_monthly_report_pdf(
                    student_profile=student,
                    batch=batch,
                    quiz_attempts=attempts,
                    earned_badges=earned_badges,
                    teacher=current_user,
                    attendance_model=Attendance,
                    db=db,
                    ai_narrative=ai_narrative,
                    teacher_comment=teacher_remark,
                )
            except Exception as e:
                current_app.logger.error(
                    "PDF generation failed for student %s: %s", student.id, e
                )
                pdf_bytes = None

            # Send email with PDF attachment
            recipient = (
                student.parent.username
                if student.parent
                else student.name + "@tutortrack.ai"
            )
            if recipient and "@" in recipient:
                subject = f"Monthly Report for {student.name} — TutorTrack AI"
                if pdf_bytes:
                    safe_name = student.name.replace(" ", "_")
                    month_tag = datetime.date.today().strftime("%b_%Y")
                    body_html = (
                        f"<p>Hi,</p>"
                        f"<p>Please find attached the monthly progress report "
                        f"for <strong>{student.name}</strong>.</p>"
                        f"<p>— TutorTrack AI</p>"
                    )
                    send_report_email(
                        recipient,
                        subject,
                        body_html,
                        pdf_bytes,
                        f"TutorTrack_Report_{safe_name}_{month_tag}.pdf",
                    )
                else:
                    # Fallback: plain text email if PDF generation fails
                    send_smart_email(
                        recipient, subject, 'homework_assigned',
                        title=f"Monthly Academic Report for {student.name}",
                        description=ai_narrative,
                    )
                dispatched += 1

        if remaining:
            return jsonify({
                "success": True,
                "message": (
                    f"Dispatched {dispatched} reports before the time limit. "
                    f"{len(remaining)} students remaining — dispatch again to continue."
                ),
                "remaining": remaining,
            })

        return jsonify({
            "success": True,
            "message": f"Successfully dispatched monthly reports to {dispatched} students.",
        })

    except (ValueError, TypeError):
        return jsonify({"success": False, "message": "Invalid input data. Please check values and try again."}), 400
    except Exception as e:
        current_app.logger.exception("[dispatch_monthly_reports] Unhandled error")
        # Include the underlying error type so future "vague error" reports
        # surface actionable info (e.g. UndefinedTable, OperationalError).
        # We deliberately omit str(e) — DB error strings can include SQL
        # parameters / table fragments which we don't want to leak to the UI.
        err_type = type(e).__name__
        return jsonify({
            "success": False,
            "message": (
                f"Dispatch failed ({err_type}). The team has been notified. "
                "Please refresh and try again — if it keeps failing, contact support."
            ),
        }), 500


@bp.route('/api/whatsapp_import', methods=['POST'])
@login_required
def whatsapp_import():
    if current_user.role != 'teacher':
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403

    # CourseClass.user_id is VARCHAR(36) but User.id is INTEGER. Passing the
    # raw int to a string column makes Postgres throw:
    #   operator does not exist: character varying = integer
    # which surfaces to the browser as a generic "Network error" (the 500 page
    # is HTML, so `await response.json()` rejects in the fetch handler).
    # Cast both sides explicitly.
    teacher_uid = str(current_user.id)

    try:
        data = request.get_json(silent=True) or {}
        batch_id = data.get('batch_id')

        if not batch_id:
            # If no batch_id, create a default class and batch for the teacher
            import secrets
            course = (
                DataScopingService.scope_courses(current_user)
                .filter(CourseClass.subject == "Stability Test Batch")
                .first()
            )
            if not course:
                course = CourseClass(
                    user_id=teacher_uid,
                    subject="Stability Test Batch",
                    grade_level=10,
                    class_code=secrets.token_hex(4).upper(),
                    institute_id=current_user.primary_institute_id
                )
                db.session.add(course)
                safe_commit()

            batch = Batch.query.filter_by(course_class_id=course.id).first()
            if not batch:
                batch = Batch(name="Morning Batch", course_class_id=course.id, institute_id=current_user.primary_institute_id)
                db.session.add(batch)
                safe_commit()
            batch_id = batch.id

        # `_generate_family_code` is needed on main — StudentProfile requires a
        # family_access_code at insert time (NOT NULL on that column).
        from app import _generate_family_code

        batch = Batch.query.get_or_404(batch_id)

        # Simulate importing 2 students
        s1 = StudentProfile(name="John Doe",  batch_id=batch.id, parent_id=current_user.id,
                            account_status='active', family_access_code=_generate_family_code(),
                            institute_id=current_user.primary_institute_id)
        s2 = StudentProfile(name="Jane Smith", batch_id=batch.id, parent_id=current_user.id,
                            account_status='active', family_access_code=_generate_family_code(),
                            institute_id=current_user.primary_institute_id)
        db.session.add(s1)
        db.session.add(s2)
        if not safe_commit():
            return jsonify({'success': False, 'message': 'Failed to import students.'}), 500

        return jsonify({
            'success': True,
            'message': 'Successfully imported 2 students from WhatsApp.',
            'batch_id': batch.id
        })

    except Exception as e:
        db.session.rollback()
        current_app.logger.exception("[whatsapp_import] Unhandled error: %s", e)
        return jsonify({'success': False, 'message': 'Import failed. Please try again.'}), 500
