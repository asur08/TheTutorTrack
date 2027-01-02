"""Authenticated file-serving blueprint.

Files stored in ``instance/uploads/<category>/`` are NOT publicly accessible.
This blueprint serves them only to authorised users via
``/uploads/<category>/<filename>``.

Access rules:
- Superadmins: unrestricted.
- Teachers: files of their own classes and their institute's classes.
- Students and parents: files of the classes the child is in.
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

    from app.services import DataScopingService
    role = getattr(current_user, "role", None)

    if category == "homework":
        from app.models.assessment import Homework
        from app.models.course import CourseClass
        from app.models.student import StudentProfile

        # SEC-L10: exact file-name match (no "contains", no SQL wildcards).
        # The same file can be attached to several homeworks.
        for hw in Homework.query.filter(
            Homework.resource_url.endswith("/" + filename, autoescape=True)
        ):
            course = hw.batch.course_class
            if role == "teacher":
                allowed = DataScopingService.has_resource_access(
                    current_user, CourseClass, course.id
                )
            elif role == "parent":
                allowed = StudentProfile.query.filter(
                    StudentProfile.parent_id == current_user.id,
                    StudentProfile.batch_id == hw.batch_id,
                ).first() is not None
            else:
                allowed = DataScopingService.is_family_of_course(current_user, course)
            if allowed:
                return True
        return False

    elif category == "study_materials":
        from app.models.course import CourseClass
        from app.models.misc import StudyResource

        res = StudyResource.query.filter(
            StudyResource.file_path.endswith(os.sep + filename, autoescape=True)
        ).first()
        if res is None:
            return False

        # A file can be shared with several classes. Files uploaded before
        # course_id was saved only have the shared list.
        courses = {c.id: c for c in [res.course, *res.assigned_courses] if c is not None}
        if role == "teacher":
            return any(
                DataScopingService.has_resource_access(current_user, CourseClass, course_id)
                for course_id in courses
            )
        return any(
            DataScopingService.is_family_of_course(current_user, c) for c in courses.values()
        )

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
