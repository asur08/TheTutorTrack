"""
Student roster management routes. Every student id here is a StudentProfile id.

Covers: student_records, add_student, add_student_to_batch, bulk_onboard,
        approve_request, reject_request, delete_student_from_roster,
        assign_roster_student, link_student_by_code, export_students_csv.
"""
from flask import request, redirect, url_for, flash, jsonify, abort, current_app
from flask_login import login_required, current_user

from app import (
    Batch, CourseClass, StudentProfile,
    StudentRoster, User, db,
)
from app.services import DataScopingService
from app.helpers import _generate_family_code, is_safe_url, queue_analytics_event, safe_commit
from app.utils import current_fee_month
from services.enrollment_service import (
    FeesNeedConfirm,
    add_open_homework,
    approve_enrollment,
    bulk_enroll_from_csv,
    enroll_student_to_batch,
    enroll_student_to_course,
    ensure_profiles,
    link_student_by_code as svc_link_student_by_code,
    reject_enrollment,
    remove_student,
)
from . import bp
from app.helpers import public_base_url  # noqa: E402


# How this month's fee is shown on the Students page and in the CSV.
FEE_LABELS = {
    'confirmed': 'Paid',
    'claimed_paid': 'Says paid',
    'unpaid': 'Not paid',
    None: 'No fee yet',
}


def _student_rows(teacher):
    """(classes, one row per student) for the Students page and the CSV."""
    from sqlalchemy.orm import selectinload
    from app import FeeLedger

    courses = (
        DataScopingService.scope_courses(teacher)
        .options(selectinload(CourseClass.batches).selectinload(Batch.students))
        .order_by(CourseClass.grade_level, CourseClass.subject)
        .all()
    )
    ensure_profiles(courses)

    found = [(c, b, sp) for c in courses for b in c.batches for sp in b.students]
    StudentProfile.preload_scores([sp for _, _, sp in found])

    # This month's fees in one query. Old rows have no profile id: those match
    # on the child's own accounts, inside the same class (see
    # FeeLedger.belongs_to_profile, which does this for a single child).
    by_profile, by_user = {}, {}
    if courses:
        fees = FeeLedger.query.filter(
            FeeLedger.class_id.in_([c.id for c in courses]),
            FeeLedger.month_year == current_fee_month(),
        )
        for fee in fees:
            if fee.student_profile_id:
                by_profile.setdefault(fee.student_profile_id, []).append(fee.status or 'unpaid')
            elif fee.student_id:
                by_user.setdefault((fee.class_id, fee.student_id), []).append(fee.status or 'unpaid')

    rows = []
    for course, batch, sp in found:
        statuses = by_profile.get(sp.id) or [
            status for user_id in {sp.student_user_id, sp.parent_id} if user_id
            for status in by_user.get((course.id, user_id), [])
        ]
        # Two fees this month count as paid only when both are.
        fee = next((st for st in ('unpaid', 'claimed_paid', 'confirmed') if st in statuses), None)
        rows.append({
            'id': sp.id,
            'name': sp.name,
            'class_id': course.id,
            'class_name': f'Class {course.grade_level} {course.subject}',
            'grade_level': course.grade_level,
            'subject': course.subject,
            'batch_id': batch.id,
            'batch_name': batch.name,
            'parent_phone': sp.parent_phone or '',
            'family_code': sp.family_access_code,
            'fee_status': fee,
            'fee_label': FEE_LABELS[fee],
            'average_pct': round(sp.average_percentage) if sp.test_records else None,
        })
    rows.sort(key=lambda r: (r['name'].casefold(), r['id']))
    return courses, rows


def _back(default):
    """Back to the page the form was on."""
    return redirect(request.referrer if is_safe_url(request.referrer) else default)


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

            if not DataScopingService.can_manage(current_user, Batch, batch_id):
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
                "message": f"{sp.name} added. Family code: {family_code}",
                "student_id": sp.id,
                "family_access_code": family_code,
                "access_token": sp.access_token,
                "portal_url": portal_url,
            }), 200

        except Exception as e:
            db.session.rollback()
            current_app.logger.error("Error in student-records POST: %s", e, exc_info=True)
            return jsonify({"error": "Internal Server Error", "message": "An unexpected error occurred while processing the request"}), 500

    courses, rows = _student_rows(current_user)
    return render_template('student_records.html', courses=courses, students=rows)


@bp.route('/course/<int:course_id>/add_student', methods=['POST'])
@login_required
def add_student(course_id):
    # VULN-01 FIX: explicit role + ownership check prevents IDOR.
    course = CourseClass.query.get_or_404(course_id)
    if current_user.role != 'teacher' or not DataScopingService.can_manage(current_user, CourseClass, course.id):
        abort(403)

    name = request.form.get('student_name', '').strip()
    roll_number = request.form.get('roll_number', '')
    parent_phone = request.form.get('parent_phone', '')

    try:
        student, family_code = enroll_student_to_course(
            current_user, course, name, roll_number=roll_number, parent_phone=parent_phone
        )
        queue_analytics_event("student_added", {"source": "course"})
        flash(f'Student "{name}" added. Family code: {family_code}', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('teacher.view_course', course_id=course_id))


@bp.route('/batch/<int:batch_id>/add_student', methods=['POST'])
@login_required
def add_student_to_batch(batch_id):
    if current_user.role != 'teacher':
        abort(403)
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.can_manage(current_user, Batch, batch.id):
        abort(403)

    name = request.form.get('student_name', '').strip()
    age_raw = request.form.get('age', '').strip()
    parent_phone = request.form.get('parent_phone', '').strip()
    age = int(age_raw) if age_raw.isdigit() else None

    try:
        sp, family_code = enroll_student_to_batch(
            current_user, batch, name, age=age, parent_phone=parent_phone or None
        )
        queue_analytics_event("student_added", {"source": "batch"})
        flash(f'Student "{name}" added. Family code: {family_code}', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))


@bp.route('/batch/<int:batch_id>/bulk_onboard', methods=['POST'])
@login_required
def bulk_onboard(batch_id):
    if current_user.role != 'teacher':
        abort(403)
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.can_manage(current_user, Batch, batch.id):
        abort(403)

    if current_user.plan_type not in ['center', 'enterprise']:
        flash('Bulk CSV Student Onboarding is a premium feature exclusive to Center and Enterprise plans.', 'error')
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
        abort(403)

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
        abort(403)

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
    data = request.get_json(silent=True) if request.is_json else None
    confirm = (data or {}).get('confirm_fees') if isinstance(data, dict) else None
    confirm = str(confirm or request.values.get('confirm_fees') or '') in ('1', 'true', 'True')
    here = url_for('teacher.student_records')

    try:
        ok, msg = remove_student(current_user, student_id, confirm_fees=confirm)
    except FeesNeedConfirm as need:
        if is_json:
            return jsonify({
                'success': False, 'needs_confirm': True, 'message': str(need),
                'fee_count': need.count, 'fee_amount': need.amount,
            }), 409
        flash(f'{need} If you are sure, remove them on the Students page.', 'error')
        return _back(here)

    if is_json:
        status = 200 if ok else 404 if "not found" in msg.lower() else 403 if "denied" in msg.lower() else 500
        return jsonify({'success': ok, 'message': msg}), status
    flash(msg, 'success' if ok else 'error')
    return _back(here)


@bp.route('/student/<int:student_id>/new_family_link', methods=['POST'])
@login_required
def new_family_link(student_id):
    """Replace a child's family link and code, for example after a phone was lost."""
    student = StudentProfile.query.get_or_404(student_id)
    if current_user.role != 'teacher' or not DataScopingService.can_manage(current_user, StudentProfile, student.id):
        abort(403)
    student.renew_family_access()
    safe_commit(f"{student.name} has a new family link and code. The old ones no longer work, "
                "so send the parent the new link.")
    return redirect(url_for('teacher.view_course', course_id=student.batch.course_class_id, batch_id=student.batch_id))


@bp.route('/api/teacher/assign_roster_student', methods=['POST'])
@login_required
def assign_roster_student():
    if current_user.role != 'teacher':
        abort(403)
    roster_id = request.form.get('roster_id', type=int)
    batch_id = request.form.get('batch_id', type=int)
    status = request.form.get('status', 'Active')

    if not roster_id:
        return jsonify({"error": "Bad Request", "details": "Missing roster_id in payload"}), 400

    entry = StudentRoster.query.get_or_404(roster_id)
    if entry.teacher_id != current_user.id:
        from app.models import InstituteTeacher
        same_institute = current_user.primary_institute_id and InstituteTeacher.query.filter_by(
            institute_id=current_user.primary_institute_id,
            user_id=entry.teacher_id,
            is_active=True,
        ).first()
        if not same_institute:
            abort(403)

    if batch_id:
        batch = Batch.query.get_or_404(batch_id)
        if not DataScopingService.can_manage(current_user, Batch, batch.id):
            abort(403)
        profile = StudentProfile.query.filter(
            StudentProfile.batch_id == batch.id,
            db.or_(StudentProfile.parent_id == entry.student_id,
                   StudentProfile.student_user_id == entry.student_id),
        ).first()
        if not profile:
            from app.plan_limits import can_add_student
            allowed, reason = can_add_student(current_user)
            if not allowed:
                flash(reason, 'error')
                return redirect(url_for('dashboard'))
            student_user = db.session.get(User, entry.student_id)
            profile = StudentProfile(
                name=student_user.display_name or student_user.username.split('@')[0],
                batch_id=batch.id,
                parent_id=entry.student_id,
                family_access_code=_generate_family_code(),
                account_status='active',
                institute_id=batch.course_class.institute_id,
            )
            db.session.add(profile)
            db.session.flush()
            add_open_homework(profile)

    entry.status = status[:50]
    safe_commit('Student added to the batch.' if batch_id else 'Student updated.')
    return redirect(url_for('dashboard'))


@bp.route('/batch/<int:batch_id>/link_student_by_code', methods=['POST'])
@login_required
def link_student_by_code(batch_id):
    if current_user.role != 'teacher':
        abort(403)
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.can_manage(current_user, Batch, batch.id):
        abort(403)

    student_code = request.form.get('student_code', '').strip().upper()
    # Codes are short, so guessing is limited.
    from blueprints.auth import _recent_failures, _record_failure
    key = f'account:{current_user.id}'
    if _recent_failures('student_code_failed', key, 60) >= 10:
        flash('Too many wrong codes. Please wait one hour and try again.', 'error')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))
    ok, msg = svc_link_student_by_code(current_user, batch, student_code)
    if not ok:
        _record_failure('student_code_failed', key, current_user.id)
    flash(msg, 'success' if ok else 'error')
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))


@bp.route('/export/students.csv')
@login_required
def export_students_csv():
    """Download the Students page as a CSV file. Pro plan and above."""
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
            f'Downloading the student list needs the Pro Tutor plan or above. '
            f'You are on the {plan_name} plan.', 'error'
        )
        return redirect(url_for('teacher.student_records'))

    courses, rows = _student_rows(current_user)

    output = io.StringIO()

    # SEC-L7: stop spreadsheet apps running cells that start like formulas.
    def _cell(value):
        text = '' if value is None else str(value)
        return "'" + text if text.lstrip()[:1] in ('=', '+', '-', '@') or text[:1] in ('\t', '\r') else text

    writer = csv.writer(output)
    writer.writerow([
        'Student Name', 'Class', 'Batch', 'Parent Phone',
        f'Fee ({current_fee_month()})', 'Average Marks (%)',
    ])
    for row in rows:
        writer.writerow([
            _cell(row['name']), _cell(row['class_name']), _cell(row['batch_name']),
            _cell(row['parent_phone']), row['fee_label'],
            '' if row['average_pct'] is None else row['average_pct'],
        ])

    output.seek(0)

    # Security: Record administrative student data export in AuditLog
    try:
        from app.models.user import AuditLog
        from flask import current_app
        ip_addr = request.headers.get("CF-Connecting-IP") or request.headers.get("X-Forwarded-For", request.remote_addr)
        if ip_addr and "," in ip_addr:
            ip_addr = ip_addr.split(",")[0].strip()
        total_students = len(rows)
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
