"""
Batch management routes.

Covers: view_batch, create_batch, api_create_batch, edit_batch,
        delete_batch, reset_batch, toggle_dormant, buy_extension.
"""
import datetime

from flask import render_template, request, redirect, url_for, flash, jsonify, abort
from flask_login import login_required, current_user

from app import Batch, CourseClass, DashboardBatch, SyllabusTopic, Topic, db
from app.services import DataScopingService
from app.helpers import queue_analytics_event, safe_commit
from app.utils import ist_today
from services import enrollment_service
from . import bp

DORMANT_DAYS_A_YEAR = 14


@bp.route('/batch/<int:batch_id>')
@login_required
def view_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.has_resource_access(current_user, Batch, batch.id):
        abort(403)
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id, batch_id=batch.id))


@bp.route('/course/<int:course_id>/create_batch', methods=['POST'])
@login_required
def create_batch(course_id):
    if current_user.role != 'teacher':
        abort(403)
    course = CourseClass.query.get_or_404(course_id)
    if not DataScopingService.can_manage(current_user, CourseClass, course.id):
        abort(403)

    from app.plan_limits import can_create_course
    allowed, reason = can_create_course(current_user)
    if not allowed:
        flash(reason, 'error')
        return redirect(url_for('teacher.view_course', course_id=course_id))

    batch_name = request.form.get('batch_name', '').strip()
    grade = request.form.get('grade') or request.form.get('grade_level') or str(course.grade_level)
    subject = request.form.get('subject') or course.subject

    if not batch_name:
        flash('Batch name is required.', 'error')
        return redirect(url_for('teacher.view_course', course_id=course_id))

    # A5 FIX: dual-write Batch + DashboardBatch atomically.
    try:
        new_batch = Batch(name=batch_name, course_class_id=course_id, institute_id=course.institute_id)
        db.session.add(new_batch)
        db.session.flush()

        db_batch = DashboardBatch(teacher_id=current_user.id, batch_name=batch_name, subject=subject)
        db.session.add(db_batch)
        db.session.flush()
    except Exception:
        db.session.rollback()
        raise

    from utils.curriculum_data import NCERT_SYLLABUS
    chapters = NCERT_SYLLABUS.get(str(grade), {}).get(subject, [])

    if chapters:
        topics_to_insert = []
        for idx, ch in enumerate(chapters):
            topics_to_insert.append(SyllabusTopic(
                batch_id=new_batch.id,
                topic_name=ch,
                status='Not Started',
                planned_hours=0,
                taught_hours=0,
                order_index=idx + 1
            ))
        db.session.add_all(topics_to_insert)

    if not safe_commit('Batch created successfully. Official NCERT Syllabus imported.'):
        return redirect(url_for('teacher.view_course', course_id=course_id))
    is_first = DataScopingService.scope_batches(current_user).count() == 1
    queue_analytics_event(
        "batch_created",
        {"is_first_batch": is_first, "grade": str(grade), "subject": subject},
    )
    return redirect(url_for('teacher.view_course', course_id=course_id))


@bp.route('/api/batches/create', methods=['POST'])
@login_required
def api_create_batch():
    if current_user.role != 'teacher':
        return jsonify({'error': 'Unauthorized'}), 403

    if request.is_json:
        payload = request.get_json(silent=True) or {}
    else:
        payload = request.form

    grade = str(payload.get('grade') or payload.get('grade_level') or '').strip()
    subject = str(payload.get('subject') or '').strip()
    batch_name = str(payload.get('batch_name') or '').strip()

    if not batch_name:
        if request.is_json:
            return jsonify({'error': 'Batch name is required.'}), 400
        else:
            flash('Batch name is required.', 'error')
            return redirect(request.referrer or url_for('dashboard'))

    # A colleague's class with the same name is not this teacher's to change.
    course = next((c for c in DataScopingService.scope_courses(current_user).filter(
        CourseClass.grade_level == (int(grade) if grade.isdigit() else 11),
        CourseClass.subject == subject
    ) if DataScopingService.can_manage(current_user, CourseClass, c.id)), None)
    if not course:
        from app.plan_limits import can_create_course
        allowed, reason = can_create_course(current_user)
        if not allowed:
            if request.is_json:
                return jsonify({'error': reason}), 402
            flash(reason, 'error')
            return redirect(request.referrer or url_for('dashboard'))
        course = CourseClass(user_id=current_user.id, grade_level=int(grade) if grade.isdigit() else 11, subject=subject, institute_id=current_user.primary_institute_id)
        db.session.add(course)
        db.session.flush()

    # A5 FIX: same atomic dual-write pattern as the form-based handler.
    try:
        new_batch = Batch(name=batch_name, course_class_id=course.id, institute_id=course.institute_id)
        db.session.add(new_batch)
        db.session.flush()

        batch_id = new_batch.id

        db_batch = DashboardBatch(teacher_id=current_user.id, batch_name=batch_name, subject=subject)
        db.session.add(db_batch)
        db.session.flush()
    except Exception:
        db.session.rollback()
        raise

    from utils.curriculum_data import NCERT_SYLLABUS
    chapters = NCERT_SYLLABUS.get(grade, {}).get(subject, [])

    if chapters:
        topics_to_insert = []
        for idx, ch in enumerate(chapters):
            topics_to_insert.append(SyllabusTopic(
                batch_id=batch_id,
                topic_name=ch,
                status='Not Started',
                planned_hours=0,
                taught_hours=0,
                order_index=idx + 1
            ))
        db.session.add_all(topics_to_insert)

    if not safe_commit():
        if request.is_json:
            return jsonify({'error': 'Database error. Please try again.'}), 500
        flash('An error occurred. Please try again.', 'error')
        return redirect(request.referrer or url_for('dashboard'))

    if request.is_json:
        return jsonify({
            'success': True,
            'message': 'Batch created successfully. Official NCERT Syllabus imported.',
            'batch_id': batch_id
        }), 201
    else:
        is_first = DataScopingService.scope_batches(current_user).count() == 1
        queue_analytics_event(
            "batch_created",
            {"is_first_batch": is_first, "grade": grade, "subject": subject},
        )
        flash('Batch created successfully. Official NCERT Syllabus imported.', 'success')
        return redirect(url_for('teacher.view_course', course_id=course.id))


@bp.route('/batch/edit/<int:batch_id>', methods=['GET', 'POST'])
@login_required
def edit_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.can_manage(current_user, Batch, batch.id):
        abort(403)
    if request.method == 'POST':
        name = request.form.get('batch_name', '').strip()
        if not name:
            flash('Batch name is required.', 'error')
            return redirect(url_for('teacher.edit_batch', batch_id=batch_id))
        batch.name = name
        if not safe_commit('Batch updated.'):
            return redirect(url_for('teacher.edit_batch', batch_id=batch_id))
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    return render_template('edit_batch.html', batch=batch)


@bp.route('/batch/delete/<int:batch_id>', methods=['POST'])
@login_required
def delete_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    course_id = batch.course_class_id
    if not DataScopingService.can_manage(current_user, Batch, batch.id):
        abort(403)
    kept = enrollment_service.fees_block(Batch.id == batch_id)
    if kept and request.form.get('confirm_fees') != '1':
        flash(kept, 'error')
        return redirect(url_for('teacher.edit_batch', batch_id=batch_id))
    if enrollment_service.delete_batch(batch_id):
        flash('Batch and all its data deleted.', 'success')
    else:
        flash('We could not delete this batch. Please try again.', 'error')
    return redirect(url_for('teacher.view_course', course_id=course_id))


@bp.route('/batch/reset/<int:batch_id>', methods=['POST'])
@login_required
def reset_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.can_manage(current_user, Batch, batch.id):
        abort(403)
    # Wipe all sessions + attendance (attendance cascades from ClassSession)
    for session in list(batch.sessions):
        db.session.delete(session)
    # Reset syllabus completion flags for this course
    Topic.query.filter_by(course_id=batch.course_class_id).update(
        {'is_completed': False}, synchronize_session=False)
    # Optional grade promotion
    if request.form.get('grade_bump') == '1':
        batch.course_class.grade_level += 1
    if not safe_commit('Batch reset for new year. Attendance cleared and syllabus reset.'):
        return redirect(url_for('teacher.edit_batch', batch_id=batch_id))
    return redirect(url_for('teacher.edit_batch', batch_id=batch_id))


@bp.route('/batches/<int:batch_id>/toggle-dormant', methods=['POST'])
@login_required
def toggle_dormant(batch_id):
    if current_user.role != 'teacher':
        flash('Unauthorized access.', 'error')
        return redirect(url_for('dashboard'))
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.can_manage(current_user, Batch, batch.id):
        abort(403)

    is_dormant = request.form.get('is_dormant') == '1'
    dormant_until_str = request.form.get('dormant_until')

    if is_dormant:
        if not dormant_until_str:
            flash('Please select a valid "Dormant Until" date.', 'error')
            return redirect(url_for('teacher.edit_batch', batch_id=batch.id))

        try:
            dormant_until = datetime.datetime.strptime(dormant_until_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid date format.', 'error')
            return redirect(url_for('teacher.edit_batch', batch_id=batch.id))

        # A batch can be paused for 14 days a year in all. (It also used to
        # demand at least 15 days at a time, which can never fit in 14.) A
        # longer date is cut to the days that are left.
        today = ist_today()
        days = (dormant_until - today).days
        if days < 1:
            flash('Pick a date after today.', 'error')
            return redirect(url_for('teacher.edit_batch', batch_id=batch.id))

        used = batch.dormant_allowance_used or 0
        if batch.is_dormant and batch.dormant_until and batch.dormant_until > today:
            # Changing the date of a pause: give back the days not used yet.
            used = max(0, used - (batch.dormant_until - today).days)
        left = DORMANT_DAYS_A_YEAR - used
        if left <= 0:
            flash('This batch has used all its 14 pause days for the year.', 'error')
            return redirect(url_for('teacher.edit_batch', batch_id=batch.id))

        if days > left:
            days = left
            dormant_until = today + datetime.timedelta(days=days)
            flash(f'Only {left} pause days are left, so the batch restarts on '
                  f'{dormant_until.strftime("%d %b %Y")}.', 'info')
        batch.is_dormant = True
        batch.dormant_until = dormant_until
        batch.dormant_allowance_used = used + days
    else:
        batch.is_dormant = False
        batch.dormant_until = None

    if not safe_commit('Batch dormant mode settings saved successfully.'):
        return redirect(url_for('teacher.edit_batch', batch_id=batch.id))
    return redirect(url_for('teacher.edit_batch', batch_id=batch.id))


@bp.route('/batches/<int:batch_id>/buy-extension', methods=['POST'])
@login_required
def buy_extension(batch_id):
    if current_user.role != 'teacher':
        flash('Unauthorized access.', 'error')
        return redirect(url_for('dashboard'))
    batch = Batch.query.get_or_404(batch_id)
    if not DataScopingService.can_manage(current_user, Batch, batch.id):
        abort(403)

    flash('More pause days cannot be bought in the app yet. Please write to '
          'support@thetutortrack.com and we will help.', 'info')
    return redirect(url_for('teacher.edit_batch', batch_id=batch.id))
