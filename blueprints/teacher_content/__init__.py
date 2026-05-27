"""
teacher_content blueprint package.

Transparent re-export: `from blueprints.teacher_content import bp` works
without any changes to the app factory.
"""
import logging

from flask import Blueprint

logger = logging.getLogger(__name__)

bp = Blueprint('teacher_content', __name__)

from . import homework, exams, attendance, study_lab, ai_tools, workspace  # noqa: E402,F401
