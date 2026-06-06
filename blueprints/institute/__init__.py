"""Institute blueprint package.

Sub-modules register routes directly onto `bp` via `from . import bp`.
Import order matters: bp must be defined before sub-modules are imported.
"""
from flask import Blueprint

bp = Blueprint('institute', __name__, url_prefix='/institute')

from . import dashboard, teachers, settings, billing, analytics, onboarding, join_requests, fees  # noqa: E402,F401
