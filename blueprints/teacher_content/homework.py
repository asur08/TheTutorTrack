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

from flask import (
    abort, current_app, flash, jsonify, redirect,
    render_template, request, url_for,
)
from flask_login import current_user, login_required

from app import (
    Batch, CourseClass, Enrollment, Homework, HomeworkStatus,
    StudentProfile, StudentRoster, db, send_smart_email, supabase_client,
)
from app.extensions import limiter
from app.helpers import _generate_family_code, safe_commit
from app.services import DataScopingService
from app.utils import ist_today
from services.enrollment_service import add_open_homework, ensure_profiles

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
        except Exception as exc:
            logger.warning("Supabase upload failed for homework file %s; falling back to local storage: %s", filename, exc)

    if not resource_url:
        upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'homework')
        os.makedirs(upload_dir, exist_ok=True)
        file.seek(0)
        # Two teachers can both upload "worksheet.pdf": keep both.
        filename = f"{file_hash[:16]}_{filename}"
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

    courses = DataScopingService.scope_courses(current_user).all()
    ensure_profiles(courses)
    batch_ids = [b.id for c in courses for b in c.batches]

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
        if not DataScopingService.can_manage(current_user, CourseClass, course.id):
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
            institute_id=batch.institute_id or course.institute_id,
        )
        db.session.add(hw)
        db.session.flush()

        for student in batch.students:
            db.session.add(HomeworkStatus(homework_id=hw.id, student_id=student.id))

        if not safe_commit(f'Homework "{title}" successfully assigned to {len(batch.students)} student(s)!'):
            return redirect(url_for('teacher_content.homework_and_assignments'))
        return redirect(url_for('teacher_content.homework_and_assignments'))

    from sqlalchemy.orm import joinedload

    all_homeworks = (
        Homework.query.filter(Homework.batch_id.in_(batch_ids))
        .options(joinedload(Homework.batch))  # F6: the page shows each batch name
        .order_by(Homework.due_date.desc())
        .all()
    )
    return render_template('homework.html', courses=courses, all_homeworks=all_homeworks)


def _outside_link(url) -> bool:
    """True for a normal web address on another site. Files uploaded here are
    opened by name, so a typed link to one would open somebody else's file."""
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ('http', 'https') and bool(parts.netloc) and '/uploads/' not in parts.path


@bp.route('/batch/<int:batch_id>/create_homework', methods=['POST'])
@limiter.limit("60 per hour")
@login_required
def create_homework(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    course = CourseClass.query.get_or_404(batch.course_class_id)
    if not DataScopingService.can_manage(current_user, CourseClass, course.id):
        abort(403)

    ensure_profiles(course)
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
    if resource_url and not _outside_link(resource_url):
        flash('Please use a full web link that starts with https://', 'danger')
        return redirect(url_for('teacher.view_course', course_id=batch.course_class_id))
    hw = Homework(
        batch_id=batch_id,
        title=title,
        description=description or None,
        due_date=due_date,
        resource_url=resource_url,
        institute_id=batch.institute_id or course.institute_id,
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
                f"New Homework: {title} - The Tutor Track",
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
@limiter.limit("60 per hour")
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
    if not DataScopingService.can_manage(current_user, CourseClass, course.id):
        return jsonify({"error": "Unauthorized"}), 403

    try:
        due_date = datetime.datetime.strptime(due_date_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({"error": "Invalid date format."}), 400
    ensure_profiles(course)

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
        institute_id=batch.institute_id or course.institute_id,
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
@login_required
def toggle_homework(status_id):
    from services.family_access import child_of, own_profiles

    hs = HomeworkStatus.query.get_or_404(status_id)
    # Ask the database, not the session: a student who left the class, or
    # whose login was reset, must lose this at once.
    if current_user.role == 'student':
        allowed = any(p.id == hs.student_id for p in own_profiles(current_user))
    else:
        allowed = child_of(current_user, hs.student_id) is not None
    if not allowed:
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

    # Students who log in with a family code are linked by student_user_id.
    # Looking at parent_id alone added the same child a second time.
    sp = StudentProfile.query.filter(
        StudentProfile.batch_id == hw.batch_id,
        db.or_(StudentProfile.student_user_id == current_user.id,
               StudentProfile.parent_id == current_user.id),
    ).first()
    if not sp:
        sp = StudentProfile(
            name=current_user.display_name or current_user.username.split('@')[0],
            batch_id=hw.batch_id,
            parent_id=current_user.id,
            family_access_code=_generate_family_code(),
            account_status='active',
            institute_id=batch.institute_id or course.institute_id,
        )
        db.session.add(sp)
        db.session.flush()
        add_open_homework(sp)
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
    """Homework still to be handed in. ``student_id`` is a *users* id here: it
    is the signed-in student, or one of a teacher's own students."""
    if current_user.id != student_id and current_user.role != 'teacher':
        return {"error": "Unauthorized"}, 403

    enrollments = Enrollment.query.filter_by(student_id=student_id, status='approved').all()
    if current_user.id != student_id:
        enrollments = [
            e for e in enrollments
            if DataScopingService.has_resource_access(current_user, CourseClass, e.class_id)
        ]
    done = {
        row.homework_id for row in db.session.query(HomeworkStatus.homework_id)
        .join(StudentProfile, StudentProfile.id == HomeworkStatus.student_id)
        .filter(
            HomeworkStatus.is_completed.is_(True),
            db.or_(StudentProfile.student_user_id == student_id,
                   StudentProfile.parent_id == student_id),
        )
    }
    today = ist_today()
    return {"pending_homework": [
        {
            'id': hw.id,
            'title': hw.title,
            'subject': enr.course.subject,
            'description': hw.description,
            'due_date': str(hw.due_date),
            'is_completed': hw.id in done,
        }
        for enr in enrollments
        for batch in enr.course.batches
        for hw in batch.homeworks
        if hw.due_date >= today
    ]}


@bp.route('/homework/<int:hw_id>/extend', methods=['POST'])
@login_required
def extend_homework(hw_id):
    from blueprints.teacher.assessments import extend_homework as _extend
    return _extend(hw_id)
