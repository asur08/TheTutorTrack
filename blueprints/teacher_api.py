"""
Teacher blueprint (API): schedule, ledger, fees, monthly reports.

All routes require @login_required. Teacher-role gating is inline per route.
"""
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, current_app
)
from flask_login import login_required, current_user
import datetime
import re

from app import Batch, ClassSchedule, CourseClass, Enrollment, FeeLedger, StudentRoster, Topic, db, parse_ist, send_smart_email, to_ist, to_utc
from app.services import DataScopingService
from app.extensions import limiter
from app.helpers import public_url, safe_commit, safe_int
from app.utils import current_fee_month
from services.class_fee_service import (
    MAX_FEE, nudge_student_fee, raise_classroom_fee_request, record_payments, reminder_chat_link,
    rupees, verify_or_record_payment,
)
from services.family_access import own_profiles, portal_link
from services.fee_overview import fee_overview

bp = Blueprint('teacher_api', __name__)

RECURRING_WEEKS = 12  # how far ahead a weekly class is added (plan D4)
bp.add_app_template_filter(rupees, "rupees")

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@bp.route('/api/schedule/create', methods=['POST'])
@login_required
def schedule_create():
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
            if not course or not DataScopingService.can_manage(current_user, CourseClass, course_id):
                return jsonify({'success': False, 'message': 'Unauthorized. You do not own this course.'}), 403

            b = Batch.query.filter_by(course_class_id=course_id).first()
            if not b:
                b = Batch(name="Default Batch", course_class_id=course_id, institute_id=course.institute_id)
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
        batch = db.session.get(Batch, batch_id)
        if not batch:
            return jsonify({'success': False, 'message': 'Batch not found'}), 404

        if not DataScopingService.can_manage(current_user, Batch, batch_id):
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

    # Stored without a time zone, always UTC: compare and save the same way.
    start_utc = to_utc(start_dt).replace(tzinfo=None)
    end_utc = to_utc(end_dt).replace(tzinfo=None)

    # "Recurring weekly" used to save only a tick, so the class showed for one
    # week and then vanished (plan D4). It now adds the same class for each of
    # the next RECURRING_WEEKS weeks, all linked by one group id, and checks
    # every one of them for clashes.
    weeks = RECURRING_WEEKS if is_recurring else 1
    slots = [
        (start_utc + datetime.timedelta(weeks=i), end_utc + datetime.timedelta(weeks=i))
        for i in range(weeks)
    ]
    window_start = min(s for s, _ in slots)
    window_end = max(e for _, e in slots)
    existing_classes = ClassSchedule.query.filter(
        db.cast(ClassSchedule.teacher_id, db.String) == str(current_user.id),
        ClassSchedule.start_time < window_end,
        ClassSchedule.end_time > window_start,
    ).all()
    for slot_start, slot_end in slots:
        for c in existing_classes:
            if slot_start < c.end_time and slot_end > c.start_time:
                when = to_ist(slot_start).strftime("%d %b")
                return jsonify({
                    'success': False,
                    'message': f'Scheduling conflict on {when}! Overlaps with an existing class: "{c.title}"'
                }), 409

    pattern = recurrence_pattern
    if is_recurring:
        import uuid
        pattern = {"weekly": True, "weeks": weeks, "group": uuid.uuid4().hex}

    created = []
    for slot_start, slot_end in slots:
        new_class = ClassSchedule(
            batch_id=batch_id,
            teacher_id=current_user.id,
            title=title,
            start_time=slot_start,
            end_time=slot_end,
            is_recurring=bool(is_recurring),
            recurrence_pattern=pattern,
        )
        db.session.add(new_class)
        created.append(new_class)
    if not safe_commit():
        return jsonify({'success': False, 'message': 'Database error scheduling class.'}), 500

    message = (
        f'Class "{title}" scheduled every week for the next {weeks} weeks.'
        if is_recurring else f'Class "{title}" scheduled successfully!'
    )
    return jsonify({
        'success': True,
        'message': message,
        'class_id': created[0].id,
        'class_ids': [c.id for c in created],
    }), 201


@bp.route('/api/schedule/upcoming', methods=['GET'])
@login_required
def schedule_upcoming():
    now_utc = datetime.datetime.utcnow()

    if current_user.role == 'teacher':
        classes = ClassSchedule.query.filter(
            db.cast(ClassSchedule.teacher_id, db.String) == str(current_user.id),
            ClassSchedule.end_time >= now_utc
        ).order_by(ClassSchedule.start_time.asc()).all()
    else:
        enrollments = Enrollment.query.filter_by(student_id=current_user.id, status='approved').all()
        profiles = own_profiles(current_user)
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

@bp.route('/api/teacher/active-batches', methods=['GET'])
@login_required
def active_batches():
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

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


def _teacher_fee_or_error(ledger_id):
    """(fee, None) if this teacher may handle the fee, else (None, response)."""
    if current_user.role != 'teacher':
        return None, ("Unauthorized", 403)
    fee = FeeLedger.query.get_or_404(ledger_id)
    if not DataScopingService.can_manage(current_user, CourseClass, fee.class_id):
        return None, ("Unauthorized", 403)
    return fee, None


def _family_email(fee):
    """An address a person reads, or None. Code-and-PIN logins have a made-up one."""
    child = fee.child
    for user in (child.parent if child else None, fee.student_user, child.student_user if child else None):
        address = (user.username or '') if user else ''
        if '@' in address and not re.match(r'student_\d+@', address):
            return address
    return None


def _email_reminder(fee, address):
    child = fee.child
    return send_smart_email(
        address,
        f"Fee Reminder: {fee.month_year} - The Tutor Track",
        "fee_reminder",
        record=fee,
        # The family link opens without a login.
        payment_url=portal_link(child) if child else public_url('student.pay_fee', ledger_id=fee.id),
        tutor=current_user,
    )


@bp.route('/ledger')
@login_required
def teacher_ledger():
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    return render_template('teacher_ledger.html', **fee_overview(current_user))


_UPI_ID = re.compile(r'[A-Za-z0-9._-]{2,}@[A-Za-z][A-Za-z0-9.-]+')


@bp.route('/teacher/save_fee_settings', methods=['POST'])
@login_required
def save_fee_settings():
    """Save the UPI ID and/or monthly fees. Only what the form sends is changed."""
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    back = redirect(url_for('teacher_api.teacher_ledger'))

    old_upi = current_user.upi_id
    new_upi = old_upi
    if 'upi_id' in request.form:
        new_upi = request.form['upi_id'].strip() or None
        if new_upi and (len(new_upi) > 100 or not _UPI_ID.fullmatch(new_upi)):
            flash('That UPI ID does not look right. It should look like name@okaxis.', 'error')
            return back

    wanted = {}
    if request.form.get('class_id'):
        wanted[safe_int(request.form.get('class_id'))] = request.form.get('monthly_fee', '')
    for field, value in request.form.items():
        if field.startswith('fee_'):
            wanted[safe_int(field[4:])] = value
    for class_id, value in wanted.items():
        course = db.session.get(CourseClass, class_id) if class_id else None
        if not course or not DataScopingService.can_manage(current_user, CourseClass, course.id):
            continue
        amount = safe_int(value.strip() or 0)
        if amount is None or not 0 <= amount <= MAX_FEE:
            db.session.rollback()
            flash(f'Please write the monthly fee as a plain number, up to {rupees(MAX_FEE)}.', 'error')
            return back
        course.monthly_fee = amount

    current_user.upi_id = new_upi
    if safe_commit('Saved.') and new_upi != old_upi:
        # Same warning email as the profile page: this is where money goes.
        from blueprints.pages import _send_upi_change_alert
        _send_upi_change_alert(current_user, old_upi, new_upi)
    return back


def _reminded_fee():
    return f"fee-reminder:{(request.view_args or {}).get('ledger_id') or (request.view_args or {}).get('fee_id')}"


@bp.route('/fee/remind/<int:ledger_id>', methods=['POST'])
@limiter.limit("60 per hour")
@limiter.shared_limit("3 per day", scope="fee-reminder", key_func=_reminded_fee)
@login_required
def remind_fee(ledger_id):
    fee, error = _teacher_fee_or_error(ledger_id)
    if error:
        return error
    address = _family_email(fee)
    if fee.status != 'unpaid':
        flash('No reminder needed. This fee is already paid or waiting for you to confirm.', 'info')
    elif not address:
        flash('We have no email address for this family. Use the "Open WhatsApp" button instead.', 'error')
    elif _email_reminder(fee, address):
        flash(f'A reminder email is on its way to {address}.', 'success')
    else:
        flash('The email could not be sent. Use the "Open WhatsApp" button instead.', 'error')
    return redirect(url_for('teacher_api.teacher_ledger'))


@bp.route('/teacher/generate_dues', methods=['POST'])
@login_required
def generate_dues():
    """Create this month's fees for one class, or for all of them. Messages nobody."""
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    back = redirect(url_for('teacher_api.teacher_ledger'))
    chosen = request.form.get('class_id')
    if chosen == 'all':
        # "All" means the classes I teach, not every class of the institute.
        courses = [c for c in DataScopingService.scope_courses(current_user).all() if c.user_id == current_user.id]
    else:
        class_id = safe_int(chosen)
        if not class_id:
            flash('Please choose a class.', 'error')
            return back
        course = CourseClass.query.get_or_404(class_id)
        if not DataScopingService.can_manage(current_user, CourseClass, course.id):
            return "Unauthorized", 403
        courses = [course]

    created, problems = 0, []
    for course in courses:
        label = f"Class {course.grade_level} {course.subject}"
        result = raise_classroom_fee_request(course, current_user, send_whatsapp=False)
        created += result['created_count']
        if result['error']:
            problems.append(f"{label}: {result['error']}")
    month = current_fee_month()
    if created:
        flash(
            f"{created} fee{'s' if created != 1 else ''} created for {month}. No message was sent. "
            'Use "Open WhatsApp" to remind a parent.', 'success')
    elif not problems:
        flash(f"Everyone already has a fee for {month}. Nothing was added.", 'info')
    for problem in problems:
        flash(problem, 'error')
    return back


@bp.route('/teacher/confirm_payment/<int:ledger_id>', methods=['POST'])
@login_required
def confirm_payment(ledger_id):
    """The teacher has seen the money a parent said they paid."""
    fee, error = _teacher_fee_or_error(ledger_id)
    if error:
        return error
    # VULN-04: this button only answers a claim. Money that arrived without
    # one goes through mark_paid, where the teacher says how it was paid.
    if fee.status != 'claimed_paid':
        flash('Payment can only be confirmed after the parent has claimed it.', 'error')
        return redirect(url_for('teacher_api.teacher_ledger'))
    name = fee.child_name
    ok, message = verify_or_record_payment(fee.id, current_user, 'confirm', payment_method='upi')
    flash(f'{message[:-1]} ({name}). The receipt is under "Paid".' if ok else message, 'success' if ok else 'error')
    return redirect(url_for('teacher_api.teacher_ledger'))


@bp.route('/teacher/reject_payment/<int:ledger_id>', methods=['POST'])
@login_required
def reject_payment(ledger_id):
    """The money did not arrive, or was marked paid by mistake."""
    fee, error = _teacher_fee_or_error(ledger_id)
    if error:
        return error
    name, month = fee.child_name, fee.month_year
    ok, message = verify_or_record_payment(fee.id, current_user, 'reject')
    flash(f"{name}'s {month} fee is back under \"Not paid yet\"." if ok else message, 'success' if ok else 'error')
    return redirect(url_for('teacher_api.teacher_ledger'))


@bp.route('/teacher/mark_paid', methods=['POST'])
@login_required
def mark_paid():
    """The teacher received money directly, for one or more months of a child."""
    if current_user.role != 'teacher':
        return "Unauthorized", 403
    back = redirect(url_for('teacher_api.teacher_ledger'))
    ledger_ids = request.form.getlist('ledger_id', type=int)
    method = request.form.get('payment_method')
    if not ledger_ids:
        flash('Please tick at least one month.', 'error')
        return back
    if method not in ('cash', 'upi', 'bank'):
        flash('Please choose how the fee was paid.', 'error')
        return back
    paid, problems = record_payments(ledger_ids, current_user, method)
    if paid:
        total = rupees(sum(f.amount_due or 0 for f in paid))
        flash(f'{total} marked as paid for {paid[0].child_name}. The receipt is under "Paid".', 'success')
    elif not problems:
        flash('That was already marked as paid.', 'info')
    if problems:
        flash('Some months could not be saved. Please check and try again.', 'error')
    return back


@bp.route('/api/ledger/remind/<int:fee_id>', methods=['POST'])
@limiter.limit("60 per hour")
@limiter.shared_limit("3 per day", scope="fee-reminder", key_func=_reminded_fee)
@login_required
def api_remind_fee(fee_id):
    """Remind one family by email and WhatsApp. Says what was really sent."""
    if current_user.role != 'teacher':
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403

    fee = FeeLedger.query.get_or_404(fee_id)
    # C4 FIX: verify teacher owns this course before sending reminders
    if not DataScopingService.can_manage(current_user, CourseClass, fee.class_id):
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    if fee.status != 'unpaid':
        return jsonify({'success': False, 'message': 'No reminder needed: this fee is already paid or waiting for you.'})

    address = _family_email(fee)
    emailed = bool(address and _email_reminder(fee, address))

    whatsapped = False
    child = fee.child
    if child and child.parent_phone:
        whatsapped, _ = nudge_student_fee(fee.id, current_user)

    ways = [w for w, done in (('WhatsApp', whatsapped), ('email', emailed)) if done]
    message = f"Reminder sent by {' and '.join(ways)}." if ways else (
        'No reminder was sent. Use the "Open WhatsApp" button to message the parent yourself.')
    return jsonify({
        'success': bool(ways), 'message': message, 'emailed': emailed, 'whatsapp_sent': whatsapped,
        'wa_url': reminder_chat_link(child, fee.course, [fee]),
    })


@bp.route('/api/v1/reports/dispatch-monthly', methods=['POST'])
@login_required
@limiter.limit('10 per hour', key_func=lambda: f'user:{current_user.get_id()}')
def dispatch_monthly_reports():
    if current_user.role != 'teacher':
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    try:
        data = request.get_json(silent=True) or {}
        selected_students = data.get('students', None)

        # CourseClass.user_id is VARCHAR(36); User.id is INTEGER. Without
        # the cast Postgres throws: operator does not exist: character
        # varying = integer.
        from services.report_dispatch import (
            claim_report_run, dispatch_monthly_reports_for, dispatch_monthly_reports_in_background,
            release_report_run,
        )
        already_running = (jsonify({
            "success": False, "message": "Your reports are already being sent. Please wait for them to finish.",
        }), 409)
        from app.services.background import run_in_background, runs_inline

        # Reports take one AI call, one PDF and one send per student, far
        # longer than a request may run. Outside tests they go out in the
        # background and the teacher gets an answer at once (audit point 4).
        if not runs_inline():
            if selected_students is not None:
                # Bad input fails here, not later in the background.
                selected_students = [
                    {"id": int(st["id"]), "remark": st.get("remark")} for st in selected_students
                ]
            has_students = any(
                c.students or any(b.students for b in c.batches)
                for c in DataScopingService.scope_courses(current_user).all()
            )
            if not has_students:
                return jsonify({"success": False, "message": "Add a student to dispatch their monthly report"}), 400
            if not claim_report_run(current_user.id):
                return already_running
            run_in_background(dispatch_monthly_reports_in_background, current_user.id, selected_students)
            return jsonify({
                "success": True,
                "queued": True,
                "message": "Monthly reports are being prepared and sent. Parents will receive them over the next few minutes.",
            }), 202

        if not claim_report_run(current_user.id):
            return already_running
        teacher_id = current_user.id
        try:
            result = dispatch_monthly_reports_for(current_user, selected_students)
        finally:
            release_report_run(teacher_id)
        if result.get('error') == 'no_students':
            return jsonify({"success": False, "message": "Add a student to dispatch their monthly report"}), 400
        dispatched = result['dispatched']
        remaining = result['remaining']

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
