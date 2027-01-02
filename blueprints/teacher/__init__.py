"""
Teacher blueprint package.

Sub-modules register routes directly onto `bp` via `from . import bp`.
Import order matters: bp must be defined before sub-modules are imported.
"""
from flask import Blueprint

bp = Blueprint('teacher', __name__)


from . import dashboard, classes, batches, students, assessments, communications  # noqa: E402,F401
