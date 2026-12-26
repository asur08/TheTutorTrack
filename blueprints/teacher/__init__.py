"""
Teacher blueprint package.

Sub-modules register routes directly onto `bp` via `from . import bp`.
Import order matters: bp must be defined before sub-modules are imported.
"""
from flask import Blueprint, redirect, request, url_for
from flask_login import current_user

bp = Blueprint('teacher', __name__)


@bp.before_request
def require_approval():
    """A teacher waiting for approval sees only the dashboard, which says so."""
    if (
        current_user.is_authenticated
        and current_user.role == 'teacher'
        and not current_user.is_approved
        and request.endpoint != 'teacher.teacher_dashboard'
    ):
        return redirect(url_for('teacher.teacher_dashboard'))

from . import dashboard, classes, batches, students, assessments, communications  # noqa: E402,F401
