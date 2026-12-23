"""
Study-lab routes: class detail, study lab view, upload/delete resources.

Routes
------
GET  /class/<class_id>                    class_detail
GET  /class/<class_id>/study-lab          study_lab
POST /class/<class_id>/upload_resource    upload_resource
POST /resource/delete/<resource_id>       delete_resource
"""
import os
import uuid

from flask import (
    abort, current_app, flash, redirect, render_template, request, url_for,
)
from flask_login import current_user, login_required

from app import CourseClass, StudyResource, db
from app.helpers import safe_commit

from . import bp


@bp.route('/class/<int:class_id>')
@login_required
def class_detail(class_id):
    course = CourseClass.query.get_or_404(class_id)
    if current_user.role != 'teacher' or str(course.user_id) != str(current_user.id):
        return "Unauthorized", 403

    topics = course.topics
    covered = sum(1 for t in topics if t.is_completed)
    total_topics = len(topics)
    syllabus_pct = round(covered / total_topics * 100) if total_topics else 0
    total_students = sum(len(batch.students) for batch in course.batches)

    all_sessions = []
    for batch in course.batches:
        for s in batch.sessions:
            all_sessions.append({'session': s, 'batch': batch})
    all_sessions.sort(key=lambda x: x['session'].date, reverse=True)

    return render_template(
        'class_detail.html',
        course=course,
        topics=topics,
        covered=covered,
        total_topics=total_topics,
        syllabus_pct=syllabus_pct,
        total_students=total_students,
        all_sessions=all_sessions,
    )


def _student_in_class(user, course) -> bool:
    """True when a student account belongs to one of this class's batches."""
    from app.models.course import Batch, Enrollment
    from app.models.student import StudentProfile

    profile = (
        StudentProfile.query.join(Batch, StudentProfile.batch_id == Batch.id)
        .filter(
            Batch.course_class_id == course.id,
            db.or_(
                StudentProfile.student_user_id == user.id,
                StudentProfile.parent_id == user.id,
            ),
        )
        .first()
    )
    if profile is not None:
        return True
    return (
        Enrollment.query.filter_by(
            student_id=user.id, class_id=course.id, status="approved"
        ).first()
        is not None
    )


@bp.route('/class/<int:class_id>/study-lab')
@login_required
def study_lab(class_id):
    course = CourseClass.query.get_or_404(class_id)

    if current_user.role == 'teacher':
        if str(course.user_id) != str(current_user.id):
            abort(403)
    elif current_user.role == 'student':
        # Only students of this class (plan A9): any signed-in student could
        # open any class's Study Lab files before.
        if not _student_in_class(current_user, course):
            abort(403)
    else:
        abort(403)

    resources = (
        StudyResource.query
        .join(StudyResource.assigned_courses)
        .filter(CourseClass.id == class_id)
        .all()
    )

    other_classes = []
    if current_user.role == 'teacher':
        other_classes = CourseClass.query.filter(
            CourseClass.user_id == current_user.id,
            CourseClass.id != class_id,
        ).all()

    return render_template(
        'study_lab.html',
        course=course,
        resources=resources,
        other_classes=other_classes,
    )


@bp.route('/class/<int:class_id>/upload_resource', methods=['POST'])
@login_required
def upload_resource(class_id):
    course = CourseClass.query.get_or_404(class_id)
    if str(course.user_id) != str(current_user.id):
        abort(403)

    file = request.files.get('file')
    if not file or file.filename == '':
        flash('No file selected.', 'error')
        return redirect(url_for('teacher_content.study_lab', class_id=class_id))

    if not file.filename.lower().endswith('.pdf'):
        flash('Only PDF files are supported currently.', 'error')
        return redirect(url_for('teacher_content.study_lab', class_id=class_id))
    # SEC-L10: check the file really is a PDF, not just named like one.
    head = file.stream.read(5)
    file.stream.seek(0)
    if head != b'%PDF-':
        flash('That file is not a valid PDF.', 'error')
        return redirect(url_for('teacher_content.study_lab', class_id=class_id))

    other_class_ids = request.form.getlist('other_class_ids')
    target_class_ids = set([class_id] + [int(cid) for cid in other_class_ids if cid.isdigit()])

    import hashlib
    from werkzeug.utils import secure_filename

    file_bytes = file.read()
    file_hash = hashlib.sha256(file_bytes).hexdigest()
    file.seek(0)

    existing_resource = StudyResource.query.filter_by(file_hash=file_hash).first()
    if existing_resource:
        for target_id in target_class_ids:
            target_class = db.session.get(CourseClass, target_id)
            if target_class and target_class not in existing_resource.assigned_courses:
                existing_resource.assigned_courses.append(target_class)
        if not safe_commit(
            f'Found existing file "{existing_resource.title}". Assigned to selected classes.'
        ):
            pass  # safe_commit flashes error
    else:
        filename = secure_filename(file.filename)
        unique_filename = f"{uuid.uuid4().hex}_{filename}"
        upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'study_materials')
        os.makedirs(upload_dir, exist_ok=True)
        upload_path = os.path.join(upload_dir, unique_filename)
        file.save(upload_path)

        from utils.rag_engine import extract_text_from_pdf
        with open(upload_path, 'rb') as f:
            text = extract_text_from_pdf(f)

        resource = StudyResource(
            title=filename,
            file_path=upload_path,
            content_text=text,
            file_hash=file_hash,
        )
        for target_id in target_class_ids:
            target_class = db.session.get(CourseClass, target_id)
            if target_class:
                resource.assigned_courses.append(target_class)

        db.session.add(resource)
        if not safe_commit(
            f'Uploaded {filename}. AI has processed the text for Study Lab '
            f'across {len(target_class_ids)} classes.'
        ):
            pass  # safe_commit flashes error

    return redirect(url_for('teacher_content.study_lab', class_id=class_id))


@bp.route('/resource/delete/<int:resource_id>', methods=['POST'])
@login_required
def delete_resource(resource_id):
    res = StudyResource.query.get_or_404(resource_id)
    if res.course and str(res.course.user_id) != str(current_user.id):
        abort(403)

    if os.path.exists(res.file_path):
        os.remove(res.file_path)

    db.session.delete(res)
    if not safe_commit('Resource removed.'):
        pass  # safe_commit flashes error
    return redirect(url_for('teacher_content.study_lab', class_id=res.course_id))
