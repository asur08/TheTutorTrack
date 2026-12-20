"""Authenticated file-serving blueprint.

Files stored in ``instance/uploads/<category>/`` are NOT publicly accessible.
This blueprint serves them only to authorised users via
``/uploads/<category>/<filename>``.

Access rules:
- Superadmins: unrestricted.
- Teachers: may access files belonging to their own courses.
- Students: may access files for courses they are enrolled in.
- Everyone else: 403.
"""

from __future__ import annotations

import logging
import os

from flask import Blueprint, abort, current_app, send_from_directory
from flask_login import current_user, login_required


bp = Blueprint("uploads", __name__)
logger = logging.getLogger(__name__)

_ALLOWED_CATEGORIES = frozenset({"homework", "study_materials"})


def _user_may_access(category: str, filename: str) -> bool:
    """Return True if *current_user* is authorised to view this file."""
    if getattr(current_user, "is_superadmin", False):
        return True

    role = getattr(current_user, "role", None)

    if category == "homework":
        from app.models.assessment import Homework
        from app.models.course import Batch, CourseClass, Enrollment
        from app.extensions import db

        # SEC-L10: exact file-name match (no "contains", no SQL wildcards).
        hw = Homework.query.filter(
            Homework.resource_url.endswith("/" + filename, autoescape=True)
        ).first()
        if hw is None:
            return False

        batch = db.session.get(Batch, hw.batch_id)
        if batch is None:
            return False

        course = db.session.get(CourseClass, batch.course_class_id)
        if course is None:
            return False

        if role == "teacher" and course.user_id == current_user.id:
            return True

        if role == "student":
            enrolled = Enrollment.query.filter_by(
                student_id=current_user.id,
                class_id=course.id,
            ).first()
            return enrolled is not None

        if role == "parent":
            from app.models.student import StudentProfile
            child = StudentProfile.query.filter(
                StudentProfile.parent_id == current_user.id,
                StudentProfile.batch_id == batch.id,
            ).first()
            return child is not None

    elif category == "study_materials":
        from app.models.course import CourseClass, Enrollment
        from app.models.misc import StudyResource
        from app.extensions import db

        res = StudyResource.query.filter(
            StudyResource.file_path.endswith(os.sep + filename, autoescape=True)
        ).first()
        if res is None:
            return False

        course = db.session.get(CourseClass, res.course_id)
        if course is None:
            return False

        if role == "teacher" and course.user_id == current_user.id:
            return True

        if role == "student":
            enrolled = Enrollment.query.filter_by(
                student_id=current_user.id,
                class_id=course.id,
            ).first()
            return enrolled is not None

        if role == "parent":
            from app.models.student import StudentProfile
            batch_ids = [b.id for b in course.batches]
            if batch_ids:
                child = StudentProfile.query.filter(
                    StudentProfile.parent_id == current_user.id,
                    StudentProfile.batch_id.in_(batch_ids),
                ).first()
                return child is not None

    return False


@bp.route("/uploads/<category>/<filename>")
@login_required
def serve_upload(category: str, filename: str) -> object:
    """Serve an uploaded file after verifying ownership or enrollment.

    Only whitelisted *category* subdirectories are served to prevent
    directory-traversal attacks.  Access is restricted to:
    - the teacher who owns the parent course, or
    - a student enrolled in the parent course, or
    - a superadmin.
    """
    if category not in _ALLOWED_CATEGORIES:
        abort(404)

    # Path traversal protection
    import urllib.parse
    decoded_filename = urllib.parse.unquote(filename)
    if '/' in decoded_filename or '\\' in decoded_filename or '..' in decoded_filename:
        abort(400, "Invalid filename")

    upload_root = current_app.config.get(
        "UPLOAD_FOLDER",
        os.path.join(current_app.instance_path, "uploads"),
    )
    directory = os.path.abspath(os.path.join(upload_root, category))
    target_path = os.path.abspath(os.path.join(directory, filename))

    # Verify target_path is within directory
    if not target_path.startswith(directory + os.path.sep):
        abort(400, "Invalid path")

    if not os.path.isfile(target_path):
        abort(404)

    if not _user_may_access(category, filename):
        logger.warning(
            "Unauthorised file access attempt: user=%s category=%s file=%s",
            current_user.id,
            category,
            filename,
        )
        abort(403)

    return send_from_directory(directory, filename)
