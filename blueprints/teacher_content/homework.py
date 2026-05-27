"""
Homework routes: list/create homework, toggle completion, pending API.

Routes
------
GET/POST /homework                          homework_and_assignments
POST     /batch/<batch_id>/create_homework  create_homework
POST     /api/homework/create               api_create_homework
POST     /homework/<status_id>/toggle       toggle_homework
POST     /api/homework/<hw_id>/toggle       toggle_homework_api
GET      /api/homework/pending/<student_id> pending_homework_api
"""
import datetime
import os
import secrets

from flask import (
    abort, current_app, flash, jsonify, redirect,
    render_template, request, session, url_for,
)
from flask_login import current_user, login_required

from app import (
    Batch, CourseClass, Enrollment, Homework, HomeworkStatus,
    StudentProfile, StudentRoster, db, send_smart_email, supabase_client,
)
from app.helpers import safe_commit

from . import bp, logger


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _upload_homework_file(file):
    """Upload *file* to Supabase (or local fallback).

    Returns ``(resource_url, file_hash)`` tuple.  Either value may be ``None``
    on failure.
    """
    import hashlib
    from werkzeug.utils import secure_filename

    filename = secure_filename(file.filename)
    _, ext = os.path.splitext(filename)
    if ext.lower() not in current_app.config['ALLOWED_UPLOAD_EXTENSIONS']:
        return None, None, ext  # caller checks for ext sentinel

    file_bytes = file.read()
    file.seek(0)
    file_hash = hashlib.sha256(file_bytes).hexdigest()

    existing_hw = Homework.query.filter_by(file_hash=file_hash).first()
    if existing_hw and existing_hw.resource_url:
        return existing_hw.resource_url, file_hash, None

    resource_url = None
    if supabase_client:
        try:
            supabase_path = f"{file_hash}/{filename}"
            supabase_client.storage.from_(
                current_app.config['SUPABASE_HOMEWORK_BUCKET']
            ).upload(
                path=supabase_path,
                file=file_bytes,
                file_options={"content-type": file.content_type or "application/octet-stream"},
            )
            res_signed = supabase_client.storage.from_(
                current_app.config['SUPABASE_HOMEWORK_BUCKET']
            ).create_signed_url(path=supabase_path, expires_in=31536000)
            if isinstance(res_signed, dict) and "signedURL" in res_signed:
                resource_url = res_signed["signedURL"]
            elif isinstance(res_signed, str):
                resource_url = res_signed
            else:
                res_pub = supabase_client.storage.from_(
                    current_app.config['SUPABASE_HOMEWORK_BUCKET']
                ).get_public_url(supabase_path)
                resource_url = res_pub if isinstance(res_pub, str) else res_pub.get("publicURL")
        except Exception:
            logger.exception("Supabase upload failed for homework file %s", filename)

    if not resource_url:
        upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'homework')
        os.makedirs(upload_dir, exist_ok=True)
        file.seek(0)
        file.save(os.path.join(upload_dir, filename))
        resource_url = f'/uploads/homework/{filename}'

    return resource_url, file_hash, None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@bp.route('/homework', methods=['GET', 'POST'])
@login_required
def homework_and_assignments():
    if current_user.role != 'teacher':
        abort(403)

    courses = CourseClass.query.filter(
        db.cast(CourseClass.user_id, db.String) == str(current_user.id)
    ).all()
    batch_ids = [b.id for c in courses for b in c.batches]

    # Auto-cleanup: remove homework older than 30 days
    from datetime import date, timedelta
    thirty_days_ago = date.today() - timedelta(days=30)
    old_hws = Homework.query.filter(Homework.due_date <= thirty_days_ago).all()
    for old in old_hws:
        if old.file_hash:
            other = Homework.query.filter(
                Homework.file_hash == old.file_hash, Homework.id != old.id
            ).first()
            if not other and supabase_client:
                try:
                    import re
                    match = re.search(r'homework-materials/([^?]+)', old.resource_url or '')
                    if match:
                        supa_path = match.group(1)
                        supabase_client.storage.from_(
                            current_app.config['SUPABASE_HOMEWORK_BUCKET']
                        ).remove([supa_path])
                except Exception:
                    pass
        HomeworkStatus.query.filter_by(homework_id=old.id).delete()
        db.session.delete(old)
    if old_hws:
        safe_commit()  # non-blocking cleanup

    if request.method == 'POST':
        batch_id = request.form.get('batch_id')
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        due_date_str = request.form.get('due_date', '').strip()
        topic_name = request.form.get('topic_name', '').strip()

        if not batch_id or not title or not due_date_str:
            flash('All required fields must be filled out.', 'error')
            return redirect(url_for('teacher_content.homework_and_assignments'))

        batch = Batch.query.get_or_404(batch_id)
        course = CourseClass.query.get_or_404(batch.course_class_id)
        if str(course.user_id) != str(current_user.id):
            abort(403)

        try:
            due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid date format.', 'error')
            return redirect(url_for('teacher_content.homework_and_assignments'))

        resource_url = None
        file_hash = None
        if 'additional_material' in request.files:
            file = request.files['additional_material']
            if file and file.filename != '':
                resource_url, file_hash, bad_ext = _upload_homework_file(file)
                if bad_ext is not None:
                    flash(
                        f'File type "{bad_ext}" is not allowed. '
                        f'Accepted: {", ".join(sorted(current_app.config["ALLOWED_UPLOAD_EXTENSIONS"]))}',
                        'error',
                    )
                    return redirect(url_for('teacher_content.homework_and_assignments'))

        hw = Homework(
            batch_id=batch.id,
            title=title,
            description=description or None,
            due_date=due_date,
            resource_url=resource_url or None,
            topic_name=topic_name or None,
            file_hash=file_hash,
        )
        db.session.add(hw)
        db.session.flush()

        for student in batch.students:
            db.session.add(HomeworkStatus(homework_id=hw.id, student_id=student.id))

        if not safe_commit(f'Homework "{title}" successfully assigned to {len(batch.students)} student(s)!'):
            return redirect(url_for('teacher_content.homework_and_assignments'))
        return redirect(url_for('teacher_content.homework_and_assignments'))

    all_homeworks = (
        Homework.query.filter(Homework.batch_id.in_(batch_ids))
        .order_by(Homework.due_date.desc())
        .all()
    )
    return render_template('homework.html', courses=courses, all_homeworks=all_homeworks)


@bp.route('/batch/<int:batch_id>/create_homework', methods=['POST'])
@login_required
def create_homework(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if str(course.user_id) != str(current_user.id):
        abort(403)

    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    due_date_str = request.form.get('due_date', '').strip()
    if not title or not due_date_str:
        flash('Title and due date are required.', 'danger')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    try:
        due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
    except ValueError:
        flash('Invalid date format.', 'danger')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))

    resource_url = request.form.get('resource_url', '').strip() or None
    hw = Homework(
        batch_id=batch_id,
        title=title,
        description=description or None,
        due_date=due_date,
        resource_url=resource_url,
    )
    db.session.add(hw)
    db.session.flush()

    notify_parents = request.form.get('notify_parents') == 'on'
    notified_count = 0
    for student in batch.students:
        db.session.add(HomeworkStatus(homework_id=hw.id, student_id=student.id))
        if notify_parents and student.parent and student.parent.username:
            send_smart_email(
                student.parent.username,
                f"New Homework: {title} - TutorTrack AI",
                "homework_assigned",
                homework=hw,
                student=student,
                batch=batch,
                course=course,
            )
            notified_count += 1

    msg = f'Homework "{title}" assigned to {len(batch.students)} student(s).'
    if notify_parents:
        msg += f' {notified_count} parent(s) notified via email.'
    if not safe_commit(msg):
        pass  # safe_commit flashes error
    return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))


@bp.route('/api/homework/create', methods=['POST'])
@login_required
def api_create_homework():
    if current_user.role != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    if request.is_json:
        data = request.get_json() or {}
        batch_id = data.get('batch_id')
        title = data.get('title', '').strip()
        description = data.get('description', '').strip()
        due_date_str = data.get('due_date', '').strip()
        topic_name = data.get('topic_name', '').strip()
    else:
        batch_id = request.form.get('batch_id')
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        due_date_str = request.form.get('due_date', '').strip()
        topic_name = request.form.get('topic_name', '').strip()

    if not batch_id or not title or not due_date_str:
        return jsonify({"error": "All required fields must be filled out."}), 400

    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if str(course.user_id) != str(current_user.id):
        return jsonify({"error": "Unauthorized"}), 403

    try:
        due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({"error": "Invalid date format."}), 400

    resource_url = None
    file_hash = None
    if 'additional_material' in request.files:
        file = request.files['additional_material']
        if file and file.filename != '':
            resource_url, file_hash, bad_ext = _upload_homework_file(file)
            if bad_ext is not None:
                return jsonify({
                    "error": (
                        f'File type "{bad_ext}" is not allowed. '
                        f'Accepted: {", ".join(sorted(current_app.config["ALLOWED_UPLOAD_EXTENSIONS"]))}'
                    )
                }), 400

    hw = Homework(
        batch_id=batch.id,
        title=title,
        description=description or None,
        due_date=due_date,
        resource_url=resource_url or None,
        topic_name=topic_name or None,
        file_hash=file_hash,
    )
    db.session.add(hw)
    db.session.flush()

    for student in batch.students:
        db.session.add(HomeworkStatus(homework_id=hw.id, student_id=student.id))

    if not safe_commit():
        return jsonify({"error": "Failed to save homework"}), 500

    return jsonify({
        "success": True,
        "message": f'Homework "{title}" successfully assigned to {len(batch.students)} student(s)!',
        "homework_id": hw.id,
    }), 201


@bp.route('/homework/<int:status_id>/toggle', methods=['POST'])
def toggle_homework(status_id):
    # H2 FIX: manual CSRF validation for PIN-session students who bypass
    # @login_required (which normally triggers Flask-WTF enforcement).
    if not current_user.is_authenticated:
        from flask_wtf.csrf import validate_csrf
        try:
            validate_csrf(
                request.form.get('csrf_token') or request.headers.get('X-CSRFToken')
            )
        except Exception:
            return {'error': 'CSRF validation failed'}, 403

    student_profile_id = session.get('student_profile_id')
    if not student_profile_id and current_user.is_authenticated:
        sp = StudentProfile.query.filter_by(parent_id=current_user.id).first()
        if sp:
            student_profile_id = sp.id
    if not student_profile_id:
        return {'error': 'Unauthorized'}, 401

    hs = HomeworkStatus.query.get_or_404(status_id)
    if hs.student_id != student_profile_id:
        return {'error': 'Forbidden'}, 403

    hs.is_completed = not hs.is_completed
    if not safe_commit():
        return {'error': 'Failed to save'}, 500
    return {'is_completed': hs.is_completed}, 200


@bp.route('/api/homework/<int:hw_id>/toggle', methods=['POST'])
@login_required
def toggle_homework_api(hw_id):
    if current_user.role != 'student':
        return {"error": "Unauthorized"}, 403

    hw = Homework.query.get_or_404(hw_id)

    # H3 FIX: verify enrollment/roster before auto-creating StudentProfile.
    # Without this, any student who knows a homework ID can inject themselves
    # into an arbitrary batch.
    batch = Batch.query.get_or_404(hw.batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    is_enrolled = (
        Enrollment.query.filter_by(
            student_id=current_user.id, class_id=course.id, status='approved'
        ).first() is not None
    )
    teacher_id = int(course.user_id) if course.user_id and str(course.user_id).isdigit() else None
    is_rostered = (
        StudentRoster.query.filter_by(
            student_id=current_user.id, teacher_id=teacher_id
        ).first() is not None
    )
    is_linked = current_user.linked_batch_id == hw.batch_id
    if not (is_enrolled or is_rostered or is_linked):
        return {"error": "You are not enrolled in this class"}, 403

    sp = StudentProfile.query.filter_by(parent_id=current_user.id, batch_id=hw.batch_id).first()
    if not sp:
        import string
        code = ''.join(
            secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6)
        )
        sp = StudentProfile(
            name=current_user.display_name or current_user.username.split('@')[0],
            batch_id=hw.batch_id,
            parent_id=current_user.id,
            family_access_code=code,
            account_status='active',
        )
        db.session.add(sp)
        if not safe_commit():
            return {"error": "Failed to create student profile"}, 500

    hs = HomeworkStatus.query.filter_by(homework_id=hw.id, student_id=sp.id).first()
    if not hs:
        hs = HomeworkStatus(homework_id=hw.id, student_id=sp.id, is_completed=False)
        db.session.add(hs)
        if not safe_commit():
            return {"error": "Failed to create homework status"}, 500

    hs.is_completed = not hs.is_completed
    if not safe_commit():
        return {"error": "Failed to toggle homework"}, 500
    return {"success": True, "is_completed": hs.is_completed}


@bp.route('/api/homework/pending/<int:student_id>')
@login_required
def pending_homework_api(student_id):
    if current_user.id != student_id and current_user.role != 'teacher':
        return {"error": "Unauthorized"}, 403

    today = datetime.date.today()
    enrollments = Enrollment.query.filter_by(student_id=student_id, status='approved').all()
    pending = []
    for enr in enrollments:
        for batch in enr.course.batches:
            for hw in batch.homeworks:
                if hw.due_date >= today:
                    stat = HomeworkStatus.query.filter_by(
                        homework_id=hw.id, student_id=student_id
                    ).first()
                    is_completed = stat.is_completed if stat else False
                    pending.append({
                        'id': hw.id,
                        'title': hw.title,
                        'subject': enr.course.subject,
                        'description': hw.description,
                        'due_date': str(hw.due_date),
                        'is_completed': is_completed,
                    })
    return {"pending_homework": pending}
