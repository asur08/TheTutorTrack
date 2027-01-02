"""Institute blueprint package.

Sub-modules register routes directly onto `bp` via `from . import bp`.
Import order matters: bp must be defined before sub-modules are imported.
"""
from flask import Blueprint, flash, redirect, url_for

bp = Blueprint('institute', __name__, url_prefix='/institute')


@bp.before_request
def _hidden_for_now():
    from app.plan_limits import institutes_enabled
    if not institutes_enabled():
        flash('Institutes are not available yet.', 'info')
        return redirect(url_for('dashboard'))


from . import dashboard, teachers, settings, billing, analytics, onboarding, join_requests, fees  # noqa: E402,F401
