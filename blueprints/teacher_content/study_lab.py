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
from app.extensions import limiter
from app.helpers import safe_commit
from app.services import DataScopingService

from . import bp


def _may_look(course) -> bool:
    return current_user.role in ('teacher', 'admin') and DataScopingService.has_resource_access(
        current_user, CourseClass, course.id
    )


def _may_teach(course) -> bool:
    return current_user.role in ('teacher', 'admin') and DataScopingService.can_manage(
        current_user, CourseClass, course.id
    )


@bp.route('/class/<int:class_id>')
@login_required
def class_detail(class_id):
    course = CourseClass.query.get_or_404(class_id)
    if not _may_look(course):
        abort(403)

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


@bp.route('/class/<int:class_id>/study-lab')
@login_required
def study_lab(class_id):
    course = CourseClass.query.get_or_404(class_id)

    if not _may_look(course) and not DataScopingService.is_family_of_course(current_user, course):
        abort(403)

    resources = (
        StudyResource.query
        .join(StudyResource.assigned_courses)
        .filter(CourseClass.id == class_id)
        .all()
    )

    other_classes = []
    if current_user.role == 'teacher':
        other_classes = [c for c in DataScopingService.scope_courses(current_user).filter(
            CourseClass.id != class_id,
        ) if _may_teach(c)]

    return render_template(
        'study_lab.html',
        course=course,
        resources=resources,
        other_classes=other_classes,
    )


@bp.route('/class/<int:class_id>/upload_resource', methods=['POST'])
@login_required
@limiter.limit('30 per hour', key_func=lambda: f'user:{current_user.get_id()}')
def upload_resource(class_id):
    course = CourseClass.query.get_or_404(class_id)
    if not _may_teach(course):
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

    # Every class picked must be one this teacher may use.
    targets = [course]
    for other_id in {int(c) for c in request.form.getlist('other_class_ids') if c.isdigit()} - {class_id}:
        other = db.session.get(CourseClass, other_id)
        if other is None or not _may_teach(other):
            abort(403)
        targets.append(other)

    import hashlib
    from werkzeug.utils import secure_filename

    file_bytes = file.read()
    file_hash = hashlib.sha256(file_bytes).hexdigest()
    file.seek(0)

    # Reuse a file this teacher already has. The same PDF uploaded by a
    # stranger stays theirs: sharing the row would let one delete the other's.
    existing_resource = next(
        (r for r in StudyResource.query.filter_by(file_hash=file_hash) if _may_change(r)), None
    )
    if existing_resource:
        for target in targets:
            if target not in existing_resource.assigned_courses:
                existing_resource.assigned_courses.append(target)
        safe_commit(f'"{existing_resource.title}" was already uploaded. It is now shared with the classes you picked.')
    else:
        filename = secure_filename(file.filename)
        unique_filename = f"{uuid.uuid4().hex}_{filename}"
        upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'study_materials')
        os.makedirs(upload_dir, exist_ok=True)
        upload_path = os.path.join(upload_dir, unique_filename)
        file.save(upload_path)

        from utils.rag_engine import extract_text_from_pdf
        text = extract_text_from_pdf(upload_path)

        resource = StudyResource(
            title=filename,
            course_id=course.id,
            file_path=upload_path,
            content_text=text,
            file_hash=file_hash,
        )
        resource.assigned_courses.extend(targets)

        db.session.add(resource)
        count = len(targets)
        safe_commit(f'{filename} uploaded for {count} class{"" if count == 1 else "es"}.')

    return redirect(url_for('teacher_content.study_lab', class_id=class_id))


def _may_change(res) -> bool:
    """Whoever teaches the class the file was uploaded for. Old rows don't say
    which class that was, so all the classes that use it must be theirs."""
    if res.course:
        return _may_teach(res.course)
    return bool(res.assigned_courses) and all(_may_teach(c) for c in res.assigned_courses)


@bp.route('/resource/delete/<int:resource_id>', methods=['POST'])
@login_required
def delete_resource(resource_id):
    res = StudyResource.query.get_or_404(resource_id)
    if not _may_change(res):
        abort(403)

    class_id = res.course_id or res.assigned_courses[0].id
    file_path = res.file_path
    res.assigned_courses.clear()
    db.session.delete(res)
    if safe_commit('File removed.') and file_path and os.path.exists(file_path):
        os.remove(file_path)
    return redirect(url_for('teacher_content.study_lab', class_id=class_id))
