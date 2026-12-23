"""
Student roster management routes.

Covers: student_records, add_student, add_student_to_batch, bulk_onboard,
        approve_request, reject_request, delete_student_from_roster,
        assign_roster_student, link_student_by_code, export_students_csv.
"""
import secrets

from flask import request, redirect, url_for, flash, jsonify, abort, current_app
from flask_login import login_required, current_user

from app import (
    Batch, CourseClass, StudentProfile,
    StudentRoster, User, db,
)
from app.services import DataScopingService
from app.helpers import queue_analytics_event, safe_commit
from services.enrollment_service import (
    approve_enrollment,
    bulk_enroll_from_csv,
    enroll_student_to_batch,
    enroll_student_to_course,
    link_student_by_code as svc_link_student_by_code,
    reject_enrollment,
    remove_student,
)
from . import bp
from app.helpers import public_base_url  # noqa: E402


@bp.route('/student-records', methods=['GET', 'POST'])
@login_required
def student_records():
    from flask import render_template
    if current_user.role != 'teacher' or not bool(current_user.is_approved):
        if request.method == 'POST':
            return jsonify({"error": "Unauthorized"}), 403
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        try:
            data = request.get_json(silent=True)
            if not data:
                return jsonify({"error": "Bad Request", "message": "Request payload must be JSON"}), 400

            batch_id = data.get('batchId')
            if batch_id is None:
                return jsonify({"error": "Bad Request", "message": "Missing critical parameter: batchId"}), 400

            try:
                batch_id = int(batch_id)
            except ValueError:
                return jsonify({"error": "Bad Request", "message": "batchId must be an integer"}), 400

            batch = db.session.get(Batch, batch_id)
            if not batch:
                return jsonify({"error": "Bad Request", "message": f"Batch with ID {batch_id} not found"}), 400

            if not DataScopingService.has_resource_access(current_user, Batch, batch_id):
                return jsonify({"error": "Forbidden", "message": "You do not have permission to modify this batch"}), 403

            student_name = data.get('student_name', '')
            parent_contact = data.get('parent_contact') or data.get('parent_phone')

            try:
                sp, family_code = enroll_student_to_batch(
                    current_user, batch, student_name,
                    parent_phone=parent_contact or None,
                )
            except ValueError as exc:
                msg = str(exc)
                status = 403 if "limit" in msg.lower() or "plan" in msg.lower() else 400
                return jsonify({"error": "Bad Request", "message": msg}), status

            base_url = public_base_url()
            portal_url = f"{base_url}/portal/p/{sp.access_token}" if sp.access_token else ""

            return jsonify({
                "success": True,
                "message": f"Student '{student_name}' enrolled successfully. Family Code: {family_code}",
                "student_id": sp.id,
                "family_access_code": family_code,
                "access_token": sp.access_token,
                "portal_url": portal_url,
            }), 200

        except Exception as e:
            db.session.rollback()
            current_app.logger.error("Error in student-records POST: %s", e, exc_info=True)
            return jsonify({"error": "Internal Server Error", "message": "An unexpected error occurred while processing the request"}), 500

    courses = DataScopingService.scope_courses(current_user).all()
    all_students = []
    for c in courses:
        all_students.extend(c.students)

    return render_template('student_records.html', courses=courses, all_students=all_students)


@bp.route('/course/<int:course_id>/add_student', methods=['POST'])
@login_required
def add_student(course_id):
    # VULN-01 FIX: explicit role + ownership check prevents IDOR.
    course = CourseClass.query.get_or_404(course_id)
    if current_user.role != 'teacher' or not DataScopingService.has_resource_access(current_user, CourseClass, course.id):
        return "Unauthorized", 403

    name = request.form.get('student_name', '').strip()
    roll_number = request.form.get('roll_number', '')
    parent_phone = request.form.get('parent_phone', '')

    try:
        student, family_code = enroll_student_to_course(
            current_user, course, name, roll_number=roll_number, parent_phone=parent_phone
        )
        queue_analytics_event("student_added", {"source": "course"})
        flash(f'Student "{name}" enrolled successfully! Family Access Code: {family_code}', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('teacher.view_course', course_id=course_id))


@bp.route('/batch/<int:batch_id>/add_student', methods=['POST'])
@login_required
def add_student_to_batch(batch_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.has_resource_access(current_user, Batch, batch.id):
        return "Unauthorized", 403

    name = request.form.get('student_name', '').strip()
    age_raw = request.form.get('age', '').strip()
    parent_phone = request.form.get('parent_phone', '').strip()
    age = int(age_raw) if age_raw.isdigit() else None

    try:
        sp, family_code = enroll_student_to_batch(
            current_user, batch, name, age=age, parent_phone=parent_phone or None
        )
        queue_analytics_event("student_added", {"source": "batch"})
        flash(f'Student "{name}" added successfully! Family Access Code: {family_code}', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))


@bp.route('/batch/<int:batch_id>/bulk_onboard', methods=['POST'])
@login_required
def bulk_onboard(batch_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.has_resource_access(current_user, Batch, batch.id):
        return "Unauthorized", 403

    if current_user.plan_type not in ['center', 'institute', 'enterprise']:
        flash('Bulk CSV Student Onboarding is a premium feature included in the Coaching Center, Institutions and Enterprise plans.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    file = request.files.get('csv_file')
    if not file or not file.filename.endswith('.csv'):
        flash('Please upload a valid CSV file.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    try:
        success_count, skipped_count, limit_reached, reason = bulk_enroll_from_csv(
            current_user, batch, file.stream
        )
        if limit_reached:
            flash(f"Successfully onboarded {success_count} students. Limit reached: {reason}", 'warning')
        else:
            msg = f"Successfully bulk onboarded {success_count} students."
            if skipped_count > 0:
                msg += f" (Skipped {skipped_count} invalid records)"
            flash(msg, 'success')
    except (ValueError, RuntimeError) as exc:
        current_app.logger.error("Bulk enroll error: %s", exc, exc_info=True)
        flash(str(exc), 'error')

    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))


@bp.route('/approve_request/<int:enrollment_id>', methods=['POST'])
@login_required
def approve_request(enrollment_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403

    ok, msg = approve_enrollment(current_user, enrollment_id)
    if not ok:
        if msg == "Enrollment request not found.":
            abort(404)
        flash(msg, 'error')
    return redirect(url_for('dashboard'))


@bp.route('/reject_request/<int:enrollment_id>', methods=['POST'])
@login_required
def reject_request(enrollment_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403

    ok, msg = reject_enrollment(current_user, enrollment_id)
    if not ok:
        if msg == "Enrollment request not found.":
            abort(404)
        flash(msg, 'error')
    return redirect(url_for('dashboard'))


@bp.route('/teacher/student/delete/<int:student_id>', methods=['POST', 'DELETE'])
@login_required
def delete_student_from_roster(student_id):
    if current_user.role != 'teacher':
        if request.is_json or request.headers.get('Accept') == 'application/json':
            return jsonify({'success': False, 'message': 'Permission denied.'}), 403
        flash('Permission denied.', 'error')
        return redirect(url_for('dashboard'))

    is_json = request.is_json or request.headers.get('Accept') == 'application/json' or request.method == 'DELETE'
    ok, msg = remove_student(current_user, student_id)

    if ok:
        if is_json:
            return jsonify({'success': True, 'message': msg}), 200
        flash(msg, 'success')
        return redirect(url_for('dashboard'))
    else:
        status = 404 if "not found" in msg.lower() else (403 if "denied" in msg.lower() else 500)
        if is_json:
            return jsonify({'success': False, 'message': msg}), status
        flash(msg, 'error')
        return redirect(url_for('dashboard'))


@bp.route('/teacher/student/<int:student_id>/toggle_fee', methods=['POST'])
@login_required
def toggle_fee(student_id):
    if current_user.role != 'teacher':
        if request.is_json:
            return jsonify({'success': False, 'message': 'Permission denied.'}), 403
        flash('Permission denied.', 'error')
        return redirect(url_for('teacher.teacher_dashboard'))

    from app.models.student import Student
    student = Student.query.get_or_404(student_id)
    if not DataScopingService.has_resource_access(current_user, CourseClass, student.course_id):
        abort(403)

    student.fee_status = not bool(student.fee_status)
    if not safe_commit():
        flash("Failed to update fee status.", "error")
    else:
        status_label = "Paid" if student.fee_status else "Pending"
        flash(f"Updated fee status for {student.name} to {status_label}.", "success")

    return redirect(request.referrer or url_for('teacher.student_records'))


@bp.route('/api/teacher/assign_roster_student', methods=['POST'])
@login_required
def assign_roster_student():
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    roster_id = request.form.get('roster_id')
    batch_id = request.form.get('batch_id')
    status = request.form.get('status', 'Active')

    if not roster_id:
        return jsonify({"error": "Bad Request", "details": "Missing roster_id in payload"}), 400

    entry = StudentRoster.query.get_or_404(roster_id)

    same_inst = False
    if str(entry.teacher_id) != str(current_user.id):
        from app.models import InstituteTeacher
        if current_user.primary_institute_id:
            other_teacher_membership = InstituteTeacher.query.filter_by(
                institute_id=current_user.primary_institute_id,
                user_id=entry.teacher_id,
                is_active=True
            ).first()
            if other_teacher_membership:
                same_inst = True
        if not same_inst:
            return "Unauthorized", 403

    profile = StudentProfile.query.filter_by(parent_id=entry.student_id, batch_id=batch_id).first()
    if not profile and batch_id:
        batch = db.session.get(Batch, batch_id)
        if batch:
            import string
            code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
            student_user = db.session.get(User, entry.student_id)
            profile = StudentProfile(
                name=student_user.display_name or student_user.username.split('@')[0],
                batch_id=batch_id,
                parent_id=entry.student_id,
                family_access_code=code,
                account_status='active',
                institute_id=current_user.primary_institute_id
            )
            db.session.add(profile)

    entry.status = status
    if not safe_commit('Student roster entry updated successfully!'):
        return redirect(url_for('dashboard'))
    return redirect(url_for('dashboard'))


@bp.route('/batch/<int:batch_id>/link_student_by_code', methods=['POST'])
@login_required
def link_student_by_code(batch_id):
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.has_resource_access(current_user, Batch, batch.id):
        return "Unauthorized", 403

    student_code = request.form.get('student_code', '').strip().upper()
    ok, msg = svc_link_student_by_code(current_user, batch, student_code)
    flash(msg, 'success' if ok else 'error')
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))


@bp.route('/export/students.csv')
@login_required
def export_students_csv():
    """Download all students across all classes as CSV. Gated to Pro plan+."""
    import csv
    import io
    from flask import Response
    from app.plan_limits import get_plan_config

    if current_user.role != 'teacher':
        abort(403)

    cfg = get_plan_config(current_user)
    plan_name = cfg['display_name']
    # Starter has max_courses == 1; Pro and above have 3 or None.
    if cfg['max_courses'] == 1:
        flash(
            f'CSV export is available on the Pro Tutor plan and above. '
            f'You are currently on the {plan_name} plan.', 'error'
        )
        return redirect(url_for('teacher.teacher_dashboard'))

    courses = DataScopingService.scope_courses(current_user).all()

    output = io.StringIO()

    # SEC-L7: stop spreadsheet apps running cells that start like formulas.
    def _cell(value):
        text = '' if value is None else str(value)
        return "'" + text if text[:1] in ('=', '+', '-', '@', '\t', '\r') else text

    writer = csv.writer(output)
    writer.writerow(['Student Name', 'Roll Number', 'Parent Phone', 'Class Name', 'Grade', 'Subject'])

    for course in courses:
        class_label = f"Grade {course.grade_level} – {course.subject}"
        for student in course.students:
            writer.writerow([
                _cell(student.name),
                _cell(student.roll_number or ''),
                _cell(student.parent_phone or ''),
                _cell(class_label),
                course.grade_level,
                _cell(course.subject),
            ])

    output.seek(0)

    # Security: Record administrative student data export in AuditLog
    try:
        from app.models.user import AuditLog
        from flask import current_app
        ip_addr = request.headers.get("CF-Connecting-IP") or request.headers.get("X-Forwarded-For", request.remote_addr)
        if ip_addr and "," in ip_addr:
            ip_addr = ip_addr.split(",")[0].strip()
        total_students = sum(len(c.students) for c in courses)
        log_entry = AuditLog(
            user_id=current_user.id,
            action="EXPORT_STUDENTS_CSV",
            ip_address=ip_addr,
            user_agent=request.user_agent.string if request.user_agent else None,
            status="success",
            details=f"Exported roster of {total_students} student(s) across {len(courses)} course(s).",
        )
        db.session.add(log_entry)
        safe_commit()
    except Exception as audit_err:
        current_app.logger.warning("Failed to record export audit log: %s", audit_err)

    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=tutortrack_students.csv'}
    )
